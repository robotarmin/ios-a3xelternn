/* 0442: render-pass merging ABI. Draw k of a batch session is encoded for job block k
 * (A5MaliNativeBatchArena), validated at that address, and placed as item k; items the
 * kernel merged into one pass share its tiler and fragment fences. */
#include "A5MaliNative.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned batches,items,merge;
static uint64_t clockFence;
static kern_return_t transport(void*context,uint32_t selector,const void*input,size_t bytes,void*output,size_t*size){
 (void)context;
 if(selector==A5NativeQuerySelector){const A5NativeQueryRequest*q=input;assert(bytes==sizeof(*q));A5NativeQueryResult*r=output;memset(r,0,sizeof(*r));
  r->header=(A5NativeHeader){1,sizeof(*r),0,0};r->flags=7;r->jobVA=A5NativeJobVA;r->jobBytes=A5NativeJobBytes;
  for(unsigned i=0;i<4;i++)if(q->surfaces[i])r->surfaces[i]=(A5NativeSpan){q->surfaces[i],0x10000000+i*0x1000000,4096,16,16,64,0x42475241,3};
  *size=sizeof(*r);return 0;}
 assert(selector==A5NativeBatchSelector);
 const A5NativeBatchRequest*h=input;assert(h->count&&h->count<=A5NativeBatchMax);batches++;
 A5NativeBatchResult*r=output;memset(r,0,sizeof(*r));r->header=(A5NativeHeader){1,sizeof(*r),0,0};r->count=h->count;
 uint64_t tiler=0,frag=0;
 for(unsigned i=0;i<h->count;i++){
  const uint8_t*e=(const uint8_t*)input+sizeof(*h)+i*(sizeof(A5NativeSubmitRequest)+A5NativeJobBytes);
  A5NativeSubmitRequest q;memcpy(&q,e,sizeof(q));
  /* item i carries the chain encoded for block i */
  assert(A5NativeCheckJobChain(e+sizeof(q),q.jobBytes,A5NativeJobVA+(uint64_t)i*A5NativeJobBytes,q.vertexOffset,q.tilerOffset,q.fragmentOffset,0)==0);
  items++;
  if(!merge||!i){tiler=++clockFence;frag=++clockFence;}
  r->items[i].header=(A5NativeHeader){1,sizeof(r->items[i]),0,0};r->items[i].tilerFence=tiler;r->items[i].fragmentFence=frag;++r->completedCount;
 }
 *size=sizeof(*r);return 0;
}
static void encode(uint8_t*jobs,uint32_t block){
 memset(jobs,0,A5NativeJobBytes);uint32_t*w=(uint32_t*)jobs;const uint64_t va=A5NativeJobVA+(uint64_t)block*A5NativeJobBytes;
 w[4]=(1u<<16)|11;w[6]=(uint32_t)(va+256);w[7]=(uint32_t)((va+256)>>32);w[0x110/4]=(2u<<16)|15;w[0x114/4]=1;w[0x210/4]=(3u<<16)|19;
}
int main(void){
 A5MaliClient c={.call=transport,.gpuCommandsSupported=A5NativeCapability|A5NativeBatchCapability|A5NativePassCapability};
 uint8_t*jobs=malloc(A5NativeJobBytes);assert(jobs);
 A5NativeQueryRequest query={.header={1,sizeof(query),0,0},.surfaces={0x100000001,0x100000002}};
 A5NativeSubmitRequest q={.header={1,sizeof(q),0,0},.jobBytes=A5NativeJobBytes,.vertexOffset=0,.tilerOffset=256,.fragmentOffset=512,.readSurfaces=1,.writeSurfaces=2,.profileID=602,.mappingEpoch=7};
 memcpy(q.surfaces,query.surfaces,sizeof(q.surfaces));
 A5MaliFence f={0};A5NativeQueryResult mapped;
 for(merge=0;merge<2;merge++){
  assert(!A5MaliBeginNativeBatch(&c));
  for(unsigned i=0;i<11;i++){
   assert(!A5MaliQueryNative(&c,&query,&mapped));
   const uint32_t block=A5MaliNativeBatchArena(&c,mapped.flags);
   assert(block==i%8);                   /* 8 per batch, then a capacity flush back to block 0 */
   encode(jobs,block);assert(!A5MaliSubmitNative(&c,&q,jobs,&f));
  }
  assert(!A5MaliEndNativeBatch(&c,1,&f)&&f.fragmentFence==clockFence);
 }
 assert(batches==4&&items==22);
 /* a draw encoded for the wrong block is refused, never run at another address */
 assert(!A5MaliBeginNativeBatch(&c));assert(!A5MaliQueryNative(&c,&query,&mapped));
 encode(jobs,3);assert(A5MaliSubmitNative(&c,&q,jobs,&f)==kIOReturnBadArgument);
 (void)A5MaliEndNativeBatch(&c,0,&f);
 /* without the capability every draw stays on block 0 */
 c.gpuCommandsSupported=A5NativeCapability|A5NativeBatchCapability;
 assert(!A5MaliBeginNativeBatch(&c));assert(!A5MaliQueryNative(&c,&query,&mapped));
 assert(!A5MaliSubmitNative(&c,&q,(encode(jobs,0),jobs),&f));assert(A5MaliNativeBatchArena(&c,mapped.flags)==0);
 (void)A5MaliEndNativeBatch(&c,0,&f);
 free(jobs);puts("PASS render-pass ABI: draw k encoded for block k, merged items share fences, wrong block refused, legacy block 0");return 0;
}

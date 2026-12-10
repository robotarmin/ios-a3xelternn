/* 0447/0449: in-place job blocks and the window-pool query protocol with the actual batch
 * session. Mock kernel: one mapping epoch; tokens >= 0x100000080 need an eviction. */
#include "A5MaliNative.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned batches,items[16],noEvict,plain,evictFlags;
static uint8_t*shared;
static uint32_t epoch=5;
static kern_return_t transport(void*context,uint32_t selector,const void*input,size_t bytes,void*output,size_t*size){
 (void)context;
 if(selector==A5NativeQuerySelector){const A5NativeQueryRequest*q=input;assert(bytes==sizeof(*q));
  int ne=q->header.reserved0==A5NativeQueryNoEvict;ne?++noEvict:++plain;
  for(unsigned i=0;i<4;i++)if(q->surfaces[i]>=0x100000080ull){if(ne)return kIOReturnNoSpace;evictFlags++;epoch++;}
  A5NativeQueryResult*r=output;memset(r,0,sizeof(*r));r->header=(A5NativeHeader){1,sizeof(*r),0,0};r->flags=epoch;r->jobVA=A5NativeJobVA;r->jobBytes=A5NativeJobBytes;
  for(unsigned i=0;i<4;i++)if(q->surfaces[i])r->surfaces[i]=(A5NativeSpan){q->surfaces[i],0x10000000+(q->surfaces[i]&0xff)*0x400000,4096,16,16,64,0x42475241,3};
  *size=sizeof(*r);return 0;}
 assert(selector==A5NativeBatchSelector);
 const A5NativeBatchRequest*h=input;assert(h->reserved==A5NativeBatchInPlace);
 assert(bytes==sizeof(*h)+h->count*sizeof(A5NativeSubmitRequest));
 A5NativeBatchResult*r=output;memset(r,0,sizeof(*r));r->header=(A5NativeHeader){1,sizeof(*r),0,0};r->count=h->count;
 static uint64_t fence;
 for(unsigned i=0;i<h->count;i++){A5NativeSubmitRequest q;memcpy(&q,(const uint8_t*)input+sizeof(*h)+i*sizeof(q),sizeof(q));
  assert(q.mappingEpoch==epoch);
  assert(A5NativeCheckJobChain(shared+(size_t)i*A5NativeJobBytes,q.jobBytes,A5NativeJobVA+(uint64_t)i*A5NativeJobBytes,q.vertexOffset,q.tilerOffset,q.fragmentOffset,0)==0);
  r->items[i].header=(A5NativeHeader){1,sizeof(r->items[i]),0,0};r->items[i].tilerFence=++fence;r->items[i].fragmentFence=++fence;++r->completedCount;}
 items[batches++]=h->count;*size=sizeof(*r);return 0;
}
static void encode(uint8_t*jobs,uint32_t block){
 memset(jobs,0,A5NativeJobBytes);uint32_t*w=(uint32_t*)jobs;const uint64_t va=A5NativeJobVA+(uint64_t)block*A5NativeJobBytes;
 w[4]=(1u<<16)|11;w[6]=(uint32_t)(va+256);w[7]=(uint32_t)((va+256)>>32);w[0x110/4]=(2u<<16)|15;w[0x114/4]=1;w[0x210/4]=(3u<<16)|19;
}
static void draw(A5MaliClient*c,uint64_t texture){
 A5NativeQueryRequest query={.header={1,sizeof(query),0,0},.surfaces={0x100000001,texture}};
 A5NativeQueryResult mapped;assert(!A5MaliQueryNative(c,&query,&mapped));
 uint32_t block=99;uint8_t*jobs=A5MaliNativeBatchJobBlock(c,mapped.flags,&block);assert(jobs&&block<8);
 encode(jobs,block);
 A5NativeSubmitRequest q={.header={1,sizeof(q),0,0},.jobBytes=A5NativeJobBytes,.vertexOffset=0,.tilerOffset=256,.fragmentOffset=512,.readSurfaces=2,.writeSurfaces=1,.profileID=602,.mappingEpoch=mapped.flags};
 memcpy(q.surfaces,query.surfaces,sizeof(q.surfaces));A5MaliFence f;assert(!A5MaliSubmitNative(c,&q,jobs,&f));
}
int main(void){
 A5MaliClient c={.call=transport,.connection=7,.gpuCommandsSupported=A5NativeCapability|A5NativeBatchCapability|A5NativePassCapability|A5NativeWindowCapability|A5NativeInPlaceCapability};
 shared=A5MaliNativeJobMemory(&c);assert(shared);
 assert(!A5MaliBeginNativeBatch(&c));
 for(unsigned i=0;i<8;i++)draw(&c,0x100000010+i);          /* eight different textures */
 assert(batches==0);                                        /* none of them ended the batch */
 draw(&c,0x100000010);                                      /* capacity: flush 8, then block 0 */
 assert(batches==1&&items[0]==8);
 draw(&c,0x100000090);                                      /* needs an eviction: flush first */
 assert(batches==2&&items[1]==1&&evictFlags==1);
 A5MaliFence f;assert(!A5MaliEndNativeBatch(&c,1,&f)&&batches==3&&items[2]==1&&f.fragmentFence);
 assert(noEvict>=8);
 (void)IOConnectUnmapMemory64(c.connection,A5NativeJobMemoryType,mach_task_self(),c.nativeJobsAddress);
 puts("PASS in-place jobs: 8 draws with 8 new textures in one batch, capacity and eviction flushes, no job copies");return 0;
}

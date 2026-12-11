/* SPDX-License-Identifier: MIT */
#ifndef A5_MALI_NATIVE_H
#define A5_MALI_NATIVE_H
#include "A5MaliBridge.h"
#include "../a5xelte-gpu-translation/native_abi.h"
/* Release only terminal, idle pooled upload BOs. Call with the device lock.
 * No active session/current unsubmitted snapshot may be evicted. */
#ifdef __cplusplus
extern "C" {
#endif
kern_return_t A5MaliEvictIdleNativeUpload(A5MaliClient *client);
void A5MaliDiscardNativeUploads(A5MaliClient *client);
kern_return_t A5MaliQueryNative(A5MaliClient *,
    const A5NativeQueryRequest *,A5NativeQueryResult *);
kern_return_t A5MaliSubmitNative(A5MaliClient *,
    const A5NativeSubmitRequest *,const void *encodedJobs,A5MaliFence *);
/* Internal worker outcome: validation/query failures did not launch GPU work.
 * After Submit18 begins, only a valid terminal-fence reply proves retirement.
 * Reset once before a command buffer starts on its actual worker thread. */
void A5MaliBeginNativeSubmissionTracking(void);
/* 0459: producer fence (A5NativeFenceCapability): +1 for each written IOSurface id before the
 * command buffer is reported scheduled, -1 once its work is terminal. Goes straight to the
 * connection (a batch session on another thread may own c->call). */
int A5MaliNativeFenceSupported(A5MaliClient *c);
kern_return_t A5MaliNativeSurfacesPending(A5MaliClient *c, const uint32_t *ids, unsigned count, int delta);
/* Internal command-buffer preparation: zero fence means queued, never complete.
 * End flushes actual hardware and restores the original transport. */
kern_return_t A5MaliBeginNativeBatch(A5MaliClient *);
kern_return_t A5MaliEndNativeBatch(A5MaliClient *,int commit,A5MaliFence *);
int A5MaliNativeBatchAccepted(A5MaliClient *);
typedef struct {
    const void *bytes;
    uint32_t length;
} A5MaliNativeUploadPart;
/* Internal immutable draw snapshots. Returns real retained kernel handles and
 * disjoint byte offsets. Bulk writes precede GPU START at the next flush.
 * Unsupported means no batch session: caller uses the legacy upload path. */
kern_return_t A5MaliStageNativeUploads(A5MaliClient *,unsigned count,
    const A5MaliNativeUploadPart *,uint64_t *handles,uint32_t *offsets);
int A5MaliNativeSubmissionMayBeActive(void);
/* 0442: job block for the next draw of the current batch session (A5NativePassCapability):
 * the index it will have in the batch, or 0 without a session/capability. Encode the draw
 * at A5NativeJobVA + block * A5NativeJobBytes so the kernel can merge it into one pass. */
uint32_t A5MaliNativeBatchArena(A5MaliClient *, uint32_t mappingEpoch);
/* 0449: the kernel job region mapped into this task, or NULL without A5NativeInPlaceCapability
 * (mapped once per connection, unmapped by A5MaliClose) */
uint8_t *A5MaliNativeJobMemory(A5MaliClient *);
/* 0449: in a batch session with in-place jobs: the job block to encode the next draw into
 * (*block = its index; encode for GPU VA A5NativeJobVA + *block * A5NativeJobBytes and pass
 * the returned pointer to A5MaliSubmitNative). NULL: encode into a private buffer as before. */
uint8_t *A5MaliNativeBatchJobBlock(A5MaliClient *, uint32_t mappingEpoch, uint32_t *block);
#ifdef __cplusplus
}
#endif
#endif

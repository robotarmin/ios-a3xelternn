/*
 * axprobe - ask UIKit what it thinks Reduce Motion/Transparency are.
 * Diagnostic only; built into the SSH artifact, not installed in the image.
 * dlopen avoids a UIKit link so the libSystem-only verification still passes.
 */
#include <dlfcn.h>
#include <stdio.h>

int
main(void)
{
	void *uikit;
	int (*reduce_motion)(void);
	int (*reduce_transparency)(void);

	uikit = dlopen("/System/Library/Frameworks/UIKit.framework/UIKit",
	    RTLD_LAZY);
	if (uikit == NULL) {
		printf("dlopen UIKit failed: %s\n", dlerror());
		return (1);
	}
	reduce_motion = (int (*)(void))dlsym(uikit,
	    "UIAccessibilityIsReduceMotionEnabled");
	reduce_transparency = (int (*)(void))dlsym(uikit,
	    "UIAccessibilityIsReduceTransparencyEnabled");
	printf("reduceMotion=%d reduceTransparency=%d\n",
	    reduce_motion ? reduce_motion() : -1,
	    reduce_transparency ? reduce_transparency() : -1);
	return (0);
}

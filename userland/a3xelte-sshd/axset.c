/*
 * axset - set Reduce Transparency and Reduce Motion through libAccessibility's
 * own setters (what the Settings app does).  Diagnostic/bootstrap tool; built
 * into the SSH artifact, not installed in the image.
 *
 * The on-disk key for Reduce Transparency is EnhanceBackgroundContrastEnabled,
 * not ReduceTransparencyEnabled; the setter writes it and posts the change.
 */
#include <sys/types.h>

#include <dlfcn.h>
#include <stdio.h>
#include <unistd.h>

int
main(void)
{
	void *lib;
	void (*set_contrast)(unsigned char);
	void (*set_motion)(unsigned char);

	if (geteuid() == 0) {
		setgid(501);
		setuid(501);
	}
	lib = dlopen("/usr/lib/libAccessibility.dylib", RTLD_NOW);
	if (lib == NULL) {
		printf("dlopen libAccessibility: %s\n", dlerror());
		return (1);
	}
	set_contrast = (void (*)(unsigned char))dlsym(lib,
	    "_AXSSetEnhanceBackgroundContrastEnabled");
	set_motion = (void (*)(unsigned char))dlsym(lib,
	    "_AXSSetReduceMotionEnabled");
	printf("uid=%d contrast=%p motion=%p\n", getuid(),
	    (void *)set_contrast, (void *)set_motion);
	if (set_contrast != NULL)
		set_contrast(1);
	if (set_motion != NULL)
		set_motion(1);
	printf("set done\n");
	return (0);
}

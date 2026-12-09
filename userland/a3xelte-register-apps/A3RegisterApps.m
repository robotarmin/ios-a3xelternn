/* SPDX-License-Identifier: MIT
 * a3xelte-register-apps: one-shot boot job that registers apps installed offline on the PC
 * (tools/a3xelte-install-staged-apps.py) with LaunchServices, one app at a time.
 *
 * The PC writes /private/var/root/Library/a3xelte/register-apps.plist: {Apps: [record, ...]},
 * each record a complete registerApplicationDictionary: dictionary (identity, bundle path,
 * signed entitlements, data container, environment). On the phone this only asks
 * MobileContainerManager for the data/group container URLs (so the record matches what
 * containermanagerd serves), registers, and checks the resulting proxy. No database rebuild,
 * unregister, cache deletion or process restart. When every app is verified the manifest is
 * renamed to register-apps.done, so later boots exit at once.
 *
 * Based on the A5 donor's 0236 helper (userland/a5xelte-stock-apps), which registered three
 * apps this way on 20H392 hardware.
 */
#import <Foundation/Foundation.h>
#include <dlfcn.h>
#include <errno.h>
#include <stdarg.h>
#include <stdlib.h>
#include <stdio.h>
#include <unistd.h>

#define MANIFEST "/private/var/root/Library/a3xelte/register-apps.plist"
#define DONE     "/private/var/root/Library/a3xelte/register-apps.done"

@interface NSObject (A3RegisterAppsSPI)
+ (id)defaultWorkspace;
+ (id)applicationProxyForIdentifier:(NSString *)identifier;
+ (id)containerWithIdentifier:(NSString *)identifier createIfNecessary:(BOOL)create existed:(BOOL *)existed error:(NSError **)error;
- (BOOL)registerApplicationDictionary:(NSDictionary *)dictionary;
- (id)appState;
- (BOOL)isValid;
- (NSURL *)bundleURL;
- (NSURL *)url;
@end

static void logf_(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void logf_(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    fprintf(stderr, "A3XELTE Apps: ");
    vfprintf(stderr, fmt, ap);
    fputc('\n', stderr);
    va_end(ap);
}

static BOOL validProxy(Class proxy, NSString *identifier, NSString *path)
{
    id app = [proxy applicationProxyForIdentifier:identifier];
    id state = [app respondsToSelector:@selector(appState)] ? [app appState] : nil;
    return [state respondsToSelector:@selector(isValid)] && [state isValid] &&
           [app respondsToSelector:@selector(bundleURL)] &&
           [[app bundleURL].path.stringByStandardizingPath isEqual:path.stringByStandardizingPath];
}

static NSString *containerPath(Class kind, NSString *identifier)
{
    NSError *error = nil;
    id container = [kind containerWithIdentifier:identifier createIfNecessary:YES existed:NULL error:&error];
    NSURL *url = [container respondsToSelector:@selector(url)] ? [container url] : nil;
    if (!url.isFileURL || !url.path.length) {
        logf_("container unavailable id=%s error=%ld", identifier.UTF8String, (long)error.code);
        return nil;
    }
    return url.path;
}

/* Fill in the container-dependent keys from MobileContainerManager. */
static NSDictionary *complete(NSDictionary *record, Class appClass, Class sharedClass, Class systemClass)
{
    NSMutableDictionary *r = [record mutableCopy];
    NSDictionary *rights = r[@"Entitlements"];
    if ([r[@"IsContainerized"] boolValue]) {
        NSString *data = containerPath(appClass, r[@"CFBundleIdentifier"]);
        if (!data)
            return nil;
        if (![data isEqual:r[@"Container"]])
            logf_("data container for %s is %s (manifest %s)", [r[@"CFBundleIdentifier"] UTF8String],
                  data.UTF8String, [r[@"Container"] UTF8String]);
        r[@"Container"] = data;
        r[@"EnvironmentVariables"] = @{@"CFFIXED_USER_HOME": data, @"HOME": data,
                                       @"TMPDIR": [data stringByAppendingPathComponent:@"tmp"]};
    }
    NSMutableDictionary *groups = [NSMutableDictionary new];
    for (NSString *key in @[@"com.apple.security.application-groups", @"com.apple.security.system-groups"]) {
        id ids = rights[key];
        if (![ids isKindOfClass:NSArray.class] || ![ids count])
            continue;
        BOOL system = [key isEqual:@"com.apple.security.system-groups"];
        for (id group in ids) {
            if (![group isKindOfClass:NSString.class] || ![group length] || [group containsString:@"/"])
                return nil;
            NSString *path = containerPath(system ? systemClass : sharedClass, group);
            if (!path)
                return nil;
            groups[group] = path;
        }
        r[system ? @"HasSystemGroupContainers" : @"HasAppGroupContainers"] = @YES;
    }
    if (groups.count)
        r[@"GroupContainers"] = groups;
    return r;
}

int main(void)
{
    @autoreleasepool {
        NSDictionary *manifest = [NSDictionary dictionaryWithContentsOfFile:@MANIFEST];
        if (!manifest) {
            logf_("no manifest, nothing to do");
            return 0;
        }
        NSArray *apps = manifest[@"Apps"];
        if (![apps isKindOfClass:NSArray.class] || !apps.count) {
            logf_("manifest has no Apps");
            return 1;
        }
        dlopen("/System/Library/Frameworks/MobileCoreServices.framework/MobileCoreServices", RTLD_NOW);
        dlopen("/System/Library/PrivateFrameworks/MobileContainerManager.framework/MobileContainerManager", RTLD_NOW);
        Class workspaceClass = NSClassFromString(@"LSApplicationWorkspace");
        Class proxy = NSClassFromString(@"LSApplicationProxy");
        Class appClass = NSClassFromString(@"MCMAppDataContainer");
        Class sharedClass = NSClassFromString(@"MCMSharedDataContainer");
        Class systemClass = NSClassFromString(@"MCMSystemDataContainer");
        id workspace = [workspaceClass respondsToSelector:@selector(defaultWorkspace)] ? [workspaceClass defaultWorkspace] : nil;
        SEL mcm = @selector(containerWithIdentifier:createIfNecessary:existed:error:);
        if (!workspace || ![workspace respondsToSelector:@selector(registerApplicationDictionary:)] ||
            ![proxy respondsToSelector:@selector(applicationProxyForIdentifier:)] ||
            ![appClass respondsToSelector:mcm] || ![sharedClass respondsToSelector:mcm] ||
            ![systemClass respondsToSelector:mcm]) {
            logf_("registration API unavailable");
            return 2;
        }
        NSUInteger n = apps.count, verified = 0;
        BOOL *done = calloc(n, sizeof(BOOL));
        logf_("start, %lu app(s)", (unsigned long)n);
        /* lsd and containermanagerd may still be starting: retry for up to 4 minutes. */
        for (unsigned attempt = 1; attempt <= 48 && verified < n; attempt++) {
            if (attempt > 1)
                sleep(5);
            for (NSUInteger i = 0; i < n; i++) {
                if (done[i])
                    continue;
                @autoreleasepool {
                    NSDictionary *record = apps[i];
                    NSString *bid = record[@"CFBundleIdentifier"], *path = record[@"Path"];
                    @try {
                        if (validProxy(proxy, bid, path)) {
                            done[i] = YES;
                            verified++;
                            logf_("VERIFIED %s (already registered)", bid.UTF8String);
                            continue;
                        }
                        NSDictionary *full = complete(record, appClass, sharedClass, systemClass);
                        if (!full)
                            continue;
                        BOOL accepted = [workspace registerApplicationDictionary:full];
                        BOOL after = validProxy(proxy, bid, path);
                        logf_("REGISTER %s attempt=%u accepted=%d valid=%d", bid.UTF8String, attempt, accepted, after);
                        if (accepted && after) {
                            done[i] = YES;
                            verified++;
                        }
                    } @catch (NSException *e) {
                        logf_("exception %s: %s %s", bid.UTF8String, e.name.UTF8String, e.reason.UTF8String);
                    }
                }
            }
        }
        free(done);
        if (verified < n) {
            logf_("incomplete: verified %lu/%lu; manifest kept for the next boot", (unsigned long)verified, (unsigned long)n);
            return 3;
        }
        if (rename(MANIFEST, DONE) != 0)
            logf_("rename manifest failed: %d", errno);
        logf_("VERIFIED all %lu", (unsigned long)n);
        return 0;
    }
}

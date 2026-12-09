#!/usr/bin/env python3
"""a3xelte-ci-incremental.py PREV_SRC NEW_SRC BUILD_DIR FAKEROOT - prepare an incremental XNU build in CI.

build.sh clones xnu fresh and applies the patch series every run, so every source file has a new
mtime and make would rebuild everything (~20 min). When the workflow restored a cached object tree
(BUILD_DIR/xnu.obj) together with the patched source it was built from (PREV_SRC), this gives
every file of NEW_SRC whose bytes are unchanged its old mtime back. make then recompiles only what
the changed files (and headers, through the .d files) affect, and relinks.

Falls back to a full build (removes xnu.obj/xnu.sym) when there is no cache, or when the change is
structural: files deleted (a stale .d could name them), or build/config files changed (Makefiles,
makedefs, MASTER, .exports). Added files and conf/files edits stay incremental: conf/files only
makes doconf regenerate that component's object Makefile, and objects depend on their sources
(.d) and on .CFLAGS/.CXXFLAGS (rewritten only when the flags change), not on that Makefile. Always removes the previous kernel from xnu.obj and the fakeroot, so a failed
build can never hand the old kernel to the Collect step.
"""
import os, re, shutil, sys

STRUCTURAL = re.compile(r'(^|/)(Makefile[^/]*|MakeInc\.[^/]+|makedefs/.*|config/.*|'
                        r'conf/MASTER[^/]*|conf/Makefile[^/]*|[^/]*\.exports|[^/]*\.exp)$')


def tree(root):
    out = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x != '.git']
        for f in files:
            p = os.path.join(d, f)
            out[os.path.relpath(p, root)] = p
    return out


def same(a, b):
    sa, sb = os.lstat(a), os.lstat(b)
    if os.path.islink(a) or os.path.islink(b):
        return os.path.islink(a) and os.path.islink(b) and os.readlink(a) == os.readlink(b)
    if sa.st_size != sb.st_size or sa.st_mode != sb.st_mode:
        return False
    with open(a, 'rb') as fa, open(b, 'rb') as fb:
        while True:
            x, y = fa.read(1 << 20), fb.read(1 << 20)
            if x != y:
                return False
            if not x:
                return True


def full(build, why):
    print(f'a3xelte-ci-incremental: FULL build ({why})')
    for d in ('xnu.obj', 'xnu.sym'):
        shutil.rmtree(os.path.join(build, d), ignore_errors=True)


def main():
    prev, new, build, fakeroot = sys.argv[1:5]
    obj = os.path.join(build, 'xnu.obj')
    # stale outputs: never let an old kernel survive into Collect
    for d in (obj, os.path.join(fakeroot, 'System/Library/Kernels')):
        if os.path.isdir(d):
            for f in os.listdir(d):
                if f.startswith('kernel.'):
                    p = os.path.join(d, f)
                    shutil.rmtree(p) if os.path.isdir(p) and not os.path.islink(p) else os.remove(p)
    if os.environ.get('A3_INCREMENTAL', 'true') == 'false':
        return full(build, 'incremental disabled')
    if not os.path.isdir(prev) or not os.path.isdir(obj):
        return full(build, 'no cached object tree')
    a, b = tree(prev), tree(new)
    added, deleted = sorted(b.keys() - a.keys()), sorted(a.keys() - b.keys())
    changed, kept = [], 0
    for rel in sorted(a.keys() & b.keys()):
        if same(a[rel], b[rel]):
            st = os.lstat(a[rel])
            os.utime(b[rel], ns=(st.st_atime_ns, st.st_mtime_ns), follow_symlinks=False)
            kept += 1
        else:
            changed.append(rel)
    print(f'a3xelte-ci-incremental: {kept} unchanged, {len(changed)} changed, '
          f'{len(added)} added, {len(deleted)} deleted')
    for tag, lst in (('changed', changed), ('added', added), ('deleted', deleted)):
        for rel in lst[:200]:
            print(f'  {tag} {rel}')
    if deleted:
        return full(build, 'files deleted')
    hit = [r for r in changed if STRUCTURAL.search(r)]
    if hit:
        return full(build, 'build files changed: ' + ', '.join(hit[:10]))
    print('a3xelte-ci-incremental: INCREMENTAL build on the cached object tree')


if __name__ == '__main__':
    main()

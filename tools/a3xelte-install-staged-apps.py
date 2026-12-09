#!/usr/bin/env python3
"""a3xelte-install-staged-apps.py ROOT - install iOS's staged removable apps offline, writing
what installd writes when DataMigration's SystemAppMigrator installs them on a restored iPhone.
ROOT is a mounted A4 root / USERDATA image (read-write); run as root (see the .sh wrapper).

Evidence (iOS 16.7.16 20H392, STATUS.md "boot 13"):
  * SystemAppMigrator.migrator installOrUpdateAppWithBundleID: an IXInitiatingAppInstallCoordinator
    per app, MIInstallOptions installTargetType 1, lsInstallType 6, systemAppInstall YES; at the
    end it deletes everything left in /private/var/staged_system_apps.
  * installd's per-app result, as found on this phone and in InstalledContentLibrary:
    - bundle container /private/var/containers/Bundle/Application/UUID/NAME.app, owner _installd
      (33, the owner of containers/Bundle here), with MobileContainerManager metadata
      (.com.apple.mobile_container_manager.metadata.plist, content class 1 = app bundle) and
      BundleMetadata.plist (NSKeyedArchiver MIBundleMetadata; keys from
      -[MIBundleMetadata encodeWithCoder:]);
    - data container /private/var/mobile/Containers/Data/Application/UUID (class 2), layout,
      owners and metadata copied from the ones iOS created on this phone (MobileSafari's);
    - containermanagerd's containers.sqlite3 code_signing_info/code_signing_data row with the
      app's signed entitlements, same fields as the rows iOS wrote for the stock apps.
LaunchServices: the existing database is kept. For every app in a bundle container this writes
a registerApplicationDictionary: record to /private/var/root/Library/a3xelte/register-apps.plist;
the one-shot boot job userland/a3xelte-register-apps replays them on the phone (no rebuild).
"""
import datetime
import os
import plistlib
import shutil
import sqlite3
import struct
import sys
import uuid

INSTALLD = 33          # _installd, owner of /private/var/containers/Bundle on this phone
MOBILE = 501
BUILD = '20H392'
LS_INSTALL_TYPE = 6    # SystemAppMigrator: setLsInstallType:6 for an initiating install
META = '.com.apple.mobile_container_manager.metadata.plist'


def entitlements_and_cd_version(path):
    """Signed entitlements (XML plist) and CodeDirectory version from a Mach-O's signature."""
    data = open(path, 'rb').read()
    magic = struct.unpack_from('>I', data)[0]
    if magic == 0xcafebabe:                       # fat: take the arm64 slice
        n = struct.unpack_from('>I', data, 4)[0]
        for i in range(n):
            cpu, _, off, size, _ = struct.unpack_from('>iiIII', data, 8 + 20 * i)
            if cpu == 0x0100000c:
                data = data[off:off + size]
                break
        else:
            raise ValueError(f'{path}: no arm64 slice')
    if struct.unpack_from('<I', data)[0] != 0xfeedfacf:
        raise ValueError(f'{path}: not a 64-bit Mach-O')
    ncmds = struct.unpack_from('<I', data, 16)[0]
    p = 32
    for _ in range(ncmds):
        cmd, size = struct.unpack_from('<II', data, p)
        if cmd == 0x1d:                           # LC_CODE_SIGNATURE
            off, _ = struct.unpack_from('<II', data, p + 8)
            break
        p += size
    else:
        raise ValueError(f'{path}: unsigned')
    _, _, count = struct.unpack_from('>III', data, off)   # SuperBlob
    ents, version = {}, None
    for i in range(count):
        btype, boff = struct.unpack_from('>II', data, off + 12 + 8 * i)
        bmagic, blen = struct.unpack_from('>II', data, off + boff)
        if bmagic == 0xfade7171:                  # entitlements
            ents = plistlib.loads(data[off + boff + 8:off + boff + blen])
        elif bmagic == 0xfade0c02 and btype == 0:  # primary CodeDirectory
            version = struct.unpack_from('>I', data, off + boff + 8)[0]
    return ents, version


def keyed_archive(install_date):
    """NSKeyedArchiver form of MIBundleMetadata, keys as -[MIBundleMetadata encodeWithCoder:]."""
    U = plistlib.UID
    objects = ['$null']
    def add(o):
        objects.append(o)
        return U(len(objects) - 1)
    root = {}
    objects.append(root)
    date_cls = add({'$classname': 'NSDate', '$classes': ['NSDate', 'NSObject']})
    epoch = datetime.datetime(2001, 1, 1, tzinfo=datetime.timezone.utc)
    root['installDate'] = add({'NS.time': (install_date - epoch).total_seconds(), '$class': date_cls})
    root['installBuildVersion'] = add(BUILD)
    root['installType'] = add(LS_INSTALL_TYPE)
    root['placeholderFailureReason'] = add(0)
    root['placeholderFailureUnderlyingError'] = U(0)
    root['placeholderFailureUnderlyingErrorSource'] = add(0)
    root['watchKitAppExecutableHash'] = U(0)
    root['autoInstallOverride'] = add(0)
    root['alternateIconName'] = U(0)
    root['linkedParentBundleID'] = U(0)
    root['linkedChildBundleIDs'] = U(0)
    root['$class'] = add({'$classname': 'MIBundleMetadata', '$classes': ['MIBundleMetadata', 'NSObject']})
    return plistlib.dumps({'$version': 100000, '$archiver': 'NSKeyedArchiver',
                           '$top': {'root': U(1)}, '$objects': objects}, fmt=plistlib.FMT_BINARY)


def write(path, data, uid, gid, mode=0o644):
    with open(path, 'wb') as f:
        f.write(data)
    os.chown(path, uid, gid)
    os.chmod(path, mode)


def chown_tree(top, uid, gid):
    os.lchown(top, uid, gid)
    for d, dirs, files in os.walk(top):
        for n in dirs + files:
            os.lchown(os.path.join(d, n), uid, gid)


def existing_ids(top):
    ids = {}
    for c in os.listdir(top) if os.path.isdir(top) else []:
        try:
            ids[plistlib.load(open(os.path.join(top, c, META), 'rb'))['MCMMetadataIdentifier']] = c
        except (OSError, KeyError, plistlib.InvalidFileException):
            pass
    return ids


def manifest(root):
    """Registration records for every app in a bundle container (precomputed for the phone)."""
    var = os.path.join(root, 'private/var')
    bundles = os.path.join(var, 'containers/Bundle/Application')
    datas = os.path.join(var, 'mobile/Containers/Data/Application')
    have_data = existing_ids(datas)
    apps = []
    for bid, bu in sorted(existing_ids(bundles).items()):
        bdir = os.path.join(bundles, bu)
        name = next(n for n in os.listdir(bdir) if n.endswith('.app'))
        info = plistlib.load(open(os.path.join(bdir, name, 'Info.plist'), 'rb'))
        ents, _ = entitlements_and_cd_version(os.path.join(bdir, name, info['CFBundleExecutable']))
        required = ents.get('com.apple.private.security.container-required')
        contained = not ents.get('com.apple.private.security.no-container', False)
        if isinstance(required, bool):
            contained = required
        dev = '/private/var/containers/Bundle/Application/' + bu
        rec = {'ApplicationType': 'User', 'CFBundleIdentifier': bid, 'CodeInfoIdentifier': bid,
               'Path': f'{dev}/{name}', 'BundleContainer': dev, 'IsContainerized': contained,
               'IsDeletable': True, 'LSInstallType': LS_INSTALL_TYPE, 'Entitlements': ents,
               'SignerIdentity': 'Apple iPhone OS Application Signing', 'BundleNameIsLocalized': True,
               'CompatibilityState': 0}
        if isinstance(ents.get('com.apple.developer.team-identifier'), str):
            rec['TeamIdentifier'] = ents['com.apple.developer.team-identifier']
        home = '/private/var/mobile'
        if contained and bid in have_data:
            home = '/private/var/mobile/Containers/Data/Application/' + have_data[bid]
            rec['Container'] = home
        rec['EnvironmentVariables'] = {'CFFIXED_USER_HOME': home, 'HOME': home,
                                       'TMPDIR': home + '/tmp' if contained else '/private/var/tmp'}
        apps.append(rec)
    d = os.path.join(var, 'root/Library/a3xelte')
    os.makedirs(d, exist_ok=True)
    write(os.path.join(d, 'register-apps.plist'), plistlib.dumps({'Apps': apps}, fmt=plistlib.FMT_BINARY), 0, 0, 0o600)
    print(f'register-apps.plist: {len(apps)} record(s)')


def main(root):
    var = os.path.join(root, 'private/var')
    staged = os.path.join(var, 'staged_system_apps')
    bundles = os.path.join(var, 'containers/Bundle/Application')
    datas = os.path.join(var, 'mobile/Containers/Data/Application')
    db = sqlite3.connect(os.path.join(var, 'root/Library/MobileContainerManager/containers.sqlite3'))
    have_bundle, have_data = existing_ids(bundles), existing_ids(datas)
    # The phone's own user identity (persona) from any existing app data container.
    identity = None
    for c in have_data.values():
        identity = plistlib.load(open(os.path.join(datas, c, META), 'rb')).get('MCMMetadataUserIdentity')
        if identity:
            break
    if not identity:
        sys.exit('no existing app data container to copy MCMMetadataUserIdentity from')
    if not os.path.isdir(bundles):
        os.makedirs(bundles)
        os.chown(bundles, INSTALLD, INSTALLD)
    now = datetime.datetime.now(datetime.timezone.utc)
    done = 0
    for name in sorted(os.listdir(staged)):
        app = os.path.join(staged, name)
        if not name.endswith('.app') or not os.path.isdir(app):
            continue
        info = plistlib.load(open(os.path.join(app, 'Info.plist'), 'rb'))
        bid, exe = info['CFBundleIdentifier'], info['CFBundleExecutable']
        if bid in have_bundle:
            print(f'skip   {bid}: bundle container exists')
            continue
        ents, cdver = entitlements_and_cd_version(os.path.join(app, exe))
        # 1. bundle container
        bu = str(uuid.uuid4()).upper()
        bdir = os.path.join(bundles, bu)
        os.mkdir(bdir, 0o755)
        os.chown(bdir, INSTALLD, INSTALLD)
        shutil.move(app, os.path.join(bdir, name))
        chown_tree(os.path.join(bdir, name), INSTALLD, INSTALLD)
        write(os.path.join(bdir, META), plistlib.dumps({
            'MCMMetadataIdentifier': bid, 'MCMMetadataContentClass': 1, 'MCMMetadataUUID': bu,
            'MCMMetadataSchemaVersion': 1, 'MCMMetadataVersion': 6, 'MCMMetadataActiveDPClass': -1,
            'MCMMetadataInfo': {'com.apple.MobileInstallation.ContentProtectionClass': -1},
        }, fmt=plistlib.FMT_BINARY), INSTALLD, INSTALLD)
        write(os.path.join(bdir, 'BundleMetadata.plist'), keyed_archive(now), INSTALLD, INSTALLD)
        # 2. data container (layout and owners as MobileSafari's on this phone)
        if bid not in have_data:
            du = str(uuid.uuid4()).upper()
            ddir = os.path.join(datas, du)
            os.mkdir(ddir, 0o755)
            for sub in ('Documents', 'Library', 'Library/Caches', 'Library/Preferences', 'SystemData', 'tmp'):
                os.mkdir(os.path.join(ddir, sub), 0o755)
            chown_tree(ddir, MOBILE, MOBILE)
            write(os.path.join(ddir, META), plistlib.dumps({
                'MCMMetadataIdentifier': bid, 'MCMMetadataContentClass': 2, 'MCMMetadataUUID': du,
                'MCMMetadataSchemaVersion': 1, 'MCMMetadataVersion': 6, 'MCMMetadataActiveDPClass': -1,
                'MCMMetadataInfo': {'com.apple.MobileInstallation.ContentProtectionClass': -1},
                'MCMMetadataUserIdentity': identity,
            }, fmt=plistlib.FMT_BINARY), 0, MOBILE)
        # 3. containermanagerd code-signing record (fields as the stock apps' rows)
        if not db.execute('select 1 from code_signing_info where code_signing_id_text=?', (bid,)).fetchone():
            cur = db.execute('insert into code_signing_info(code_signing_id_text,data_container_class) values(?,2)', (bid,))
            blob = plistlib.dumps({'com.apple.MobileContainerManager.Entitlements': ents,
                                   'CodeSignerType': 1, 'SigningInfoSource': 2, 'CodeInfoIdentifier': bid,
                                   'ProfileType': 1, 'SignatureVersion': cdver or 0x20400},
                                  fmt=plistlib.FMT_BINARY)
            db.execute('insert into code_signing_data(cs_info_id,data) values(?,?)', (cur.lastrowid, blob))
        done += 1
        print(f'installed {bid} ({name}, {len(ents)} entitlements) -> Bundle/Application/{bu}')
    db.commit()
    db.close()
    print(f'{done} app(s) installed')
    manifest(root)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])

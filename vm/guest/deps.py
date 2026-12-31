"""Fetch pinned Linux build headers into build/, never into the host OS."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import tarfile
import tempfile

PACKAGES = {
    'libstdc++-dev-14.2.0-r6.apk':'a606b1b4a2cebce71443c3c27876cec4b6d51a5216e362d8674760d6b1586b69',
    'gcc-14.2.0-r6.apk':'0224b985a055ef90324dee9a65c5683f28499f0798db23cae90b40ebba620772',
    'libgcc-14.2.0-r6.apk':'ba1835eec3ad8a120efd3d5020e561d53553a0513763a08f509e3ce6d4baa9ca',
    'linux-headers-6.14.2-r0.apk':'08bc7264055d4ceca249e21f47875ccd7ae2dc7eaf49e235a83b1059e06d9089',
    'musl-1.2.5-r14.apk':'de806fea5ac826f4afbdb66419b089bf449027efa11df442359d90d0f846df59',
    'musl-dev-1.2.5-r14.apk':'05893b5ee0b24b77997a8e57e653d3215b3c466d2fda77dc4f7240dd0b102015',
}
REV='a6cef246bb6b3aa2d47d4608f46430f91b525c4a'


def main():
    base=Path('build/compat')
    base.mkdir(parents=True,exist_ok=True)
    repo=base/'iDroidmony'
    if not (repo/'.git').exists():
        subprocess.run(['git','init','-q',repo],check=True)
    if subprocess.call(['git','-C',repo,'cat-file','-e',REV],stderr=subprocess.DEVNULL):
        subprocess.run(['git','-C',repo,'fetch','--depth=1','https://github.com/ZONGRUICHD-Rd/iDroidmony.git',REV],check=True)
    sysroot=base/'sysroot'
    if not sysroot.is_dir():
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            root=Path(tmp)/'sysroot'
            for name,digest in PACKAGES.items():
                apk=base/name
                if not apk.exists():
                    url='https://dl-cdn.alpinelinux.org/alpine/v3.22/main/aarch64/'+name.replace('+','%2B')
                    subprocess.run(['curl','-q','-fsSL','--retry','5','--retry-all-errors','--retry-delay','2','-o',apk,url],check=True)
                if hashlib.sha256(apk.read_bytes()).hexdigest()!=digest:
                    apk.unlink()
                    raise ValueError('Alpine package digest mismatch: '+name)
                with tarfile.open(apk,mode='r:gz',ignore_zeros=True) as archive:
                    for entry in archive:
                        if not entry.name.startswith(('usr/include/','usr/lib/','lib/')):continue
                        dest=root/entry.name
                        if not dest.resolve().is_relative_to(root.resolve()):continue
                        if entry.isfile():
                            dest.parent.mkdir(parents=True,exist_ok=True)
                            with archive.extractfile(entry) as src,dest.open('wb') as out:
                                shutil.copyfileobj(src,out)
                        elif entry.issym() and (dest.parent/entry.linkname).resolve().is_relative_to(root.resolve()):
                            dest.parent.mkdir(parents=True,exist_ok=True)
                            if not dest.is_symlink():dest.symlink_to(entry.linkname)
            root.rename(sysroot)
    drm=sysroot/'usr/include/drm'
    if not drm.exists():
        ndk=os.environ.get('ANDROID_NDK_HOME')
        if not ndk:
            ndk=sorted((Path(os.getenv('ANDROID_HOME','/opt/homebrew/share/android-commandlinetools'))/'ndk').glob('*'))[-1]
        shutil.copytree(Path(ndk)/'toolchains/llvm/prebuilt/darwin-x86_64/sysroot/usr/include/drm',drm)
    subprocess.run(['sh','vm/guest/build-host.sh',repo,sysroot,'build/guest'],check=True)


if __name__=='__main__':
    main()

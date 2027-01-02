#!/bin/sh
# Build the optional PC guest from the existing Macmony guest source bundle.
set -eu
root="$PWD/build/compat/sysroot"
here="$PWD/vm/venus"
out="$PWD/build/venus-guest"
export PATH="${MACMONY_LLVM_BIN:-/opt/homebrew/opt/llvm/bin}:$PATH"
mkdir -p "$out"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
tar xzf "$1/guest-source.tar.gz" -C "$work"
revision=$(cat "$1/source-revision")
test "$revision" = a6cef246bb6b3aa2d47d4608f46430f91b525c4a
git -C build/compat/iDroidmony archive "$revision" drivers/vulkan drivers/link.h | tar xf - -C "$work"
vk="${VULKAN_HEADERS:-$PWD/build/compat/vk372/include}"
test -f "$vk/vulkan/vulkan_ohos.h"
ndk="${ANDROID_NDK_HOME:-}"
if [ -z "$ndk" ];then for n in /opt/homebrew/share/android-commandlinetools/ndk/*;do ndk=$n;done;fi
glsl="$ndk/shader-tools/darwin-x86_64/glslc"
cd "$work"
python3 "$here/patch.py"
for f in shrink.comp across.comp down.frag all.vert;do
 if test ! -s "$f.h";then
 "$glsl" --target-env=vulkan1.1 -O -mfmt=c drivers/vulkan/blur/$f -o "$f.data"
 echo "static const unsigned sh_${f%.*}[] = " > "$f.h"
 cat "$f.data" >> "$f.h"
 echo ';' >> "$f.h"
 fi
done
stub(){ printf '.text\n' > stub.s; lib=$1;shift; for name in "$@";do printf '.globl %s\n.type %s,%%function\n%s: ret\n' "$name" "$name" "$name" >>stub.s;done;clang --target=aarch64-linux-musl -c stub.s -o stub.o; ld.lld -shared -soname "$lib" stub.o -o "$lib"; }
stub libhilog.so HiLogPrint
stub libc.so
clang++ --target=aarch64-linux-musl --sysroot="$root" -I. -I"$vk" -Iprotocol -Idrivers -march=armv8.2-a -mno-outline-atomics -O2 -fPIC -fno-exceptions -fno-rtti -fno-stack-protector -fno-threadsafe-statics -fvisibility=hidden -std=c++20 -c drivers/vulkan/icd.cc -o icd.o
ld.lld -shared -Bsymbolic --eh-frame-hdr -z max-page-size=16384 -soname vulkan.msh.so icd.o libhilog.so libc.so -o "$out/front.so"
gccdir=$(find "$root/usr/lib/gcc/aarch64-alpine-linux-musl" -mindepth 1 -maxdepth 1 -type d | head -1)
clang++ --target=aarch64-alpine-linux-musl --sysroot="$root" --gcc-install-dir="$gccdir" \
    -stdlib=libstdc++ -static -std=c++20 -O2 -march=armv8-a -fno-exceptions \
    -ffunction-sections -Wl,--gc-sections --ld-path="$(command -v ld.lld)" \
    ios/guest/host.cc ios/guest/prepare.cc ios/guest/screen.cc -o "$out/host"
llvm-strip "$out/host"
printf '%s\n' "$revision" > "$out/source-revision"
cp LICENSE "$out/guest-license"
tar -czf "$out/guest-source.tar.gz" LICENSE protocol ios/guest/*.cc ios/guest/*.h ios/guest/*.inc drivers

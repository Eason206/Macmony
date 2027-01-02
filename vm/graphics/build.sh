#!/bin/sh
# Build the software Vulkan adapter from the pinned guest sources.
set -eu
root="$PWD/build/compat/sysroot"
here="$PWD/vm/graphics"
out="$PWD/build/graphics-pc"
export PATH="${MACMONY_LLVM_BIN:-/opt/homebrew/opt/llvm/bin}:$PATH"
mkdir -p "$out"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
revision=a6cef246bb6b3aa2d47d4608f46430f91b525c4a
test "$revision" = a6cef246bb6b3aa2d47d4608f46430f91b525c4a
git -C build/compat/iDroidmony archive "$revision" drivers/vulkan drivers/link.h protocol LICENSE | tar xf - -C "$work"
vk="${VULKAN_HEADERS:-$PWD/build/compat/vk372/include}"
if [ -z "${VULKAN_HEADERS:-}" ] && [ ! -f "$vk/vulkan/vulkan_ohos.h" ]; then
    archive="$work/vk.tar.gz"
    curl -q -fsSL --retry 3 --proto '=https' --proto-redir '=https' -o "$archive" https://codeload.github.com/KhronosGroup/Vulkan-Headers/tar.gz/ee0b92e09f4288aaae520d0779a456d7c64d9294
    echo "46dff4041163d15b40f1ef3405853bff4643863afa9772119c5a0349f7f6c815  $archive" | shasum -a 256 -c -
    mkdir -p "$work/headers"
    tar -xzf "$archive" -C "$work/headers" --strip-components=1
    mv "$work/headers" build/compat/vk372
fi
test -f "$vk/vulkan/vulkan_ohos.h"
ndk="${ANDROID_NDK_HOME:-}"
if [ -z "$ndk" ];then for n in /opt/homebrew/share/android-commandlinetools/ndk/*;do ndk=$n;done;fi
glsl="$ndk/shader-tools/darwin-x86_64/glslc"
cd "$work"
python3 "$here/vulkan.py"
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
tar -czf "$out/graphics-source.tar.gz" drivers protocol LICENSE

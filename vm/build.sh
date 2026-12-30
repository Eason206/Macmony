#!/bin/sh
set -eu
mkdir -p build
clang --target=aarch64-none-elf -c vm/scanout.S -o build/scanout.o
ld.lld --image-base=0 --oformat=binary -Ttext=0 -o build/scanout.bin build/scanout.o
clang --target=aarch64-none-elf -O2 -ffreestanding -fno-stack-protector -c vm/stage.c -o build/stage.o
ld.lld -static -o build/stage build/stage.o
ndk=${ANDROID_NDK_HOME:-}
if [ -z "$ndk" ]; then
    for candidate in "${ANDROID_HOME:-/opt/homebrew/share/android-commandlinetools}"/ndk/*; do
        if [ -d "$candidate" ]; then ndk="$candidate"; fi
    done
fi
cc="$ndk/toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android30-clang"
test -x "$cc" || { echo 'Please set ANDROID_NDK_HOME to an installed Android NDK' >&2; exit 1; }
clang --target=aarch64-none-elf -c vm/dispatch.S -o build/dispatch.o
ld.lld -static -o build/dispatch build/dispatch.o
"$cc" -std=c++17 -fPIC -fvisibility=hidden -fno-exceptions -fno-rtti -fno-sized-deallocation -fno-stack-protector -fno-threadsafe-statics -Oz -c vm/input.cpp -o build/input.o
ld.lld -shared -soname libmacmony.so -o build/libmacmony.so build/input.o

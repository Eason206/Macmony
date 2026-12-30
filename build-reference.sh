#!/bin/sh
set -eu
rev=8cfea2bbe1c7e734a45596714e7a24f1494798f9
src=${DROIDMONY_SRC:-build/Droidmony}
if [ ! -d "$src/.git" ]; then
    git init -q "$src"
    git -C "$src" fetch --depth 1 https://github.com/NarYuki/Droidmony.git "$rev"
    git -C "$src" checkout -q --detach FETCH_HEAD
fi
test "$(git -C "$src" rev-parse HEAD)" = "$rev"
mkdir -p build/ref
out="$PWD/build/ref"
cd "$src"
clang++ -std=c++20 -O2 -DMAIN -o "$out/image" native/image.cc
for part in main sys filter dev arena binder net; do
    clang++ -target aarch64-linux-gnu -ffreestanding -fno-stack-protector -fno-exceptions -fno-rtti -fno-threadsafe-statics -fno-pic -fno-asynchronous-unwind-tables -mgeneral-regs-only -O2 -std=c++20 -c "runtime/$part.cc" -o "$out/$part.o"
done
clang -target aarch64-linux-gnu -c runtime/entry.S -o "$out/entry.o"
ld.lld -static --image-base=0x2000000000 -z separate-code -o "$out/msh" "$out"/*.o

# For the Unicorn guest only. All SVC calls already trap to Macmony.
# Keep the original Linux runtime separately for comparison.
mkdir -p "$out/unicorn"
grep -q '^  install_sigsys();' runtime/main.cc
sed 's/^  install_sigsys();.*/  \/\/ Macmony: Unicorn intercepts every guest SVC./' runtime/main.cc > "$out/unicorn/main.cc"
clang++ -Iruntime -target aarch64-linux-gnu -ffreestanding -fno-stack-protector -fno-exceptions -fno-rtti -fno-threadsafe-statics -fno-pic -fno-asynchronous-unwind-tables -mgeneral-regs-only -O2 -std=c++20 -c "$out/unicorn/main.cc" -o "$out/unicorn/main.o"
set -- "$out/unicorn/main.o"
for part in entry sys filter dev arena binder net; do set -- "$@" "$out/$part.o"; done
ld.lld -static --image-base=0x2000000000 -z separate-code -o "$out/unicorn/msh" "$@"

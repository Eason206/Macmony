#!/bin/sh
# Keep GPL source and original notices intact, outside the app.
set -eu
dest=${1:-build/openharmony}
mkdir -p "$dest"
cp vm/binder.sh "$dest/"
cd "$dest"
rev=2d4c72dffe4a20fe9e3892713ce10b659a78981a
for name in Makefile Kconfig access_tokenid.c access_tokenid.h; do
    curl -q -fsSL --retry 3 "https://raw.githubusercontent.com/openharmony/kernel_linux_5.10/$rev/drivers/accesstokenid/$name" -o "$name"
done
shasum -a 256 -c - <<'SUMS'
f9c4f4004054469658840b52b4840ce72bdfc8b03df3b0f45d3034b77a34937b  Makefile
d838a47d5d8f6af7a7eb7b31251ce7e2bf4344af66690809cae4e5510c3d3a2d  Kconfig
20b9747b035d8991270014c92932426f5b6e1dde5384899cc46e739b89baab3f  access_tokenid.c
a8e0461a71f3791a809c6a597aa9eddaa74527fe4abd2d0517af24c3c4760f1a  access_tokenid.h
SUMS

#!/bin/sh
# Keep upstream's signed executables intact through the outer app signing pass.
set -eu
sha=316eee6b97b65fb95890b0772af814ea492c8c6305e5c1b8458cba38cba27082
archive=build/venus/vee.tar.gz
mkdir -p build/venus
if [ ! -f "$archive" ]; then
    tmp=$(mktemp build/venus/download.XXXXXX)
    trap 'rm -f "$tmp"' EXIT
    curl -q -fLsS --retry 3 --proto '=https' --proto-redir '=https' \
        -o "$tmp" https://github.com/Benehiko/vee/releases/download/qemu-11.1.4-vee7/qemu-system-aarch64-darwin-arm64.tar.gz
    echo "$sha  $tmp" | shasum -a 256 -c -
    mv "$tmp" "$archive"
fi
echo "$sha  $archive" | shasum -a 256 -c -
cp "$archive" "$1/vee.tar.gz"

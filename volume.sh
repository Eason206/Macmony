#!/bin/sh
# Use a separate, grow-on-demand case-sensitive volume for each guest.
set -eu
case "${1:-}" in phone|pc) device=$1;; *) echo 'volume.sh phone|pc' >&2; exit 2;; esac
base="$PWD/devices/$device"
image="$base/system.sparsebundle"
mount="$base/files"
mkdir -p "$mount"
if [ ! -d "$image" ]; then
    hdiutil create -size 48g -type SPARSEBUNDLE -fs 'Case-sensitive APFS' -volname "Macmony-$device" "$image"
fi
hdiutil attach "$image" -mountpoint "$mount" -nobrowse

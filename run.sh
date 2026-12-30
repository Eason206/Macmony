#!/bin/sh
set -eu
cd "$(dirname "$0")"
case "${1:-}" in phone|pc) device=$1;; *) echo 'run.sh phone|pc /bin/sh -c command' >&2; exit 2;; esac
shift
root="devices/$device/recovery"
program=${1:-/bin/sh}
if [ "$#" -gt 0 ]; then shift; fi
libs=$(find "$root/lib64" -type d | sed "s|^$root||" | paste -sd: -)
exec .venv/bin/python macmony.py --root "$root" --libpath "$libs" build/ref/unicorn/msh / "$program" "$program" "$@"

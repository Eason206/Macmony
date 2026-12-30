#!/bin/sh
# Applied only inside a disposable Linux ARM64 guest to a local 6.12 checkout.
set -eu
src=$1
out=$2
deps=$3
mkdir -p "$out"
cd "$src"
export ARCH=arm64 KBUILD_BUILD_USER=macmony KBUILD_BUILD_HOST=local
mkdir -p drivers/accesstokenid
cp "$deps"/access_tokenid.[ch] "$deps"/Kconfig "$deps"/Makefile drivers/accesstokenid/
# UID matches OpenHarmony uidgid.h and the corresponding guest passwd entry.
sed -i '/^#define ACCESS_TOKEN_UID/i #define NWEBSPAWN_UID KUIDT_INIT(3081)' drivers/accesstokenid/access_tokenid.c
sed -i 's/^static bool check_permission_for_set_token_permission()/static bool check_permission_for_set_token_permission(void)/' drivers/accesstokenid/access_tokenid.c
if ! grep -q 'accesstokenid/' drivers/Makefile; then
    echo 'obj-$(CONFIG_ACCESS_TOKENID) += accesstokenid/' >> drivers/Makefile
    echo 'source "drivers/accesstokenid/Kconfig"' >> drivers/Kconfig
fi
if ! grep -q 'CONFIG_ACCESS_TOKENID' include/linux/sched.h; then
    sed -i '/^[[:space:]]*randomized_struct_fields_end[[:space:]]*$/i #ifdef CONFIG_ACCESS_TOKENID\n\tu64 token;\n\tu64 ftoken;\n#endif' include/linux/sched.h
fi
grep -q 'CONFIG_ACCESS_TOKENID' include/linux/sched.h
sh "$deps/binder.sh"
cp "$deps"/base-config "$out"/.config
scripts/config --file "$out"/.config --set-str LOCALVERSION "-macmony" \
    -e ACCESS_TOKENID -e VIRTIO_PCI -e VIRTIO_BLK -e VIRTIO_INPUT -e DMABUF_HEAPS_SYSTEM \
    -e DRM_SIMPLEDRM -e SYSVIPC -e CGROUPS -e TMPFS_XATTR -e TMPFS_POSIX_ACL \
    -e EROFS_FS -e EROFS_FS_XATTR -e EROFS_FS_SECURITY -e EROFS_FS_ZIP -d ANDROID_BINDERFS
make CONFIG_SHELL=/bin/bash SHELL=/bin/bash O="$out" olddefconfig
sed -i "1s|^#!/bin/sh|#!/bin/bash|" scripts/link-vmlinux.sh
make CONFIG_SHELL=/bin/bash SHELL=/bin/bash O="$out" -j5 Image

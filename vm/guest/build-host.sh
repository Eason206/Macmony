#!/bin/sh
# Rebuild the external Linux guest supervisor, never the iOS application.
# Usage: sh vm/guest/build-host.sh <iDroidmony git checkout> <Alpine aarch64 sysroot> <output>
set -eu
revision=a6cef246bb6b3aa2d47d4608f46430f91b525c4a
checkout=$(cd "$1" && pwd)
root=$(cd "$2" && pwd)
mkdir -p "$3"
out=$(cd "$3" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp "$(dirname "$0")/desktop.inc" "$out/desktop.inc"
git -C "$checkout" archive "$revision" ios/guest protocol LICENSE | tar -xf - -C "$work"
cp "$out/desktop.inc" "$work/ios/guest/desktop.inc"
cp "$(dirname "$0")/pointer.py" "$work/pointer.py"
cd "$work"
# Keep upstream's oobe_page.json, which removes Huawei's activation-lock and
# recovery-key pages from the first-boot guide (the same four keys as Droidmony).
# Do not apply upstream's appkit binary patch: Macmony changes the framework's
# own appfreeze timeout parameter below instead.
# This only edits a temporary source checkout, not the firmware.
python3 - <<'PY'
from pathlib import Path
p = Path("ios/guest/prepare.cc")
lines = p.read_text().splitlines()
assert sum("oobe_page.json" in s for s in lines)==1
lines = [s for s in lines if 'libappkit_native.z.so' not in s]
code='\n'.join(lines)+'\n'
# The framework reads this value in thousandths. 10 schedules the check
# every 30 ms. Give software rendering three normal intervals (9 s).
# Use the same watchdog for all bundles, including the scene manager.
ratio='const.sys.dfx.appfreeze.timeout_unit_time_ratio='
exception=r'hiviewdfx.appfreeze.filter_bundle_name=com.ohos.sceneboard\n'
assert code.count(ratio+'10')==1 and code.count(exception)==1
code=code.replace(ratio+'10',ratio+'3000').replace(exception,'')
# Make the MateBook keyboard discoverable during the initial device scan.
# Keep the lazy host-side fallback for phones and older guests.
assert code.count('inputs(c);')==1
code=code.replace('inputs(c);',r'inputs(c); if(c.get("device.model")=="HAD-W24" && input[2]<0){ input[2]=input_device(2,"msh keyboard","PROP=0\nEV=100003\nKEY=1ffffffffffffff ffffffffffffffff ffffffffffffffff fffffffffffffffe\n"); }')
# The desktop can explicitly request the firmware's full glass material.
material='c.get("rows").empty()||careful>0?"2":c.get("glass","1")'
assert code.count(material)==1
code=code.replace(material,'c.get("device.model")=="HAD-W24" ? c.get("glass","2") : ('+material+')')
old='std::min(W,H)*160/360'
assert code.count(old)==1
code=code.replace(old,'c.num("dpi",std::min(W,H)*160/360)')
entry='bool prepare(const Conf&c)'
marker='empty_dir("chip_prod/etc/init");'
assert code.count(entry)==1 and code.count(marker)==1
code=code.replace(entry,'#include "desktop.inc"\n'+entry)
code=code.replace(marker,marker+' if(c.get("device.model")=="HAD-W24")macmony_pc_drivers();')
old_oobe='if(is_dir("/fw/sys_prod/etc/oobe"))write_file(gen("sys_prod/etc/oobe/oobe_page.json"),"[{\\"key\\":\\"activation_lock\\",\\"action\\":\\"delete\\"},{\\"key\\":\\"activation_lock_fail\\",\\"action\\":\\"delete\\"},{\\"key\\":\\"recover_key\\",\\"action\\":\\"delete\\"},{\\"key\\":\\"recovery_key_cloud\\",\\"action\\":\\"delete\\"}]\\n");'
assert code.count(old_oobe)==1
# Phones keep upstream's four activation/recovery-key deletions. The PC
# firmware has no sys_prod/etc/oobe, so its guide never saw that file; write
# the page list into system/etc/oobe (its /etc) as well and remove the pages
# that need WLAN, Huawei services, or network activation.
phone_keys=['activation_lock','activation_lock_fail','recover_key','recovery_key_cloud']
pc_keys=phone_keys+['wlan','account_login','clouddrive','device_protection_statement','location_service','enhanced_service_statement','service_changed_statement','v_assistant_pc','data_import_ability','upgrade_guide','experience']
def j(keys):
    return '['+','.join('{\\"key\\":\\"%s\\",\\"action\\":\\"delete\\"}'%k for k in keys)+']\\n'
new_oobe=('{ const char *phone="'+j(phone_keys)+'", *pc="'+j(pc_keys)+'"; '
          'if(c.get("device.model")=="HAD-W24") { '
          'write_file(gen("system/etc/oobe/oobe_page.json"),pc); '
          'write_file(gen("sys_prod/etc/oobe/oobe_page.json"),pc); } '
          'else if(is_dir("/fw/sys_prod/etc/oobe")) write_file(gen("sys_prod/etc/oobe/oobe_page.json"),phone); }')
code=code.replace(old_oobe,new_oobe)
p.write_text(code)
# HAD-W24 sys_prod is an ext-family image. Keep it read-only like EROFS.
host=Path("ios/guest/host.cc")
src=host.read_text()
# Graphics buffers and sync fences are passed via SCM_RIGHTS. The default
# 10-datagram queue stalls bursts before the receiving Binder call is queued.
# Apply inside Linux only, before any HarmonyOS processes create sockets.
network_init='swap(); net();'
assert src.count(network_init)==1
src=src.replace(network_init,network_init+'''
  const char *queue="/proc/sys/net/unix/max_dgram_qlen";
  if (std::atoi(read_file(queue).c_str())<4096) put(queue,"4096");
  say("display IPC queue: %s", read_file(queue).c_str());''')
mount='need(p,(std::string("/fw/")+p).c_str(),"erofs",MS_RDONLY,nullptr)'
assert src.count(mount)==1
fs='(conf.get("device.model")=="HAD-W24" && !strcmp(p,"sys_prod")) ? "ext4" : "erofs"'
host.write_text(src.replace(mount,mount.replace('"erofs"',fs)))
PY
python3 pointer.py
gccdir=$(find "$root/usr/lib/gcc/aarch64-alpine-linux-musl" -mindepth 1 -maxdepth 1 -type d | head -1)
clang++ --target=aarch64-alpine-linux-musl --sysroot="$root" --gcc-install-dir="$gccdir" \
    -stdlib=libstdc++ -static -std=c++20 -O2 -march=armv8-a -fno-exceptions \
    -ffunction-sections -Wl,--gc-sections --ld-path="$(command -v ld.lld)" \
    ios/guest/host.cc ios/guest/prepare.cc ios/guest/screen.cc -o "$out/host"
llvm-strip "$out/host"
printf '%s\n' "$revision" > "$out/source-revision"
cp LICENSE "$out/guest-license"
tar -czf "$out/guest-source.tar.gz" LICENSE protocol ios/guest/*.cc ios/guest/*.h ios/guest/desktop.inc

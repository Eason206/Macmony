#!/bin/sh
# Stage a Vulkan loader and the patched KosmicKrisp driver next to Vee's
# virglrenderer. The driver comes from the FX Steam Launcher 1.15.2 release
# (Mesa 959338a325b2ef29977b68cd67fd34df39a97093 plus its KosmicKrisp fixes).
set -eu
out=${1:-build/venus/kk}
cache=build/venus
mkdir -p "$cache"
steamac_ver=1.15.2
steamac_dmg="$cache/FX-Steam-Launcher-$steamac_ver.dmg"
steamac_sha=9671ca77abd2d430bfea05d849f8ad3514b43712977d2c9f09790421daf5981e
utm_ver=5.0.9
utm_dmg="$cache/UTM-$utm_ver.dmg"
utm_sha=1a76ddcf61ab424a5ae1d1b68a16a9b2e84b748716afce905ee77740d8e86127
fetch() {
    url=$1; file=$2; sha=$3
    if [ ! -f "$file" ]; then
        tmp=$(mktemp "$cache/download.XXXXXX")
        trap 'rm -f "$tmp"' EXIT
        curl -q -fLsS --retry 3 --proto '=https' --proto-redir '=https' -o "$tmp" "$url"
        echo "$sha  $tmp" | shasum -a 256 -c -
        trap - EXIT
        mv "$tmp" "$file"
    fi
    echo "$sha  $file" | shasum -a 256 -c -
}
fetch "https://github.com/fxgl/steamac/releases/download/v$steamac_ver/FX-Steam-Launcher-$steamac_ver.dmg" "$steamac_dmg" "$steamac_sha"
fetch "https://github.com/utmapp/UTM/releases/download/v$utm_ver/UTM.dmg" "$utm_dmg" "$utm_sha"
mount=$(mktemp -d "$cache/mount.XXXXXX")
cleanup() {
    for m in "$mount/steamac" "$mount/utm"; do
        [ -d "$m" ] && hdiutil detach -quiet "$m" 2>/dev/null || true
    done
    rm -rf "$mount"
}
trap cleanup EXIT
mkdir -p "$mount/steamac" "$mount/utm"
hdiutil attach -nobrowse -readonly -mountpoint "$mount/steamac" "$steamac_dmg" >/dev/null
hdiutil attach -nobrowse -readonly -mountpoint "$mount/utm" "$utm_dmg" >/dev/null
stage=$(mktemp -d "$cache/kk.XXXXXX")
trap 'rm -rf "$stage"; cleanup' EXIT
mkdir -p "$stage/lib" "$stage/share/vulkan/icd.d" "$stage/licenses"
app=$(find "$mount/steamac" -maxdepth 1 -name '*.app' | head -1)
kk="$app/Contents/Frameworks/libvulkan_kosmickrisp.dylib"
cp "$kk" "$stage/lib/libvulkan_kosmickrisp.dylib"
cp "$mount/utm/UTM.app/Contents/Frameworks/vulkan.1.framework/Versions/A/vulkan.1" "$stage/lib/libvulkan.1.dylib"
chmod 755 "$stage/lib/libvulkan.1.dylib" "$stage/lib/libvulkan_kosmickrisp.dylib"
# UTM signs the loader as a framework. Its signature references the framework's
# Info.plist, so dyld rejects the executable when copied out as a bare dylib.
/usr/bin/codesign --force --sign - "$stage/lib/libvulkan.1.dylib"
/usr/bin/codesign --verify --strict --all-architectures "$stage/lib/libvulkan.1.dylib"
/usr/bin/codesign --verify --strict --all-architectures "$stage/lib/libvulkan_kosmickrisp.dylib"
cp -R "$app/Contents/Resources/licenses/KosmicKrisp-Mesa/." "$stage/licenses/"
printf '%s\n' "steamac-$steamac_ver" > "$stage/.version"
rm -rf "$out"
mkdir -p "$(dirname "$out")"
mv "$stage" "$out"
trap cleanup EXIT
ls -l "$out/lib"

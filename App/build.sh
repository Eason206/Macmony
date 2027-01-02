#!/bin/sh
set -eu
out=$(mktemp -d build/package.XXXXXX)
app="$out/Macmony.app"
res="$app/Contents/Resources"
mkdir -p "$app/Contents/MacOS" "$res" build/art
swiftc -O -target arm64-apple-macos13.0 App/Macmony.swift App/Keys.swift App/PhoneLayout.swift App/PhoneDisplay.swift App/MetalDisplay.swift App/Controls.swift -o "$app/Contents/MacOS/Macmony"
if xcrun --find actool >/dev/null 2>&1 && xcrun actool App/Macmony.icon --compile build/art --platform macosx --minimum-deployment-target 13.0 --app-icon Macmony --output-partial-info-plist build/art.plist --target-device mac --output-format human-readable-text && test -f build/art/Assets.car; then
    cp build/art/Assets.car build/art/Macmony.icns "$res/"
else
    cp App/Macmony.icns "$res/"
fi
cp App/Devices/*.png "$res/"
cp -R App/l10n/*.lproj "$res/"
cp App/Info.plist "$app/Contents/"
sh vm/build.sh
export PATH="${MACMONY_LLVM_BIN:-/opt/homebrew/opt/llvm/bin}:$PATH"
python3 vm/guest/deps.py
mkdir -p "$res/guest"
cp build/guest/host build/guest/source-revision build/guest/guest-source.tar.gz build/guest/guest-license build/guest/fastscan "$res/guest/"
cp vm/guest/pointer.py vm/guest/wallpaper.py vm/guest/build-host.sh vm/guest/deps.py vm/guest/desktop.inc vm/guest/fastscan.inc vm/guest/usbport.inc "$res/guest/"
sh vm/graphics/build.sh
cp build/graphics-pc/front.so "$res/guest/pc-vulkan.so"
mkdir -p "$res/guest/graphics"
cp build/graphics-pc/graphics-source.tar.gz vm/graphics/* "$res/guest/graphics/"
if [ "${MACMONY_BUILD_VENUS:-1}" = 1 ]; then
    sh vm/venus/build.sh "$res/guest"
    mkdir -p "$res/venus"
    for file in host front.so guest-license guest-source.tar.gz source-revision; do cp "build/venus-guest/$file" "$res/venus/"; done
    sh vm/venus/bundle.sh "$res/venus"
    sh vm/venus/kk-bundle.sh build/venus/kk
    cp -R build/venus/kk "$res/venus/kk"
    cp vm/venus/* "$res/venus/"
    xcrun clang -arch arm64 -mmacosx-version-min=26.0 -dynamiclib -framework AppKit \
        vm/venus/headless-cocoa.m -o "$res/venus/headless-cocoa.dylib"
fi
cp build/stage build/dispatch build/libmacmony.so build/scanout.bin build/ref/unicorn/msh "$res/"

ditto build/bin/worker "$res/worker"
src=${DROIDMONY_SRC:-build/Droidmony}
mkdir -p "$res/Source"
git -C "$src" archive HEAD runtime native/image.cc LICENSE | tar -xf - -C "$res/Source"
cp build-reference.sh "$res/Source/"
cp build/ref/unicorn/main.cc "$res/Source/main-unicorn.cc"
mkdir -p "$res/Notices"
cp notices/* "$res/Notices/"
cp LICENSE "$res/Notices/Macmony-AGPL-3.0.txt"
if [ "${MACMONY_BUILD_VENUS:-1}" = 1 ]; then
    cp -R build/venus/kk/licenses "$res/Notices/KosmicKrisp-Mesa"
fi
cp "$("${PY:-.venv/bin/python}" -c 'import sysconfig; print(sysconfig.get_path("stdlib"))')/LICENSE.txt" "$res/Notices/Python.txt"
codesign --force --deep --sign - "$app"
codesign --verify --deep --strict "$app"
ditto -c -k --norsrc --noextattr --keepParent "$app" "$out/Macmony-arm64.zip"
# Keep a live bundle in place. Moving it breaks Finder references and can
# disrupt a running VM when its worker loads resources later in the session.
mv "$out/Macmony-arm64.zip" build/Macmony-arm64.zip
if ps -axo comm= | grep -Fq "$PWD/build/Macmony.app/Contents/"; then
    mv "$app" "$out/next-build.bundle"
    echo "Macmony 使用中，已保留运行版本。新版见 build/Macmony-arm64.zip"
else
    if test -d build/Macmony.app; then mv build/Macmony.app "$out/previous.bundle"; fi
    mv "$app" build/Macmony.app
fi

#!/bin/sh
set -eu
out=$(mktemp -d build/package.XXXXXX)
app="$out/Macmony.app"
res="$app/Contents/Resources"
mkdir -p "$app/Contents/MacOS" "$res" build/art
swiftc -target arm64-apple-macos13.0 App/Macmony.swift App/Keys.swift App/PhoneDisplay.swift -o "$app/Contents/MacOS/Macmony"
if xcrun actool App/Macmony.icon --compile build/art --platform macosx --minimum-deployment-target 13.0 --app-icon Macmony --output-partial-info-plist build/art.plist --target-device mac --output-format human-readable-text && test -f build/art/Assets.car; then
    cp build/art/Assets.car build/art/Macmony.icns "$res/"
else
    cp App/Macmony.icns "$res/"
fi
cp App/Devices/*.png "$res/"
cp App/Info.plist "$app/Contents/"
sh vm/build.sh
cp build/stage build/modeset build/scanout.bin build/ref/unicorn/msh "$res/"

ditto build/bin/worker "$res/worker"
src=${DROIDMONY_SRC:-build/Droidmony}
mkdir -p "$res/Source"
git -C "$src" archive HEAD runtime native/image.cc LICENSE | tar -xf - -C "$res/Source"
cp build-reference.sh "$res/Source/"
cp build/ref/unicorn/main.cc "$res/Source/main-unicorn.cc"
mkdir -p "$res/Notices"
cp notices/* "$res/Notices/"
cp "$(.venv/bin/python -c 'import sysconfig; print(sysconfig.get_path("stdlib"))')/LICENSE.txt" "$res/Notices/Python.txt"
codesign --force --deep --sign - "$app"
codesign --verify --deep --strict "$app"
ditto -c -k --norsrc --noextattr --keepParent "$app" "$out/Macmony-arm64.zip"
if test -d build/Macmony.app; then mv build/Macmony.app "$out/Previous.app"; fi
mv "$app" build/Macmony.app
mv "$out/Macmony-arm64.zip" build/Macmony-arm64.zip

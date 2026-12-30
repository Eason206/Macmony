#!/bin/sh
set -eu
.venv/bin/pyinstaller --clean --noconfirm --onedir --collect-submodules unicorn --target-arch arm64 --collect-binaries unicorn --collect-submodules elftools --specpath build --distpath build/bin --workpath build/freeze worker.py

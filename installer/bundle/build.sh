#!/usr/bin/env bash
# Linux cross-build. Use a new directory so old files cannot enter the package.
set -euo pipefail
cd "$(dirname "$0")/../.."
deps=$(realpath "${1:?directory of unpacked win-64 conda packages}")
work=$(realpath -m "${2:?new build directory}")
mkdir "$work"
payload="$work/stage"
mkdir "$payload"
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$work/target}"
target=x86_64-pc-windows-gnu
for project in native desktop; do
    cargo build --locked --release --manifest-path "$project/Cargo.toml" --target "$target"
done
echo '1 ICON "assets/vision.ico"' > "$work/app.rc"
x86_64-w64-mingw32-windres "$work/app.rc" -O coff -o "$work/app.res"
x86_64-w64-mingw32-gcc -Os -municode -mwindows -s installer/bundle/launcher.c "$work/app.res" -o "$payload/OrbPriceVision.exe"
grep -E '^(numpy|pillow|winrt|keyboard|typing_extensions)' requirements.txt > "$work/runtime.txt"
python -m pip install --no-compile --platform win_amd64 --python-version 312 --only-binary=:all: \
    --target "$payload/runtime/Lib/site-packages" -r "$work/runtime.txt"
python installer/bundle/stage.py "$deps" "$CARGO_TARGET_DIR/$target/release" "$payload"
python installer/bundle/package.py "$payload" "$work/dist"
(cd "$work/dist" && sha256sum OrbPriceVision-*.zip OrbPriceVision-Setup*.exe > SHA256SUMS.txt)

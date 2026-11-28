#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

python=.build-venv/bin/python
if [[ ! -x "$python" || ! -x .build-venv/bin/deno ]]; then
    printf '%s\n' 'Run bash tools/setup_linux.sh before building the AppImage.' >&2
    exit 1
fi
uv --no-cache pip install --system-certs --link-mode copy --python "$python" 'pyinstaller==6.22.3'

mkdir -p build dist
work=$(mktemp -d "$PWD/build/aurora-appimage.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
appdir="$work/Aurora.AppDir"
mkdir -p "$appdir/usr/bin" "$appdir/usr/lib"

curl -fsSL --retry 3 \
    https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage \
    -o "$work/appimagetool"
curl -fsSL --retry 3 \
    https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64 \
    -o "$work/runtime"
(
    cd "$work"
    sha256sum --check <<'CHECKSUMS'
ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0  appimagetool
2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d  runtime
CHECKSUMS
)
chmod +x "$work/appimagetool"

PYINSTALLER_CONFIG_DIR="$work/cache" "$python" -m PyInstaller \
    --noconfirm --clean --onedir --name AuroraMusicPlayer \
    --specpath "$work" --workpath "$work/pyinstaller" --distpath "$work/frozen" \
    --add-data "$PWD/assets:assets" --add-data "$PWD/fonts:fonts" \
    --collect-all yt_dlp --collect-all yt_dlp_ejs --collect-all ytmusicapi \
    --copy-metadata PyQt6 --copy-metadata PyQt6-Qt6 --copy-metadata yt-dlp \
    player.py
mv "$work/frozen/AuroraMusicPlayer" "$appdir/usr/lib/aurora"
install -m 755 .build-venv/bin/deno "$appdir/usr/bin/deno"
install -m 755 tools/appimage/AppRun "$appdir/AppRun"
install -m 644 tools/appimage/AuroraMusicPlayer.desktop "$appdir/"
"$python" - "$appdir/AuroraMusicPlayer.png" <<'PY'
import sys

from PyQt6.QtGui import QImageReader

icon = QImageReader("assets/aurora.ico")
if not icon.jumpToImage(icon.imageCount() - 1) or not icon.read().save(sys.argv[1]):
    raise SystemExit("Could not read the bundled Aurora icon")
PY

filename=AuroraMusicPlayer-x86_64.AppImage
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$work/appimagetool" \
    --no-appstream --runtime-file "$work/runtime" "$appdir" "$work/$filename"
timeout 90s "$work/$filename" --appimage-extract-and-run --smoke-test
install -m 755 "$work/$filename" "dist/$filename"
(
    cd dist
    sha256sum "$filename" > "$filename.sha256"
)
printf 'Built and tested dist/%s\n' "$filename"

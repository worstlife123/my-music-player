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

cache_dir="${AURORA_APPIMAGE_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/aurora-appimage-tools}"
mkdir -p "$cache_dir"

APPIMAGETOOL_SHA256="ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"
RUNTIME_SHA256="2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d"

verify_sha256() {
    local file="$1"
    local expected="$2"
    [[ -f "$file" ]] || return 1
    local actual
    actual=$(sha256sum "$file" | awk '{print $1}')
    [[ "$actual" == "$expected" ]]
}

download_verified_tool() {
    local name="$1"
    local url="$2"
    local expected_sha="$3"
    local gh_repo="$4"
    local gh_tag="$5"
    local gh_asset="$6"
    local dest="$work/$name"
    local cached="$cache_dir/$name-$expected_sha"

    if verify_sha256 "$cached" "$expected_sha"; then
        cp -f "$cached" "$dest"
        return 0
    fi

    local attempt
    for attempt in 1 2 3; do
        rm -f "$dest.tmp"
        if curl -fsSL --retry 6 --retry-delay 2 --retry-all-errors \
            --connect-timeout 15 --max-time 120 "$url" -o "$dest.tmp" \
            && verify_sha256 "$dest.tmp" "$expected_sha"; then
            mv -f "$dest.tmp" "$cached"
            cp -f "$cached" "$dest"
            return 0
        fi
        sleep $((attempt * 2))
    done

    if command -v gh >/dev/null 2>&1 && [[ -n "${GH_TOKEN:-}" ]]; then
        rm -f "$dest.tmp"
        if gh release download "$gh_tag" --repo "$gh_repo" --pattern "$gh_asset" \
            --output "$dest.tmp" --clobber \
            && verify_sha256 "$dest.tmp" "$expected_sha"; then
            mv -f "$dest.tmp" "$cached"
            cp -f "$cached" "$dest"
            return 0
        fi
    fi

    printf 'Failed to download verified %s from %s\n' "$name" "$url" >&2
    return 1
}

download_verified_tool \
    "appimagetool" \
    "https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage" \
    "$APPIMAGETOOL_SHA256" \
    "AppImage/appimagetool" \
    "1.9.1" \
    "appimagetool-x86_64.AppImage"

download_verified_tool \
    "runtime" \
    "https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64" \
    "$RUNTIME_SHA256" \
    "AppImage/type2-runtime" \
    "20251108" \
    "runtime-x86_64"

chmod +x "$work/appimagetool"

PYINSTALLER_CONFIG_DIR="$work/cache" "$python" -m PyInstaller \
    --noconfirm --clean --onedir --name AuroraMusicPlayer \
    --specpath "$work" --workpath "$work/pyinstaller" --distpath "$work/frozen" \
    --add-data "$PWD/assets:assets" --add-data "$PWD/fonts:fonts" \
    --hidden-import aurora_network_core --hidden-import requests --hidden-import certifi \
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

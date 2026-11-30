#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

if [[ "$(uname -s)" != Linux || "$(uname -m)" != x86_64 ]]; then
    printf '%s\n' 'This setup script targets Linux x86-64 with glibc.' >&2
    exit 1
fi

venv=.build-venv
if [[ ! -x "$venv/bin/python" ]]; then
    uv --no-cache venv --python "$(command -v python3.13)" "$venv"
fi
"$venv/bin/python" -c 'import sys; assert sys.version_info[:2] == (3, 13), "Expected Python 3.13"'
uv --no-cache pip install --system-certs --link-mode copy --python "$venv/bin/python" \
    -r requirements-linux.txt
uv --no-cache pip check --python "$venv/bin/python"

# yt-dlp enables Deno by default for YouTube JavaScript challenges.
npm_cache=$(mktemp -d)
trap 'rm -rf -- "$npm_cache"' EXIT
npm --registry https://registry.npmjs.org --cache "$npm_cache" \
    --fetch-retries=5 --fetch-retry-mintimeout=2000 \
    --no-update-notifier install --prefix "$venv/deno" --no-save --no-package-lock \
    --ignore-scripts --no-audit --no-fund @deno/linux-x64-glibc@2.9.6
if [[ ! -e "$venv/bin/deno" && ! -L "$venv/bin/deno" ]]; then
    ln -s ../deno/node_modules/@deno/linux-x64-glibc/deno "$venv/bin/deno"
fi
"$venv/bin/deno" --version

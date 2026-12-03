#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"

if ! python3 -m pip --version >/dev/null 2>&1; then
    echo "error: python3-pip is required to vendor RNS/LXMF" >&2
    exit 1
fi

rm -rf vendor
python3 -m pip install \
    --quiet \
    --disable-pip-version-check \
    --no-deps \
    --no-compile \
    --target vendor \
    "rns==1.6.2" \
    "lxmf==1.3.2"

rm -rf vendor/*/__pycache__ vendor/__pycache__
python3 -m py_compile main.py rcchat/*.py

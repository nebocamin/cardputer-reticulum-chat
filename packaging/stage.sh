#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"

install -d "$STAGE$APP_INSTALL_DIR"
install -m 0644 "$HERE/main.py" "$STAGE$APP_INSTALL_DIR/main.py"
cp -a "$HERE/rcchat" "$STAGE$APP_INSTALL_DIR/rcchat"

if [ -d "$HERE/vendor" ]; then
    cp -a "$HERE/vendor" "$STAGE$APP_INSTALL_DIR/vendor"
fi

find "$STAGE$APP_INSTALL_DIR" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true

tmp=$(mktemp)
cat >"$tmp" <<EOF
#!/bin/sh
APP_DIR="$APP_INSTALL_DIR"
PYTHONPATH="\$APP_DIR/vendor\${PYTHONPATH:+:\$PYTHONPATH}" exec python3 "\$APP_DIR/main.py" "\$@"
EOF
install -d "$STAGE$INSTALL_PREFIX/bin"
install -m 0755 "$tmp" "$STAGE$INSTALL_PREFIX/bin/reticulum-chat"
rm -f "$tmp"

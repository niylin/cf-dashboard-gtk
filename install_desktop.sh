#!/usr/bin/env bash

set -e

APP_NAME="DNS Dashboard"
APP_ID="cloudflare.dns.dashboard"
DESKTOP_NAME="dns-dashboard.desktop"

# 当前脚本目录（关键）
BASE_DIR="$(cd "$(dirname "$0")" && pwd)"

EXEC_PATH="${BASE_DIR}/app.py"
ICON_PATH="${BASE_DIR}/dashboard.png"

INSTALL_DIR="${HOME}/.local/share/applications"
DESKTOP_FILE="${INSTALL_DIR}/${DESKTOP_NAME}"

mkdir -p "${INSTALL_DIR}"

cat > "${DESKTOP_FILE}" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Terminal=false
Name=${APP_NAME}
Comment=Manage your Cloudflare DNS records with a modern GTK 4 UI
Exec=python3 ${EXEC_PATH}
Path=${BASE_DIR}
Icon=${ICON_PATH}
Categories=Network;Utility;
StartupWMClass=${APP_ID}
EOF

echo "[OK] Installed: ${DESKTOP_FILE}"

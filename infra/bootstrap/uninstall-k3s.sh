#!/usr/bin/env bash
# Remove k3s and the firewall guard completely.  sudo ./infra/bootstrap/uninstall-k3s.sh
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "must run as root (sudo)"; exit 1; }
[[ -x /usr/local/bin/k3s-uninstall.sh ]] && /usr/local/bin/k3s-uninstall.sh
systemctl disable --now k3s-guard.service 2>/dev/null || true
rm -f /etc/systemd/system/k3s-guard.service /etc/k3s-guard.nft
systemctl daemon-reload
echo "k3s removed."

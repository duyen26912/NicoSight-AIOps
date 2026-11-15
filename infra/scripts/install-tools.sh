#!/usr/bin/env bash
# Installs pinned helm + helmfile into ~/.local/bin (no sudo).
set -euo pipefail
HELM_VERSION="v3.22.1"
HELMFILE_VERSION="1.8.3"
BIN="$HOME/.local/bin"
mkdir -p "$BIN"
arch="$(uname -m)"; case "$arch" in x86_64) arch=amd64;; aarch64) arch=arm64;; esac
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT

if ! "$BIN/helm" version --short 2>/dev/null | grep -q "$HELM_VERSION"; then
  echo ">> helm $HELM_VERSION"
  curl -fsSL "https://get.helm.sh/helm-${HELM_VERSION}-linux-${arch}.tar.gz" | tar xz -C "$tmp"
  install -m 755 "$tmp/linux-${arch}/helm" "$BIN/helm"
fi
if ! "$BIN/helmfile" version 2>/dev/null | grep -q "$HELMFILE_VERSION"; then
  echo ">> helmfile $HELMFILE_VERSION"
  curl -fsSL "https://github.com/helmfile/helmfile/releases/download/v${HELMFILE_VERSION}/helmfile_${HELMFILE_VERSION}_linux_${arch}.tar.gz" | tar xz -C "$tmp"
  install -m 755 "$tmp/helmfile" "$BIN/helmfile"
fi
"$BIN/helm" version --short
"$BIN/helmfile" version 2>/dev/null | grep -i version | head -1

#!/usr/bin/env bash
# Tạo bản release production: annotated tag vX.Y.Z trên origin/main rồi đẩy lên GitHub.
# .github/workflows/release.yml lo phần còn lại (gắn tag image, GitHub Release, deploy production).
#
#   make release VERSION=v0.1.0
#
# Quy ước (semver): X.Y.Z tăng Z khi chỉ sửa lỗi, Y khi thêm tính năng, X = 1 từ Demo Day.
# Tag không bao giờ xoá hay dời; release lỗi thì ra bản mới.
set -euo pipefail

VERSION="${1:-}"
if [[ ! "$VERSION" =~ ^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]]; then
  echo "Dùng: make release VERSION=vX.Y.Z (nhận: '${VERSION}')" >&2
  exit 1
fi

git fetch --quiet --tags origin main
target=$(git rev-parse origin/main)

if git rev-parse -q --verify "refs/tags/${VERSION}" > /dev/null \
  || git ls-remote --exit-code --tags origin "refs/tags/${VERSION}" > /dev/null; then
  echo "Tag ${VERSION} đã tồn tại. Không dời tag release; chọn số mới." >&2
  exit 1
fi

prev=$(git describe --tags --abbrev=0 --match 'v[0-9]*' "$target" 2> /dev/null || true)
echo "Release ${VERSION} trên origin/main = $(git log -1 --format='%h %s' "$target")"
if [ -n "$prev" ]; then
  echo "Bản trước: ${prev}. Các commit mới:"
  git log --oneline --no-merges "${prev}..${target}" | sed 's/^/  /'
else
  echo "Đây là bản release đầu tiên."
fi

read -r -p "Tạo và đẩy tag ${VERSION}? [y/N] " ok
[ "$ok" = y ] || [ "$ok" = Y ] || { echo "Huỷ."; exit 1; }

git tag -a "$VERSION" -m "Release ${VERSION}" "$target"
git push origin "refs/tags/${VERSION}"
echo "Đã đẩy ${VERSION}. Theo dõi: gh run list --workflow release.yml"

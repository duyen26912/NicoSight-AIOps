#!/usr/bin/env bash
# Chặn push thẳng lên main/develop: mọi thay đổi vào 2 nhánh này phải đi qua PR.
# Gọi từ pre-push hook (scripts/setup_hooks.sh), đọc stdin của git:
#   <local ref> <local sha> <remote ref> <remote sha>
# Repo private gói Free không bật được branch protection nên đây là lớp chặn phía client;
# CI (.github/workflows/pr-only.yml) báo đỏ nếu vẫn có commit lọt lên mà không qua PR.
# Trường hợp khẩn cấp (đã thống nhất với team): ALLOW_PROTECTED_PUSH=1 git push ...
# Không dùng --no-verify vì nó bỏ qua luôn bước nộp AI log.
PROTECTED="main develop"

[ "${ALLOW_PROTECTED_PUSH:-0}" = "1" ] && exit 0

blocked=0
while read -r _local_ref _local_sha remote_ref _remote_sha; do
  [ -z "$remote_ref" ] && continue
  branch="${remote_ref#refs/heads/}"
  for p in $PROTECTED; do
    if [ "$branch" = "$p" ]; then
      echo "[pr-only] Không push thẳng lên '$p'. Tạo nhánh feat/... rồi mở PR:" >&2
      echo "          git switch -c feat/<ten-ngan> && git push -u origin HEAD && gh pr create --base $p" >&2
      blocked=1
    fi
  done
done
exit $blocked

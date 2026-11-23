#!/usr/bin/env bash
# G3-11 – Tải RE1-OB, RE2-OB, RE2-SS, RE2-TT, RE3-OB vào data/ (gitignore) rồi xuất đề mù.
#
#   pip install -r requirements.txt -r requirements-bench.txt
#   bash scripts/download_rcaeval.sh            # DATA=/đường/dẫn để đổi thư mục gốc (mặc định data)
#
# Các bước (chạy lại an toàn: bước nào đã xong và hợp lệ thì bỏ qua):
#   1. curl zip từ Zenodo 14590730 → $DATA/raw/zips/, ghi sha256 vào data/MANIFEST (file này được commit)
#   2. giải nén → $DATA/raw/RE1/RE1-OB, $DATA/raw/RE2/RE2-OB, ... (layout RCAEval cần)
#   3. rcaeval-agent export → $DATA/rcaeval/_staging/<ds>/ (id ẩn danh) + <ds>.answers.jsonl
#   4. scripts/inspect_rcaeval.py: kiểm số case + lưới RE2-OB 5×6×3 (lệch → dừng, báo nhóm sửa PRD)
#   5. scripts/blind_export.py → $DATA/rcaeval/blind/ (alert_time) + $DATA/rcaeval/answers/
#
# data/MANIFEST: dòng "# ..." là chú thích; dòng dữ liệu "<sha256>  <NAME>.zip" (kiểm tay được bằng
# `grep -v '^#' data/MANIFEST | (cd $DATA/raw/zips && sha256sum -c)`).
set -euo pipefail

cd "$(dirname "$0")/.."
DATA=${DATA:-data}
ZENODO="https://zenodo.org/records/14590730/files"
MANIFEST=data/MANIFEST
RCAEVAL_VERSION=1.12.0
NAMES=(RE1-OB RE2-OB RE2-SS RE2-TT RE3-OB)
PY=${PYTHON:-python3}
command -v "$PY" >/dev/null 2>&1 || PY=python

need() { command -v "$1" >/dev/null 2>&1 || { echo "thiếu lệnh: $1" >&2; exit 1; }; }
need curl; need unzip; need sha256sum; need rcaeval-agent

mkdir -p "$DATA/raw/zips" "$DATA/rcaeval/_staging" "$(dirname "$MANIFEST")"
[ -f "$MANIFEST" ] || printf '# rcaeval==%s · zenodo:14590730\n' "$RCAEVAL_VERSION" > "$MANIFEST"

recorded_sha() { awk -v f="$1.zip" '$1 !~ /^#/ && $2 == f {print $1}' "$MANIFEST"; }
sha_of() { sha256sum "$1" | cut -d' ' -f1; }
record() { printf '%s  %s.zip\n' "$2" "$1" >> "$MANIFEST"; }

download() {  # $1 = NAME; tải về .part, kiểm sha trước khi đặt tên thật
  local name=$1 zip="$DATA/raw/zips/$1.zip" want got
  want=$(recorded_sha "$name")
  if [ -f "$zip" ]; then
    got=$(sha_of "$zip")
    if [ -z "$want" ]; then record "$name" "$got"; echo "[ghi] $name.zip đã có, ghi sha256 vào MANIFEST"; return; fi
    if [ "$got" = "$want" ]; then echo "[skip] $name.zip sha256 khớp MANIFEST"; return; fi
    echo "[tải lại] $name.zip sha256 khác MANIFEST" >&2; rm -f "$zip"
  fi
  echo "[tải] $name.zip"
  if ! curl -fL --retry 3 --retry-delay 5 -C - -o "$zip.part" "$ZENODO/$name.zip?download=1"; then
    # .part hỏng / đã đủ (416) → tải lại từ đầu một lần
    rm -f "$zip.part"
    curl -fL --retry 3 --retry-delay 5 -o "$zip.part" "$ZENODO/$name.zip?download=1"
  fi
  got=$(sha_of "$zip.part")
  if [ -n "$want" ] && [ "$got" != "$want" ]; then
    rm -f "$zip.part"
    echo "sha256 của $name.zip khác MANIFEST ($got ≠ $want): Zenodo đổi file? Dừng." >&2
    exit 1
  fi
  mv "$zip.part" "$zip"
  [ -n "$want" ] || record "$name" "$got"
}

extract() {  # $1 = NAME → $DATA/raw/<SUITE>/<NAME>, nguyên tử; chấp nhận zip có hoặc không có thư mục gốc
  local name=$1 suite=${1%%-*} final tmp
  final="$DATA/raw/$suite/$name"
  [ -d "$final" ] && { echo "[skip] đã giải nén $name"; return; }
  tmp="$DATA/raw/.tmp-$name"
  rm -rf "$tmp"; mkdir -p "$tmp" "$DATA/raw/$suite"
  echo "[giải nén] $name"
  unzip -q "$DATA/raw/zips/$name.zip" -d "$tmp"
  if [ -d "$tmp/$name" ]; then mv "$tmp/$name" "$final"
  elif [ -d "$tmp/$suite/$name" ]; then mv "$tmp/$suite/$name" "$final"
  else mv "$tmp" "$final"; tmp=""
  fi
  [ -n "$tmp" ] && rm -rf "$tmp"
  [ -d "$final" ] || { echo "giải nén $name không ra $final" >&2; exit 1; }
}

export_ds() {  # $1 = ds; bỏ qua chỉ khi đủ manifest + answers
  local ds=$1 staging="$DATA/rcaeval/_staging" upper suite root
  upper=$(printf %s "$ds" | tr a-z A-Z); suite=${upper%%-*}
  root="$DATA/raw/$suite/$upper"  # --data-root của RCAEval là thư mục của CHÍNH bộ đó, không phải $DATA/raw
  if [ -f "$staging/$ds/manifest.json" ] && [ -s "$staging/$ds.answers.jsonl" ]; then
    echo "[skip] export $ds đã có"; return
  fi
  rm -rf "${staging:?}/$ds" "$staging/$ds.answers.jsonl"
  echo "[export] $ds"
  if ! rcaeval-agent export --dataset "$ds" --out "$staging" --data-root "$root"; then
    # Chỉ re1-ob có lý do đã biết (RCAEval map re1-ob sang đường dẫn cũ data/online-boutique). Bộ khác lỗi
    # là lỗi thật (thiếu pyarrow, sai đường dẫn...): dừng, không để RCAEval tải bản không qua MANIFEST.
    [ "$ds" = re1-ob ] || { echo "export $ds lỗi khi đọc $root: dừng (sửa lỗi rồi chạy lại)" >&2; exit 1; }
    echo "[export] $ds không đọc được từ $root; để RCAEval tự tải: dữ liệu này KHÔNG qua sha256 trong" \
      "MANIFEST (ghi chú vào PR)" >&2
    rm -rf "${staging:?}/$ds" "$staging/$ds.answers.jsonl"
    local abs; abs=$(cd "$staging" && pwd)
    (cd "$DATA/raw" && rcaeval-agent export --dataset "$ds" --out "$abs")
  fi
  [ -s "$staging/$ds.answers.jsonl" ] || { echo "export $ds không ra $ds.answers.jsonl" >&2; exit 1; }
}

for name in "${NAMES[@]}"; do download "$name"; extract "$name"; done
for ds in re1-ob re2-ob re2-ss re2-tt re3-ob; do export_ds "$ds"; done

"$PY" scripts/inspect_rcaeval.py --staging "$DATA/rcaeval/_staging"
"$PY" scripts/blind_export.py --staging "$DATA/rcaeval/_staging" --out "$DATA/rcaeval"
echo "Xong. Đề mù: $DATA/rcaeval/blind  ·  đáp án (chỉ eval/bench đọc): $DATA/rcaeval/answers"

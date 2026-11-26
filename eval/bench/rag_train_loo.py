"""Đo truy hồi thẻ sự cố Train (G4-07): leave-one-out trên chính tập Train, không chạm Dev / Test.

    python eval/bench/rag_train_loo.py                      # embedding giả (từ vựng), không gọi mạng
    python eval/bench/rag_train_loo.py --embedder openai    # text-embedding-3-small (cần OPENAI_API_KEY)
    python eval/bench/rag_train_loo.py --json out.json

Mỗi thẻ: truy vấn = phần dấu hiệu (bỏ tiêu đề và mục "Kết luận", tức không lộ service gốc / loại lỗi), tìm trong
các thẻ còn lại theo cosine như pgvector làm (vector của thẻ = vector kho đang lưu: `card_embed_text`, cũng chỉ phần
dấu hiệu), rồi chấm:
- fault@1: loại lỗi của thẻ gần nhất đúng; fault@3: có trong 3 thẻ gần nhất; vote@3: loại lỗi đa số của top-3 đúng.
- baseline: luôn đoán loại lỗi phổ biến nhất (tỉ lệ lớp lớn nhất) để biết truy hồi có hơn đoán mò.

RE1-OB có 5 lần lặp cho mỗi (service, loại lỗi), nên LOO thường lạc quan (hàng xóm là lần lặp khác của cùng sự cố).
`--exclude-same-service` bỏ mọi thẻ cùng bộ + cùng service gốc: loại lỗi phải học từ service khác.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.ingest_knowledge import card_embed_text  # noqa: E402
from src.services.vector_store import Embedder, HashEmbedder  # noqa: E402

CARDS = ROOT / "knowledge" / "train_incidents" / "cards.jsonl"


def signature_query(content: str) -> str:
    """Truy vấn LOO = phần dấu hiệu của thẻ (không có đáp án), đúng phần kho đem nhúng."""
    return card_embed_text(content)


def _cos(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def loo(cards: list[dict], embedder: Embedder, k: int = 3, *, exclude_same_service: bool = False) -> dict:
    # Thẻ và truy vấn cùng là phần dấu hiệu nên vector giống hệt: một lần nhúng cho cả hai (bỏ chính nó khi xếp hạng).
    docs = embedder.embed([signature_query(c["content"]) for c in cards])
    queries = docs
    rows = []
    for i, card in enumerate(cards):
        scored = sorted(
            (
                (_cos(queries.vectors[i], docs.vectors[j]), j)
                for j in range(len(cards))
                if j != i
                and not (
                    exclude_same_service
                    and (cards[j]["dataset"], cards[j]["service"]) == (card["dataset"], card["service"])
                )
            ),
            reverse=True,
        )[:k]
        faults = [cards[j]["fault"] for _, j in scored]
        vote = Counter(faults).most_common(1)[0][0]
        rows.append(
            {
                "id": card["id"],
                "dataset": card["dataset"],
                "fault": card["fault"],
                "top": [cards[j]["id"] for _, j in scored],
                "top_faults": faults,
                "fault_at_1": faults[0] == card["fault"],
                "fault_at_k": card["fault"] in faults,
                "vote_at_k": vote == card["fault"],
            }
        )

    def rate(subset: list[dict], key: str) -> float:
        return round(sum(r[key] for r in subset) / len(subset), 3) if subset else 0.0

    groups = {"all": rows} | {
        ds: [r for r in rows if r["dataset"] == ds] for ds in sorted({r["dataset"] for r in rows})
    }
    summary = {}
    for name, subset in groups.items():
        counts = Counter(r["fault"] for r in subset)
        summary[name] = {
            "n": len(subset),
            "fault_at_1": rate(subset, "fault_at_1"),
            f"fault_at_{k}": rate(subset, "fault_at_k"),
            f"vote_at_{k}": rate(subset, "vote_at_k"),
            "baseline_majority": round(counts.most_common(1)[0][1] / len(subset), 3) if subset else 0.0,
            "faults": dict(sorted(counts.items())),
        }
    per_fault = {
        f: {"n": len(rs), "fault_at_1": rate(rs, "fault_at_1"), f"fault_at_{k}": rate(rs, "fault_at_k")}
        for f in sorted({r["fault"] for r in rows})
        for rs in [[r for r in rows if r["fault"] == f]]
    }
    return {
        "embedding_model": docs.model,
        "input_tokens": docs.input_tokens,
        "cost_usd": round(docs.cost_usd, 6),
        "k": k,
        "exclude_same_service": exclude_same_service,
        "summary": summary,
        "per_fault": per_fault,
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cards", type=Path, default=CARDS)
    parser.add_argument("--embedder", choices=["hash", "openai"], default="hash")
    parser.add_argument("-k", type=int, default=3)
    parser.add_argument("--exclude-same-service", action="store_true", help="bỏ thẻ cùng bộ + cùng service gốc")
    parser.add_argument("--json", type=Path, help="ghi kết quả đầy đủ (kể cả từng thẻ)")
    args = parser.parse_args(argv)
    cards = [json.loads(line) for line in args.cards.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.embedder == "openai":
        from src.config import Settings
        from src.services.vector_store import make_embedder

        embedder = make_embedder(Settings())
        if embedder is None:
            print("Thiếu OPENAI_API_KEY", file=sys.stderr)
            return 2
    else:
        embedder = HashEmbedder()
    result = loo(cards, embedder, args.k, exclude_same_service=args.exclude_same_service)
    k = args.k
    mode = ", bỏ thẻ cùng service" if args.exclude_same_service else ""
    print(f"Embedding {result['embedding_model']}, k={k}{mode}, {result['input_tokens']} token, {result['cost_usd']} USD")
    print(f"| Nhóm | n | fault@1 | fault@{k} | vote@{k} | đoán lớp lớn nhất |")
    print("|---|---|---|---|---|---|")
    for name, s in result["summary"].items():
        print(
            f"| {name} | {s['n']} | {s['fault_at_1']} | {s[f'fault_at_{k}']} | {s[f'vote_at_{k}']} | {s['baseline_majority']} |"
        )
    print()
    print(f"| Loại lỗi | n | fault@1 | fault@{k} |")
    print("|---|---|---|---|")
    for f, s in result["per_fault"].items():
        print(f"| {f} | {s['n']} | {s['fault_at_1']} | {s[f'fault_at_{k}']} |")
    if args.json:
        args.json.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

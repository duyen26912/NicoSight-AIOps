"""Phát lại alert của một đợt bench qua `IncidentService` (gom alert) — offline, không cần cluster (MVP-26).

    python eval/live/regroup.py eval/live/runs/<batch> [--raw-topology] [--late-minutes N]

Lấy mọi alert trong `cases/*.json`, mốc trigger / resolve lấy từ timeline incident (lúc backend nhận;
`received_at` bị ghi đè khi Alertmanager gửi lặp, `ends_at` sớm hơn lúc resolve đến), sắp theo thời gian, đưa
qua `IncidentService.ingest` với topology lấy từ recording đầu tiên của đợt. Đếm số incident mở trong cửa sổ của
mỗi lần tiêm → `detection.one_incident_rate` theo luật gom hiện tại. Dùng để thử luật gom mới trên dữ liệu thật
mà không phải tiêm lại.

G6-21: phát lại cả mốc khắc phục thành công (`execution_finished` … `executed` → incident `resolved`, như HITL),
vì incident đóng sớm lúc alert còn cháy là nguồn tách incident ở bd2. `--late-minutes 0` = luật trước G6-21 (alert
đến trễ sau khi incident đóng mở incident mới); mặc định = INCIDENT_LATE_ALERT_MINUTES.

Giới hạn: snapshot chỉ chứa alert thuộc incident mở trong cửa sổ các lần tiêm; alert ngoài cửa sổ không có.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.datasources.base import EdgeSample  # noqa: E402
from src.evidence.known_topology import with_known_edges  # noqa: E402
from src.evidence.topology import build_service_graph  # noqa: E402
from src.models.incident import Alert  # noqa: E402
from src.services.incident_service import IncidentService  # noqa: E402

SETTLE = timedelta(minutes=5)  # = eval/live/run_bench.py SETTLE (yên tối thiểu giữa hai case)


def _ts(s: str):
    return Alert.model_validate({"source": "alertmanager", "dedup_key": "t", "name": "t", "starts_at": s}).starts_at


def load_topology(batch: Path, raw: bool):
    for rec in sorted((batch / "recordings").glob("*.json.gz")):
        with gzip.open(rec, "rt", encoding="utf-8") as f:
            doc = json.load(f)
        for c in doc["calls"]:
            if c["method"] == "topology":
                graph = build_service_graph([EdgeSample(**e) for e in c["result"]])
                return graph if raw else with_known_edges(graph)
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("batch", type=Path)
    ap.add_argument("--raw-topology", action="store_true", help="Không bù cạnh Online Boutique (như trước MVP-26)")
    ap.add_argument("--late-minutes", type=int, default=None,
                    help="cửa sổ gắn alert đến trễ vào incident vừa đóng (0 = tắt, như trước G6-21)")
    args = ap.parse_args(argv)

    snaps = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((args.batch / "cases").glob("*.json"))]
    # Mốc thật lúc backend NHẬN trigger / resolve nằm trong timeline incident (alert_firing / alert_resolved).
    # Resolve của Alertmanager đến trễ hơn `ends_at` (group_interval); dùng `ends_at` sẽ đóng incident quá sớm.
    events, seen = [], set()
    for s in snaps:
        for inc in s["incidents"]:
            alerts = {a["id"]: a for a in inc.get("alerts", [])}
            for ev in inc.get("timeline", []):
                a = alerts.get(ev.get("alert_id"))
                if a is None or ev["kind"] not in ("alert_firing", "alert_resolved") or (ev["kind"], a["id"]) in seen:
                    continue
                seen.add((ev["kind"], a["id"]))
                firing = ev["kind"] == "alert_firing"
                alert = Alert.model_validate({**a, "incident_id": None, "status": "firing" if firing else "resolved",
                                              **({"ends_at": None} if firing else {})})
                at = _ts(ev["at"])
                events.append((at, 0 if firing else 1, "trigger" if firing else "resolve", alert))
            for ev in inc.get("timeline", []):
                # Khắc phục thành công → HITL đặt incident `resolved` (proposals.INCIDENT_STATUS_FOR["executed"]).
                if ev["kind"] == "execution_finished" and ": executed" in (ev.get("message") or "") and alerts:
                    events.append((_ts(ev["at"]), 2, "executed", set(alerts)))
    events.sort(key=lambda e: (e[0], e[1]))

    # Snapshot chụp lúc cửa sổ đóng: resolve đến sau đó không có. Runner chỉ tiêm khi mọi incident đã resolved,
    # nên trước lần tiêm kế tiếp, resolve mọi alert còn cháy (không thì alert cùng fingerprint dính incident cũ).
    starts = sorted(_ts(s["chaos"]["started_at"]) for s in snaps)
    # Mốc flush = start − SETTLE: runner chỉ tiêm sau ≥ 5 phút yên kể từ khi mọi incident resolved (run_bench.SETTLE),
    # nên incident của case trước đóng muộn nhất lúc đó (flush đúng lúc tiêm làm luật alert trễ gắn nhầm case sau).
    marks = [(t - SETTLE, -1, "flush", None) for t in starts[1:]]
    events = sorted(events + marks, key=lambda e: (e[0], e[1]))

    graph = load_topology(args.batch, args.raw_topology)
    late = None if args.late_minutes is None else timedelta(minutes=args.late_minutes)
    svc = IncidentService(topology_provider=lambda: graph, topology_cache_seconds=0, late_grace=late)
    for at, _, action, alert in events:
        if action == "executed":  # incident đang chứa alert của incident gốc
            for inc in svc.list_incidents():
                if inc.is_open and alert & set(inc.alert_ids):
                    svc.apply_proposal_event(inc.id, "resolved", "execution_finished", "phát lại: executed")
            continue
        if action == "flush":
            for a in svc.list_alerts(10_000):
                if a.status == "firing":
                    # ends_at = mốc flush (không để utcnow(): resolved_at nằm ở tương lai làm hỏng luật alert trễ)
                    svc.ingest(a.model_copy(update={"status": "resolved", "ends_at": at}), "resolve")
            continue
        svc.ingest(alert, action)
    incidents = svc.list_incidents()

    one = 0
    print(f"{'case':<5} {'kịch bản':<28} #inc  services")
    for s in snaps:
        start = _ts(s["chaos"]["started_at"])
        end = _ts(s["chaos"]["expires_at"]) + timedelta(minutes=5)
        mine = [i for i in incidents if start <= i.opened_at < end]
        one += len(mine) == 1
        print(f"{s['case']['id']:<5} {s['case']['scenario']:<28} {len(mine):<5} {[i.services for i in mine]}")
    print(f"detection.one_incident_rate = {one}/{len(snaps)} = {one / len(snaps):.3f}"
          f" (topology {'thô' if args.raw_topology else 'bù cạnh OB'}, {len(graph.edges) if graph else 0} cạnh, "
          f"gắn alert trễ {svc._late_grace.total_seconds() / 60:g} phút)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Dựng một case đề mù RCAEval TỔNG HỢP (G3-15) trong thư mục tạm — không dùng case thật (Train/Dev/Test).

Định dạng theo bản export thật (inspect trên k3s-docker, 20/11): `task.json` (đã blind, có `alert_time`),
`metrics.csv` cột `time` + `<service>_<indicator>`, `traces.csv` cột Jaeger, `logs.csv`.

Kịch bản: 3 service frontend → checkoutservice → cartservice, mỗi 15 s trong 20 phút; lỗi cpu ở cartservice
từ `alert_time` (phút 10): CPU cart tăng, latency cart + checkout tăng, span cart lỗi, log cart báo lỗi.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

T0 = 1_705_312_000  # unix giây
STEP = 15
N = 80  # 20 phút
ALERT = T0 + 40 * STEP  # phút 10
SERVICES = ("frontend", "checkoutservice", "cartservice")
ROOT = "cartservice"
CASE_ID = "re2-ob-9001"


def _write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def make_case(root: Path, *, traces: bool = True, n: int = N, blank_cells: bool = True,
              task_extra: dict | None = None, time_scale: int = 1, root_dies: bool = False,
              step: int = STEP, real_latency_cols: bool = False, dup_time_offset: int | None = None) -> Path:
    """Tạo `<root>/blind/re2-ob/cases/<CASE_ID>/` và trả đường dẫn thư mục case.

    `time_scale`: 1 = cột time là giây; 1000 = mili giây (kiểm đoán đơn vị).
    `root_dies`: sau alert cartservice không còn span nào (service chết hẳn).
    `step`: bước mẫu (giây) của metrics / trace / log; RCAEval thật là 1 s.
    `real_latency_cols`: cột latency như export thật (`_latency-50`, `_latency-90`) thay vì `_latency`.
    `dup_time_offset`: thêm cột `time` thứ hai ở cuối, lệch chừng này giây (một số case RE1-OB thật lặp tiêu đề)."""
    case = root / "blind" / "re2-ob" / "cases" / CASE_ID
    case.mkdir(parents=True)
    files = ["metrics.csv", "logs.csv"] + (["traces.csv"] if traces else [])
    task = {"case_id": CASE_ID, "dataset": "re2-ob", "system": "online-boutique", "files": files,
            "candidate_services": list(SERVICES), "candidate_indicators": [f"{s}_cpu" for s in SERVICES],
            "standard_window": {"before": 600, "after": 300}, "answer_format": {"ranks": "list"},
            "schema_version": 1, "alert_time": ALERT} | (task_extra or {})
    (case / "task.json").write_text(json.dumps(task), encoding="utf-8")

    lat_cols = ("latency-50", "latency-90") if real_latency_cols else ("latency",)
    header = ["time"] + [f"{s}_{ind}" for s in SERVICES for ind in ("cpu", "mem", *lat_cols, "diskio")]
    rows = []
    for i in range(n):
        t = T0 + i * step
        bad = t >= ALERT
        row: list = [t * time_scale]
        for s in SERVICES:
            cpu = 0.9 if (bad and s == ROOT) else 0.1 + 0.001 * (i % 3)
            lat = {"cartservice": 0.4, "checkoutservice": 0.02}.get(s, 0.006) if bad and s != "frontend" else 0.005
            lats = [lat / 2, lat + 0.0001 * (i % 2)] if real_latency_cols else [lat + 0.0001 * (i % 2)]
            row += [cpu, 100_000_000 + 1000 * (i % 5), *lats, 10.0]
        rows.append(row)
    if blank_cells and n > 5:
        rows[3][1] = ""  # ô trống
        rows[4][3] = "nan"
    if dup_time_offset is not None:
        header.append("time")
        rows = [[*row, row[0] + dup_time_offset * time_scale] for row in rows]
    _write_csv(case / "metrics.csv", header, rows)

    if traces:
        trows = []
        for i in range(n):
            t = T0 + i * step
            bad = t >= ALERT
            tid = f"tr{i:03d}"
            for span, svc, parent, op in (("a", "frontend", "", "GET /cart"),
                                          ("b", "checkoutservice", "a", "PlaceOrder"),
                                          ("c", "cartservice", "b", "GetCart")):
                if root_dies and bad and svc == ROOT:
                    continue
                err = bad and svc == ROOT
                dur_us = (400_000 if bad and svc != "frontend" else 5_000)
                trows.append([t, tid, f"{tid}{span}", svc, op, op, t * 1000, t * 1_000_000, dur_us,
                              2 if err else 0, f"{tid}{parent}" if parent else ""])
        _write_csv(case / "traces.csv", ["time", "traceID", "spanID", "serviceName", "methodName", "operationName",
                                         "startTimeMillis", "startTime", "duration", "statusCode", "parentSpanID"],
                   trows)

    lrows = []
    for i in range(n):
        t = T0 + i * step
        lrows.append([t, t * 1_000_000_000, "frontend", f"GET / {i}", "info", "/", ""])
        if t >= ALERT:
            lrows.append([t, t * 1_000_000_000, "cartservice-7d9f8c6b5-abcde", f"redis timeout {i}", "error", "", "1"])
    _write_csv(case / "logs.csv", ["time", "timestamp", "container_name", "message", "level", "req_path", "error"],
               lrows)
    return case

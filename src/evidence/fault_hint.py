"""Gợi ý loại lỗi thống kê cho một nghi phạm (G4-11) — xác định, không LLM, chỉ stdlib.

Đo cùng thước với thẻ sự cố Train (`src/evidence/deviation.py`): mỗi tín hiệu so trung bình sau mốc với nền trước
mốc, chỉ tính tín hiệu TĂNG đạt `raised()` (z và lệch tương đối, chặn nền ~0). Gom tín hiệu theo nhóm
(`SIGNAL_GROUP`); độ mạnh của nhóm = `log(tỉ lệ)` lớn nhất trong nhóm (z bị chặn ở `Z_CAP` nên bão hòa, không so
giữa nhóm được), tín hiệu nền ~0 đạt ngưỡng `ZERO_BASE_MIN` tính như ×3. Giảm không bao giờ tính.

Luật theo thứ tự (`mem_over_cpu` fit bằng `eval/bench/fit_fault_hint.py`; `disk_min`, `socket_min`, `net_over_res`
đặt sau debate G4-11 theo vùng phẳng khi quét trên Train — lưới của fitter (0.4 / 0.7 / 1.1) không có `disk_min` 1.0,
`socket_min` 0.8 và không đặt `net_over_res`, xem DEFAULT):
1. disk ≥ `disk_min` → disk; 2. socket ≥ `socket_min` → socket (không so với cpu: stress đĩa / socket tự kéo CPU lên
   rất mạnh; nhiễu nhỏ ở disk / socket bị chặn bởi ngưỡng, không bởi cpu);
3. net ≥ `NET_DOMINANCE_MIN` (×5) và net ≥ `net_over_res` × max(cpu, mem) → delay (latency trội hẳn mọi tài
   nguyên: lỗi mạng hoặc chờ I/O, không phải cạn CPU / RAM; chỉ replay, xem chú thích DEFAULT);
4. mem > 0 và mem ≥ `mem_over_cpu` × cpu → mem (memory leak kéo CPU lên: không để CPU lấn);
5. cpu > 0 → cpu; 6. net (latency / tỉ lệ lỗi) > 0 → delay (delay / loss cùng indicator latency); 7. không → None.
Bổ sung 06/12, chỉ trong `HINT_V2` (không bật; chỉ replay, đặc trưng chuỗi gốc `shape_features`, xem chú thích DEFAULT): mem rất mạnh trước luật 3;
latency vượt nền bền + CPU / RAM rất yếu → delay trước luật 4; socket tăng theo đợt → socket trước luật 5; latency vượt
nền bền → delay thay cho None ở luật 7.
`argmax=True`: nhóm mạnh nhất thắng, không luật (phương án dự phòng).

Chỉ là gợi ý cho LLM: dòng ledger ghi rõ "chỉ là gợi ý, kiểm với bằng chứng khác".
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import datetime
from statistics import fmean, median

from src.datasources.base import MetricSeries
from src.evidence.baro import MIN_NORMAL
from src.evidence.deviation import deviations, raised
from src.evidence.ledger import EvidenceLedger

# Tên tín hiệu live (`cpu_cores`, …) và replay (`cpu`, `diskio`, …) → nhóm. `workload`, `request_rate`, `restarts`
# không thuộc nhóm nào (lưu lượng là hệ quả, không phải loại lỗi).
SIGNAL_GROUP = {
    "cpu": "cpu",
    "cpu_cores": "cpu",
    "cpu_throttle_ratio": "cpu",
    "memory_bytes": "mem",
    "memory_limit_ratio": "mem",
    "diskio": "disk",
    "socket": "socket",
    "latency_p99_seconds": "net",
    "error_ratio": "net",
}
# Luật `net_over_res` chỉ kiểm được trên replay Train nên chỉ bật khi service CHẮC là replay: có ít nhất một tín hiệu
# chỉ replay mới phát (`REPLAY_SIGNALS`; live phát `cpu_cores`, `memory_bytes`, golden signals — `src/datasources/live.py`
# GOLDEN_SIGNAL_QUERIES / RESOURCE_QUERIES — không bao giờ `cpu` / `diskio` / `socket`) và không có tín hiệu live nào.
# Live thiếu chuỗi (vd. chỉ còn `memory_bytes` + latency) vì thế vẫn giữ hành vi cũ.
REPLAY_SIGNALS = frozenset({"cpu", "diskio", "socket"})
LIVE_SIGNALS = frozenset({"cpu_cores", "cpu_throttle_ratio", "memory_limit_ratio"})
# Sàn của luật latency trội: latency phải ≥ ×5 so với nền. Theo hàng đợi M/M/1 (thời gian đáp ứng ∝ 1/(1−ρ)), CPU tăng
# vừa (ρ 0.6 → 0.9, CPU ×1.5) đã làm latency ×4 — sàn chặn vùng này; tc netem cộng thẳng hàng trăm ms vào p99 cỡ chục
# ms nên latency nhảy cả bậc (Train: delay / loss ×30–×350, disk RE1 chờ I/O ×6.7–×13.6).
# GIỚI HẠN ĐÃ BIẾT: service có nền CPU đã cao (ρ₀ ≥ 0.7) thì lỗi cpu chỉ đẩy CPU tới ≤ 1/ρ₀ ≈ ×1.4 nhưng latency có thể
# ×15 (ρ → 0.98) → luật trả nhầm `delay`. Train không có lỗi cpu nào như vậy (33 case lỗi cpu ở service gốc: CPU
# ×8.15 trở lên, tức nền ρ₀ ≲ 0.12); thêm trần CPU để chặn (×1.3 / ×1.5 / ×2 / ×3) làm mất 8 / 8 / 4 / 3 case disk RE1
# và delay / loss thật (disk RE1 kéo CPU ×1.6–×3.7 vì vòng ghi đĩa). Gợi ý `delay` vì thế vẫn phải kiểm với bằng chứng khác.
NET_DOMINANCE_MIN = math.log(5.0)
ZERO_BASE_STRENGTH = math.log(3.0)  # tín hiệu nền ~0 (không có tỉ lệ) đạt ngưỡng tuyệt đối: coi như ×3
_GROUP_FAULT = {"net": "delay"}


@dataclass(frozen=True)
class HintParams:
    mem_over_cpu: float
    disk_min: float  # theo thang log(tỉ lệ): 0.4 ≈ ×1.5, 0.7 ≈ ×2, log 3 ≈ 1.0986 = ×3 (`ZERO_BASE_STRENGTH`)
    socket_min: float
    argmax: bool = False
    net_over_res: float | None = None  # None = tắt luật latency trội (mặc định cho HintParams tự dựng / live)
    # Luật sau G5 (06/12, fit chỉ trên Train, xem chú thích DEFAULT). None = tắt; chỉ bật ở replay như `net_over_res`.
    mem_strong_min: float | None = None  # mem ≥ ngưỡng (thang log) và ≥ `mem_strong_over_cpu` × cpu → mem, trước luật latency trội
    mem_strong_over_cpu: float = 0.9
    lat_frac_min: float | None = None  # tỉ lệ mẫu latency sau mốc > p95 nền, đủ → delay khi tài nguyên không tăng / tăng rất yếu
    weak_res_max: float = 0.4  # "rất yếu": max(cpu, mem) < ngưỡng (log, ≈ ×1.5)
    socket_weak_ratio: float | None = None  # socket tăng theo đợt (chưa qua `raised()`): tỉ lệ TB sau / median nền …
    socket_weak_delta: float = 4.0  # … và thêm ít nhất chừng này socket → socket (thay vì cpu)


# Fit trên đề mù Train (eval/bench/fit_fault_hint.py, chạy trên server ở 65ba953; chọn theo re2-ss, mức indicator):
# tốt nhất re1-ob 86/125 (0.688), re2-ss 52/90 (0.578); argmax re1-ob 78/125 (0.624), re2-ss 46/90 (0.511).
# re2-ss theo loại lỗi (tốt nhất / argmax, mỗi loại 15 case): cpu 15/14, delay 13/14, disk 3/3, loss 12/15,
# mem 9/0, socket 0/0. Mốc dừng không bắn (hơn argmax 6 case ≥ 5) → dùng luật. disk / socket vẫn yếu: gợi ý
# disk / socket hiếm khi đúng, LLM phải kiểm với bằng chứng khác.
#
# Sửa sau debate G4-11 (phân tích lỗi theo loại trên Train, chỉ nhóm disk / socket — nhóm không có tín hiệu live):
# - disk_min = 1.0 (×2.7) < `ZERO_BASE_STRENGTH`: diskio nền 0 vượt `ZERO_BASE_MIN` (ghi đĩa từ không thành ≥ 1e5) được
#   tính ×3 nên phải qua được ngưỡng disk; trước đây 1.1 > log 3 ≈ 1.0986 làm mọi lỗi disk nền 0 bị loại. Đặt dưới log 3
#   (không bằng đúng) để không phụ thuộc phép so `>=` giữa hai float. Quét Train: 0.5 … 1.0986 cùng kết quả, 1.1 mất 6;
#   hòa → chọn phía chặt (quy tắc của fitter: ngưỡng lớn hơn, luật ít bắn hơn) mà vẫn cách log 3 một lề ≈ 0.1.
#   Không so với cpu: trên Train, diskio của service gốc chỉ tăng đạt `raised()` ở lỗi disk (9 / 9 case có disk > 0 là
#   lỗi disk; 0 case cpu / mem / socket / delay / loss); thêm lại `disk ≥ cpu` mất 6 case lỗi disk thật.
# - socket_min = 0.8 (≈ ×2.2): stress socket mở thêm kết nối, số socket tăng gấp đôi trở lên; lỗi khác chỉ kéo socket
#   theo tới ≈ ×2 (kết nối dồn khi chậm), nên ngưỡng đặt trên ×2. Vẫn cần z ≥ 3 của `raised()`. Vùng phẳng hẹp: quét
#   0.75 / 0.8 / 0.85 cùng kết quả, 0.7 và 0.9 mỗi bên mất 1 case — 0.8 là giữa khe, gợi ý socket vẫn phải kiểm.
# - net_over_res = 1.5 (latency ≥ (tỉ lệ tài nguyên)^1.5): delay / loss (tc netem) đẩy latency ×30–×350 mà CPU / RAM của
#   container gần như không đổi; stress đĩa làm request chờ I/O (iowait không tính vào CPU của container) nên latency
#   tăng nhiều hơn CPU — RE1 không có diskio nên đây là dấu vết duy nhất, và indicator của disk ở RE1 chính là latency.
#   Ngược lại lỗi cpu / mem làm chậm request QUA tài nguyên bị cạn, latency tăng cùng cỡ hoặc kém tài nguyên đó (Train
#   re2-ss: cpu ×8.7 kèm latency ×9.2 là trường hợp sát nhất, tỉ lệ log 1.03; mem ×9.5 kèm latency ×12.6, 1.12).
#   Biên 1.5 đặt giữa vùng phẳng 1.2–1.6 (cùng kết quả Train) để không bám mép một case. Kèm sàn `NET_DOMINANCE_MIN`.
# KHÔNG chép đè DEFAULT bằng "cấu hình tốt nhất" của fit_fault_hint.py: lưới của nó (0.4 / 0.7 / 1.1) không có disk_min 1.0,
# socket_min 0.8 và không đặt net_over_res (luật tắt), nên chép đè sẽ âm thầm bỏ các luật trên.
#
# Bộ luật bổ sung 06/12 `HINT_V2` (sau G5-46; tìm đặc trưng và quét ngưỡng CHỈ trên Train, tiêu chí ghi trước trong JOURNAL). Ở các case
# Train trượt, chỉ CPU (+ latency) đạt `raised()` nên vector độ mạnh giống hệt lỗi cpu thật: cần đặc trưng từ chuỗi gốc
# (`shape_features`), không chỉnh được bằng ngưỡng cũ. Mỗi giá trị đặt giữa vùng phẳng khi quét trên Train:
# - socket_weak_ratio = 1.4, socket_weak_delta = 4: stress socket làm số socket tăng theo đợt (TB sau mốc ×1.57–×2.25,
#   +7–+12) nhưng nền dao động mạnh nên z < 3. Cần cả hai điều kiện: lỗi cpu thật có tỉ lệ tới ×1.47 nhưng chỉ +1.9.
#   Phẳng: tỉ lệ 1.3–1.57 (với +4), độ tăng 2–6.5 (với ×1.4). Đặt sau luật mem: chỉ đổi case vốn ra cpu.
# - lat_frac_min = 0.7: loss (tc netem) làm latency tăng nhẹ (×1.05–×1.6) nhưng BỀN suốt cửa sổ (0.85–1.00 số mẫu sau
#   mốc vượt p95 nền), trong khi z < 3 vì nền nhiễu → gợi ý cũ trả "không rõ" hoặc cpu / mem rất yếu. Phẳng 0.5–0.85.
#   Không đặc hiệu cho service gốc (latency lan theo chuỗi gọi): chỉ dùng để đoán loại lỗi của nghi phạm, không xếp hạng.
# - weak_res_max = 0.4 (×1.5): lỗi cpu / mem thật trên Train có độ mạnh ≥ 1.9 (×7); phẳng 0.3–1.0.
# - mem_strong_min = log 7, mem_strong_over_cpu = 0.9: memory leak ×11 kéo CPU ×9 và latency ×90, luật latency trội bắn
#   trước → delay sai. Phẳng ×5–×9 và 0.8–1.0. Ở live luật latency trội đã tắt nên luật này không đổi gì.
# KẾT QUẢ (JOURNAL 06/12): Train RE1-OB 98 → 115/125, RE2-SS 67 → 77/90, không loại lỗi nào tụt; Dev offline 22 → 23/30
# nhưng `single + RAG` ×2 trên Dev vẫn 0.733 (dưới mốc 0.767 ghi trước): luật latency bền không đặc hiệu cho service gốc
# (Train: 26–31 % service không phải gốc cũng đạt), thêm gợi ý `delay` cho nghi phạm khác → một case thành Uncertain.
# Theo tiêu chí, DEFAULT giữ nguyên; bộ luật này để tùy chọn (`HINT_V2`), không bật.
DEFAULT = HintParams(mem_over_cpu=0.3, disk_min=1.0, socket_min=0.8, net_over_res=1.5)
HINT_V2 = HintParams(mem_over_cpu=0.3, disk_min=1.0, socket_min=0.8, net_over_res=1.5,
                     mem_strong_min=math.log(7.0), mem_strong_over_cpu=0.9, lat_frac_min=0.7, weak_res_max=0.4,
                     socket_weak_ratio=1.4, socket_weak_delta=4.0)
# Live: tắt mọi luật chỉ kiểm được trên replay Train.
LIVE_OFF = {"net_over_res": None, "mem_strong_min": None, "lat_frac_min": None, "socket_weak_ratio": None}
LAT_FRAC_Q = 0.95


def group_strengths(series: list[MetricSeries], cut: datetime) -> dict[str, dict[str, float]]:
    """{service: {nhóm: độ mạnh}} — chỉ nhóm có ít nhất một tín hiệu tăng đạt `raised()`. Dùng chung agent và fit."""
    out: dict[str, dict[str, float]] = {}
    for ms in series:
        group = SIGNAL_GROUP.get(ms.signal)
        if group is None:
            continue
        devs = deviations([ms], cut)
        if not devs or devs[0].z <= 0:
            continue
        d = devs[0]
        if not raised(d, fmean(s.value for s in ms.samples if s.ts >= cut)):
            continue
        if d.ratio is None:
            strength = ZERO_BASE_STRENGTH
        elif d.ratio > 0:
            strength = math.log(d.ratio)
        else:
            continue
        if strength <= 0:
            continue
        groups = out.setdefault(ms.service, {})
        groups[group] = max(groups.get(group, 0.0), strength)
    return out


def shape_features(series: list[MetricSeries], cut: datetime) -> dict[str, dict[str, float]]:
    """{service: đặc trưng chuỗi gốc} cho các luật bổ sung 06/12 — không qua `raised()`:

    - `socket_ratio`, `socket_delta`: TB sau mốc / median nền và TB sau mốc − median nền của chuỗi `socket` (nhiều
      chuỗi cùng service: lấy chuỗi có TB sau mốc lớn nhất);
    - `lat_frac`: tỉ lệ mẫu `latency_p99_seconds` sau mốc vượt phân vị `LAT_FRAC_Q` của nền (lớn nhất nếu nhiều chuỗi).
    """
    out: dict[str, dict[str, float]] = {}
    best_sock: dict[str, float] = {}
    for ms in series:
        if ms.signal not in ("socket", "latency_p99_seconds"):
            continue
        samples = sorted(ms.samples, key=lambda s: s.ts)
        before = [s.value for s in samples if s.ts < cut]
        after = [s.value for s in samples if s.ts >= cut]
        if len(before) < MIN_NORMAL or not after:
            continue
        feats = out.setdefault(ms.service, {})
        if ms.signal == "socket":
            after_mean, base = fmean(after), median(before)
            if base <= 1e-9 or after_mean <= best_sock.get(ms.service, -math.inf):
                continue
            best_sock[ms.service] = after_mean
            feats["socket_ratio"], feats["socket_delta"] = after_mean / base, after_mean - base
        else:
            ordered = sorted(before)
            thr = ordered[int(LAT_FRAC_Q * (len(ordered) - 1))]
            frac = sum(v > thr for v in after) / len(after)
            feats["lat_frac"] = max(feats.get("lat_frac", 0.0), frac)
    return {svc: f for svc, f in out.items() if f}


def _reason(strengths: dict[str, float]) -> str:
    if not strengths:
        return "không nhóm tín hiệu nào tăng rõ"
    ordered = sorted(strengths.items(), key=lambda kv: (-kv[1], kv[0]))
    return ", ".join(f"{g} ×{math.exp(v):.3g}" for g, v in ordered)


def fault_hint(strengths: dict[str, float], params: HintParams = DEFAULT,
               shape: dict[str, float] | None = None) -> tuple[str | None, str]:
    """(`cpu` | `mem` | `disk` | `socket` | `delay` | None, lý do liệt kê độ mạnh các nhóm dạng ×hệ số).

    `shape` = `shape_features` của service (None / thiếu khóa → các luật bổ sung 06/12 không bắn).
    """
    shape = shape or {}
    reason = _reason(strengths)
    if params.argmax:
        if not strengths:
            return None, reason
        best = min(strengths, key=lambda g: (-strengths[g], g))
        return _GROUP_FAULT.get(best, best), reason
    cpu, mem = strengths.get("cpu", 0.0), strengths.get("mem", 0.0)
    disk, socket, net = strengths.get("disk", 0.0), strengths.get("socket", 0.0), strengths.get("net", 0.0)
    # disk / socket KHÔNG so với cpu: stress-ng hdd / sock tự đốt CPU (vòng ghi đĩa, vòng mở socket), mà nền CPU
    # của service gần như rảnh nên CPU tăng ×10–×300 ở MỌI lỗi stress — "disk ≥ cpu" vì thế loại gần hết lỗi disk /
    # socket thật. Ngược lại diskio / socket là tín hiệu trực tiếp: lỗi khác không làm chúng tăng đạt `raised()` tới
    # ngưỡng (xem chú thích DEFAULT).
    if disk >= params.disk_min:
        return "disk", reason
    if socket >= params.socket_min:
        return "socket", reason
    if params.mem_strong_min is not None and mem >= params.mem_strong_min and mem >= params.mem_strong_over_cpu * cpu:
        return "mem", f"{reason}; memory tăng rất mạnh, ngang CPU: memory leak kéo CPU / latency theo"
    if params.net_over_res is not None and net >= NET_DOMINANCE_MIN and net >= params.net_over_res * max(cpu, mem):
        return "delay", f"{reason}; latency trội hẳn CPU / RAM: lỗi mạng hoặc chờ I/O, không phải cạn tài nguyên"
    lat_frac = shape.get("lat_frac", 0.0)
    lat_steady = params.lat_frac_min is not None and lat_frac >= params.lat_frac_min
    persist = f"latency vượt nền {lat_frac:.0%} thời gian sau mốc"
    if lat_steady and (cpu > 0 or mem > 0) and max(cpu, mem) < params.weak_res_max and disk == 0 and socket == 0:
        return "delay", f"{reason}; CPU / RAM tăng rất yếu, {persist}: lỗi mạng (delay / loss)"
    if mem > 0 and mem >= params.mem_over_cpu * cpu:
        return "mem", reason
    s_ratio, s_delta = shape.get("socket_ratio"), shape.get("socket_delta", 0.0)
    if (params.socket_weak_ratio is not None and s_ratio is not None and s_ratio >= params.socket_weak_ratio
            and s_delta >= params.socket_weak_delta):
        return "socket", f"{reason}; socket TB sau mốc ×{s_ratio:.3g} (+{s_delta:.3g}) so với nền, tăng theo đợt"
    if cpu > 0:
        return "cpu", reason
    if net > 0:
        return "delay", reason
    if lat_steady:
        return "delay", f"{reason}; {persist}: lỗi mạng (delay / loss)"
    return None, reason


def hint_evidence(series: list[MetricSeries], cuts: dict[str, datetime], ledger: EvidenceLedger,
                  params: HintParams = DEFAULT) -> None:
    """Một dòng ledger (nguồn `metrics`, `ref.tool = "fault_hint"`) mỗi service trong `cuts` có chuỗi.

    Mốc của service = `cuts[svc]` (replay: alert_time như thẻ Train; live: mốc chia của nghi phạm). Service không có
    chuỗi nào → không dòng; có chuỗi mà không nhóm nào tăng → "không rõ".
    """
    for svc in sorted(cuts):
        own = [ms for ms in series if ms.service == svc]
        if not own:
            continue
        strengths = group_strengths(own, cuts[svc]).get(svc, {})
        shape = shape_features(own, cuts[svc]).get(svc, {})
        signals = {ms.signal for ms in own}
        replay = bool(signals & REPLAY_SIGNALS) and not signals & LIVE_SIGNALS
        fault, reason = fault_hint(strengths, params if replay else replace(params, **LIVE_OFF), shape)
        ledger.add(
            "metrics",
            f"Gợi ý thống kê loại lỗi cho {svc}: {fault or 'không rõ'} ({reason}) — chỉ là gợi ý, kiểm với bằng chứng khác",
            service=svc,
            ref={"tool": "fault_hint", "fault": fault,
                 "strengths": {g: round(v, 3) for g, v in sorted(strengths.items())}},
        )

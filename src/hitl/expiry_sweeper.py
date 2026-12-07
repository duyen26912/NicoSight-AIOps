"""Quét đề xuất quá hạn duyệt định kỳ (trang Phê duyệt realtime).

`ProposalService.expire_due` vốn chỉ chạy lười khi có người đọc / thao tác đề xuất. Không ai mở đúng incident thì đề
xuất `pending` quá 15 phút vẫn nằm `pending`, incident vẫn `awaiting_approval`, nên badge "Phê duyệt" ở sidebar và tab
"Chờ phê duyệt" lệch với thực tế. Luồng nền này gọi `expire_due` mỗi `interval` giây: đề xuất hết hạn được lưu
`expired`, ghi audit `proposal.expire` (actor `system`) và phát `proposal.updated` / `incident.updated` qua WebSocket
như mọi lần đổi trạng thái khác. Không quyết định gì mới: luật hết hạn vẫn ở `hitl/policy.py::is_expired`.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

logger = logging.getLogger(__name__)


class ExpirySweeper:
    def __init__(self, expire_due: Callable[[], list], interval: float):
        self._expire_due = expire_due
        self.interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def tick(self) -> int:
        """Một lượt quét; số đề xuất vừa chuyển sang expired. Lỗi (vd. DB tạm mất) chỉ ghi log, lượt sau thử lại."""
        try:
            return len(self._expire_due())
        except Exception:
            logger.exception("Quét đề xuất quá hạn lỗi, thử lại sau %.0fs", self.interval)
            return 0

    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            self.tick()

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="proposal-expiry", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.interval + 1)


def maybe_start_sweeper(interval: float) -> ExpirySweeper | None:
    """`PROPOSAL_EXPIRY_SWEEP_SECONDS` (mặc định 5); 0 = tắt."""
    if interval <= 0:
        print("Proposal expiry sweeper: off (PROPOSAL_EXPIRY_SWEEP_SECONDS=0)")
        return None
    from src.hitl.proposals import get_proposal_service

    sweeper = ExpirySweeper(lambda: get_proposal_service().expire_due(), interval)
    sweeper.start()
    print(f"Proposal expiry sweeper: on (mỗi {interval:g}s)")
    return sweeper

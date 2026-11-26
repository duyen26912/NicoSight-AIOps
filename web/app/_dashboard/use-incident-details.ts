"use client";

// Lấy GET /incidents/{id} cho MỘT nhóm nhỏ incident của Tổng quan (đang chờ duyệt → hạn duyệt; ứng viên bản nháp
// cho SRE). Chỉ gọi lại khi tập incident hoặc timeline của chúng đổi (khoá `key`), không theo mỗi lượt poll danh sách.
// Tối đa MAX_DETAILS incident. Lỗi một incident không làm hỏng các incident khác (giữ bản cũ nếu có).
import { useEffect, useMemo, useState } from "react";

import { getIncident } from "@/app/incidents/[id]/detail-api";
import type { Incident, IncidentDetail } from "@/lib/types";

const MAX_DETAILS = 10;

export interface IncidentDetailsState {
  details: Record<string, IncidentDetail>;
  /** Đã có kết quả (thành công hoặc lỗi) cho lần tải hiện tại. */
  ready: boolean;
  /** Số incident không tải được ở lần gần nhất. */
  failed: number;
}

export function useIncidentDetails(incidents: Incident[]): IncidentDetailsState {
  const list = useMemo(() => incidents.slice(0, MAX_DETAILS), [incidents]);
  // Đổi khi thêm / bớt incident hoặc khi timeline của chúng có sự kiện mới (gửi duyệt, duyệt, hết hạn…).
  const key = list.map((i) => `${i.id}:${i.timeline.length}:${i.status}`).join("|");
  const [state, setState] = useState<IncidentDetailsState>({ details: {}, ready: false, failed: 0 });

  useEffect(() => {
    if (!list.length) {
      const t = setTimeout(() => setState({ details: {}, ready: true, failed: 0 }), 0);
      return () => clearTimeout(t);
    }
    let cancelled = false;
    void Promise.allSettled(list.map((i) => getIncident(i.id))).then((results) => {
      if (cancelled) return;
      setState((prev) => {
        const details: Record<string, IncidentDetail> = {};
        let failed = 0;
        results.forEach((r, n) => {
          const id = list[n].id;
          if (r.status === "fulfilled") details[id] = r.value;
          else {
            failed += 1;
            if (prev.details[id]) details[id] = prev.details[id];
          }
        });
        return { details, ready: true, failed };
      });
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` tóm tắt đủ những gì `list` thay đổi có ý nghĩa
  }, [key]);

  return state;
}

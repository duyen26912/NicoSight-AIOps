// Smoke test cho runner (PR0): chỉ kiểm hàm thuần sẵn có, không đổi hành vi.
import { describe, expect, it } from "vitest";

import {
  alertCountLabel,
  countdown,
  dateTimeTitle,
  describeAction,
  formatShortDateTime,
  isActiveProposal,
} from "@/components/incident-display";
import type { Proposal } from "@/lib/types";

describe("countdown", () => {
  const now = Date.parse("2026-11-23T06:00:00Z");

  it("trả mm:ss khi còn hạn", () => {
    expect(countdown("2026-11-23T06:11:42Z", now)).toBe("11:42");
  });

  it("thêm giờ khi còn trên 1 giờ", () => {
    expect(countdown("2026-11-23T07:05:09Z", now)).toBe("1:05:09");
  });

  it("trả null khi hết hạn, thiếu hoặc sai định dạng", () => {
    expect(countdown("2026-11-23T06:00:00Z", now)).toBeNull();
    expect(countdown(null, now)).toBeNull();
    expect(countdown("không-phải-ngày", now)).toBeNull();
  });
});

describe("formatShortDateTime (incident header)", () => {
  it('formats local time as "20 Th11, 09:30" without seconds', () => {
    // Dựng từ giờ địa phương để test không phụ thuộc múi giờ máy chạy.
    const local = new Date(2026, 10, 20, 9, 30, 45).toISOString();
    expect(formatShortDateTime(local)).toBe("20 Th11, 09:30");
  });

  it("handles missing / invalid input", () => {
    expect(formatShortDateTime(null)).toBe("—");
    expect(formatShortDateTime("không-phải-ngày")).toBe("không-phải-ngày");
  });
});

describe("alertCountLabel", () => {
  it("singular and plural", () => {
    expect(alertCountLabel(1)).toBe("1 alert");
    expect(alertCountLabel(3)).toBe("3 alert");
    expect(alertCountLabel(0)).toBe("0 alert");
  });
});

describe("describeAction", () => {
  it("rollout_restart không có replicas", () => {
    expect(describeAction({ action: "rollout_restart", target: "paymentservice", replicas: null })).toBe(
      "rollout restart deployment/paymentservice",
    );
  });

  it("scale kèm --replicas", () => {
    expect(describeAction({ action: "scale", target: "productcatalogservice", replicas: 2 })).toBe(
      "scale deployment/productcatalogservice --replicas=2",
    );
  });

  it("delete_pod nêu đúng pod và Deployment sở hữu", () => {
    expect(
      describeAction({ action: "delete_pod", target: "paymentservice", replicas: null, pod: "paymentservice-7d4f9c-aaaaa" }),
    ).toBe("delete pod/paymentservice-7d4f9c-aaaaa (deployment/paymentservice)");
  });

  it("rollout_undo nêu revision đích do backend chốt", () => {
    expect(describeAction({ action: "rollout_undo", target: "productcatalogservice", replicas: null, revision: 6 })).toBe(
      "rollout undo deployment/productcatalogservice --to-revision=6",
    );
  });
});

describe("isActiveProposal", () => {
  const p = (status: Proposal["status"]) => ({ status }) as Proposal;

  it("draft / pending / executing là đang hoạt động", () => {
    expect(["draft", "pending", "executing"].map((s) => isActiveProposal(p(s as Proposal["status"])))).toEqual([
      true,
      true,
      true,
    ]);
  });

  it("trạng thái kết thúc không còn hoạt động", () => {
    for (const s of ["executed", "rejected", "expired", "rolled_back", "escalated"] as const) {
      expect(isActiveProposal(p(s))).toBe(false);
    }
  });
});

describe("dateTimeTitle (G6-17)", () => {
  it("ghi rõ giờ UTC kèm năm và múi giờ trình duyệt", () => {
    const t = dateTimeTitle("2026-12-06T15:18:10.039Z")!;
    expect(t).toContain("2026-12-06 15:18:10 UTC");
    expect(t).toMatch(/giờ trình duyệt \(UTC[+-]\d{2}:\d{2}\)/);
  });
  it("thiếu / sai giờ → không có tooltip", () => {
    expect(dateTimeTitle(null)).toBeUndefined();
    expect(dateTimeTitle("x")).toBeUndefined();
  });
});

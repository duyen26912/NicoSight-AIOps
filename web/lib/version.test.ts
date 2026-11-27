import { describe, expect, it } from "vitest";

import { commitMismatch, commitUrl, displayTag, formatDateTime, formatUptime, shortSha, type VersionInfo } from "./version";

const SHA = "52b987a1c0ffee00000000000000000000000000";

const v = (over: Partial<VersionInfo>): VersionInfo => ({
  version: "dev",
  git_sha: SHA,
  commit_date: null,
  env: "testing",
  started_at: "2026-11-27T09:00:00Z",
  ...over,
});

describe("shortSha / commitUrl", () => {
  it("cắt 7 ký tự như git log --oneline", () => {
    expect(shortSha(SHA)).toBe("52b987a");
    expect(commitUrl(SHA)).toBe(`https://github.com/AI20K-Build-Phase-Cohort-5/P-060/commit/${SHA}`);
  });

  it("không phải commit (build tay, mock) thì không có link", () => {
    expect(shortSha("unknown")).toBeNull();
    expect(shortSha("—")).toBeNull();
    expect(commitUrl("unknown")).toBeNull();
  });
});

describe("displayTag", () => {
  it("bỏ sha-<commit> vì trùng commit, giữ tag release và tag áp tay", () => {
    expect(displayTag(`sha-${SHA}`)).toBeNull();
    expect(displayTag("v1.0.0")).toBe("v1.0.0");
    expect(displayTag("main")).toBe("main");
  });
});

describe("formatDateTime", () => {
  it("ngày/tháng giờ:phút", () => {
    expect(formatDateTime("2026-11-27T16:05:00+07:00", "Asia/Bangkok")).toBe("27/11 16:05");
  });

  it("thiếu hoặc sai định dạng → null", () => {
    expect(formatDateTime(null)).toBeNull();
    expect(formatDateTime("không phải ngày")).toBeNull();
  });
});

describe("formatUptime", () => {
  const start = "2026-11-27T09:00:00Z";
  const at = (min: number) => Date.parse(start) + min * 60_000;

  it("theo phút, giờ, ngày", () => {
    expect(formatUptime(start, at(0.5))).toBe("vừa xong");
    expect(formatUptime(start, at(12))).toBe("12 phút");
    expect(formatUptime(start, at(60))).toBe("1 giờ");
    expect(formatUptime(start, at(185))).toBe("3 giờ 5 phút");
    expect(formatUptime(start, at(52 * 60))).toBe("2 ngày 4 giờ");
    expect(formatUptime(start, at(48 * 60))).toBe("2 ngày");
  });

  it("đồng hồ lệch (start ở tương lai) không ra số âm", () => {
    expect(formatUptime(start, at(-5))).toBe("vừa xong");
  });
});

describe("commitMismatch", () => {
  it("backend và web khác commit → cảnh báo", () => {
    expect(commitMismatch(v({}), v({ git_sha: "a".repeat(40) }))).toBe(true);
    expect(commitMismatch(v({}), v({}))).toBe(false);
  });

  it("một bên không có commit (build tay) → không cảnh báo", () => {
    expect(commitMismatch(v({}), v({ git_sha: "unknown" }))).toBe(false);
  });
});

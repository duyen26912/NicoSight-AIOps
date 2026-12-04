import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { safeNext } from "@/lib/auth";

import { proxy } from "./proxy";

const visit = (path: string, cookie?: string) =>
  proxy(new NextRequest(`http://localhost:3000${path}`, cookie ? { headers: { cookie } } : undefined));

describe("chặn route khi chưa đăng nhập (G5-32)", () => {
  afterEach(() => vi.unstubAllEnvs());

  it("trang chào mừng công khai", () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCKS", "0");
    expect(visit("/").headers.get("location")).toBeNull();
  });

  it("Dashboard cần đăng nhập và nhớ trang đang mở", () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCKS", "0");
    expect(visit("/dashboard").headers.get("location")).toBe("http://localhost:3000/login?next=%2Fdashboard");
    expect(visit("/dashboard", "itops_session=x").headers.get("location")).toBeNull();
  });

  it("đăng nhập xong mặc định vào Dashboard", () => {
    expect(safeNext(undefined)).toBe("/dashboard");
    expect(safeNext("/")).toBe("/dashboard");
    expect(safeNext("https://evil.example")).toBe("/dashboard");
    expect(safeNext("/incidents?status=open")).toBe("/incidents?status=open");
  });
});

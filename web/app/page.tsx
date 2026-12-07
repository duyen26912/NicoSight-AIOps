import type { Metadata } from "next";

import { Landing } from "./_landing/landing";

export const metadata: Metadata = {
  title: "NicoSight: giám sát hạ tầng và chẩn đoán sự cố bằng AI",
  description: "Chào mừng và hướng dẫn sử dụng nền tảng ITOPS-03 của nhóm NicoSight",
};

export default function WelcomePage() {
  return <Landing />;
}

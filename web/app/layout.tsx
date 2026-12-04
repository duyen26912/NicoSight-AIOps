import type { Metadata } from "next";
import { Geist, Geist_Mono, Inter, JetBrains_Mono } from "next/font/google";
import Script from "next/script";
import "./globals.css";
import { AppShell } from "@/components/app-shell";
import { AuthProvider } from "@/lib/auth";
import { cn } from "@/lib/utils";

const inter = Inter({ subsets: ["latin", "vietnamese"], variable: "--font-sans" });

// Chữ logo "NicoSight" ở sidebar dùng Geist (class `font-brand`, khai báo ở globals.css).
const geist = Geist({ subsets: ["latin"], variable: "--font-geist" });

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

// Khung lệnh (components/command-box.tsx, class `font-code`): font quen thuộc với dev.
const jetbrainsMono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-jetbrains-mono" });

export const metadata: Metadata = {
  title: "ITOPS-03 AIOps",
  description: "Bảng điều khiển xử lý sự cố cho SRE và Team Lead",
  icons: { icon: "/brand/nicosight-mark.png", apple: "/brand/nicosight-mark.png" },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="vi" suppressHydrationWarning className={cn("h-full", "antialiased", geist.variable, geistMono.variable, jetbrainsMono.variable, "font-sans", inter.variable)}>
      <head>
        {/* Áp chế độ sáng / tối và màu chủ đạo đã lưu trước khi vẽ (khoá ở lib/theme.ts). */}
        <Script id="theme-init" strategy="beforeInteractive">{`try{var d=document.documentElement,t=localStorage.getItem("theme"),a=localStorage.getItem("accent");if(t==="dark"||(t==="system"&&matchMedia("(prefers-color-scheme: dark)").matches))d.classList.add("dark");if(a==="black"||a==="orange")d.dataset.accent=a}catch(e){}`}</Script>
      </head>
      <body className="flex min-h-full flex-col">
        <AuthProvider>
          <AppShell>{children}</AppShell>
        </AuthProvider>
      </body>
    </html>
  );
}

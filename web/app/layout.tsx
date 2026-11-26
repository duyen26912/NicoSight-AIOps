import type { Metadata } from "next";
import { Geist_Mono, Inter } from "next/font/google";
import Script from "next/script";
import "./globals.css";
import { AppShell } from "@/components/app-shell";
import { AuthProvider } from "@/lib/auth";
import { cn } from "@/lib/utils";

const inter = Inter({ subsets: ["latin", "vietnamese"], variable: "--font-sans" });

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "ITOPS-03 AIOps",
  description: "Dashboard xử lý sự cố cho SRE và Team Lead",
  icons: { icon: "/brand/nicosight-mark.png", apple: "/brand/nicosight-mark.png" },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="vi" suppressHydrationWarning className={cn("h-full", "antialiased", geistMono.variable, "font-sans", inter.variable)}>
      <head>
        {/* Áp giao diện sáng/tối đã lưu trước khi vẽ (ThemeToggle). */}
        <Script id="theme-init" strategy="beforeInteractive">{`try{if(localStorage.getItem("theme")==="dark")document.documentElement.classList.add("dark")}catch(e){}`}</Script>
      </head>
      <body className="flex min-h-full flex-col">
        <AuthProvider>
          <AppShell>{children}</AppShell>
        </AuthProvider>
      </body>
    </html>
  );
}

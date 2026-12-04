"use client";

// Trang chào mừng và hướng dẫn (G5-32): công khai, không có khung dashboard. Khối có data-reveal hiện dần khi cuộn
// tới (GSAP ScrollTrigger, tải riêng); prefers-reduced-motion thì hiện sẵn.
import { useEffect, useRef } from "react";

import { HowItWorks } from "./how-it-works";
import { IncidentSim } from "./incident-sim";
import { LandingNav } from "./landing-nav";
import { Architecture, Features, GettingStarted, Hero, LandingFooter, Overview, StartHere, Trust } from "./sections";
import { WatchDemo } from "./watch-demo";

export function Landing() {
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let disposed = false;
    let revert = () => {};
    void Promise.all([import("gsap"), import("gsap/ScrollTrigger")]).then(([{ gsap }, { ScrollTrigger }]) => {
      if (disposed || !root.current) return;
      gsap.registerPlugin(ScrollTrigger);
      const media = gsap.matchMedia(root.current);
      media.add("(prefers-reduced-motion: no-preference)", () => {
        // Chỉ ẩn khối còn nằm dưới màn hình, tránh nội dung đang đọc bị nháy.
        for (const el of gsap.utils.toArray<HTMLElement>("[data-reveal]")) {
          if (el.getBoundingClientRect().top < window.innerHeight) continue;
          gsap.from(el, { autoAlpha: 0, y: 28, duration: 0.6, ease: "power2.out", scrollTrigger: { trigger: el, start: "top 88%", once: true } });
        }
      });
      revert = () => media.revert();
    });
    return () => {
      disposed = true;
      revert();
    };
  }, []);

  return (
    <div ref={root} id="top" className="landing theme-light flex-1 overflow-x-clip bg-white text-[#0F172A] scheme-light">
      <LandingNav />
      <main>
        <Hero />
        <WatchDemo />
        <Overview />
        <Features />
        <HowItWorks />
        <IncidentSim />
        <Architecture />
        <GettingStarted />
        <Trust />
        <StartHere />
      </main>
      <LandingFooter />
    </div>
  );
}

// Robot trợ lý: vỏ trắng ngà bầu dục bóng (hắt sáng tím ở mép phải), mặt kính đen lõm có viền vát, hai mắt tròn phát
// sáng tím. Vẽ bằng SVG (không dùng ảnh) để mắt đổi hình và nhìn theo con trỏ được.
// - `state`: idle (chớp mắt) | thinking (mắt quét) | speaking (mắt nhún); chuyển động ở robot.module.css.
// - `happy`: mắt thành "^ ^" (rê chuột / chạm vào).
// Bản SVG dùng cho avatar nhỏ ở header cửa sổ chat và làm dự phòng khi robot 3D (robot-3d.tsx) chưa tải / không có WebGL.
import { useId } from "react";

import { cn } from "@/lib/utils";

import styles from "./robot.module.css";

export type RobotState = "idle" | "thinking" | "speaking";

export function RobotFace({
  state = "idle",
  happy = false,
  float = false,
  className,
}: {
  state?: RobotState;
  happy?: boolean;
  float?: boolean;
  className?: string;
}) {
  const id = useId().replace(/:/g, "");
  return (
    <svg
      viewBox="0 0 64 64"
      className={cn(styles.robot, className)}
      data-state={state}
      data-happy={happy && state === "idle"}
      data-float={float}
      aria-hidden
      focusable="false"
    >
      <defs>
        {/* Vỏ: trắng ở trên trái, ngả tím lavender rồi xám ở dưới. */}
        <radialGradient id={`${id}-shell`} cx="0.36" cy="0.26" r="0.85">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset="0.45" stopColor="#f3f1fa" />
          <stop offset="0.8" stopColor="#d9d5e8" />
          <stop offset="1" stopColor="#a9a4bd" />
        </radialGradient>
        {/* Hắt sáng tím ở mép phải / dưới phải. */}
        <radialGradient id={`${id}-rim`} cx="0.92" cy="0.72" r="0.42">
          <stop offset="0" stopColor="#7c5cff" stopOpacity="0.85" />
          <stop offset="1" stopColor="#7c5cff" stopOpacity="0" />
        </radialGradient>
        {/* Mặt kính: đen sâu, ánh tím ở mép phải. */}
        <radialGradient id={`${id}-face`} cx="0.42" cy="0.45" r="0.7">
          <stop offset="0" stopColor="#0b0a10" />
          <stop offset="0.75" stopColor="#050408" />
          <stop offset="1" stopColor="#1c1240" />
        </radialGradient>
        <linearGradient id={`${id}-bevel`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#3b3550" />
          <stop offset="1" stopColor="#ffffff" />
        </linearGradient>
        <filter id={`${id}-glow`} x="-150%" y="-150%" width="400%" height="400%">
          <feGaussianBlur in="SourceAlpha" stdDeviation="1.3" result="b" />
          <feFlood floodColor="#8b5cf6" floodOpacity="1" />
          <feComposite in2="b" operator="in" result="g" />
          <feMerge>
            <feMergeNode in="g" />
            <feMergeNode in="g" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
        <filter id={`${id}-soft`} x="-20%" y="-20%" width="140%" height="140%">
          <feGaussianBlur stdDeviation="0.5" />
        </filter>
      </defs>
      <g className={styles.face}>
        {/* Vỏ trắng bầu dục. */}
        <ellipse cx="32" cy="32" rx="29.5" ry="25.5" fill={`url(#${id}-shell)`} />
        <ellipse cx="32" cy="32" rx="29.5" ry="25.5" fill={`url(#${id}-rim)`} />
        <ellipse cx="32" cy="32" rx="29.5" ry="25.5" fill="none" stroke="#2b2840" strokeOpacity="0.28" strokeWidth="0.35" />
        {/* Vệt bóng trên vỏ. */}
        <path d="M13 21.5 C17 13.5 27 9.5 37 10" fill="none" stroke="#fff" strokeWidth="1.6" strokeLinecap="round" filter={`url(#${id}-soft)`} />
        <path d="M50.5 15.5 C53 17.5 55 20 56 22.5" fill="none" stroke="#fff" strokeWidth="1.1" strokeLinecap="round" opacity="0.9" />

        {/* Mặt kính. */}
        <g>
          {/* Viền vát quanh mặt kính: tối ở trên, sáng ở dưới (cảm giác lõm vào vỏ). */}
          <ellipse cx="32" cy="32.2" rx="21.6" ry="15" fill={`url(#${id}-bevel)`} opacity="0.55" />
          <ellipse cx="32" cy="32" rx="20.6" ry="14" fill={`url(#${id}-face)`} />
          <ellipse cx="32" cy="32" rx="20.6" ry="14" fill="none" stroke="#7c5cff" strokeOpacity="0.35" strokeWidth="0.5" />
          {/* Vạch sáng trên mặt kính, phản chiếu trái, ánh tím mép phải. */}
          <path d="M24.5 20.4 Q32 18.9 39.5 20.4" fill="none" stroke="#fff" strokeWidth="1.2" strokeLinecap="round" opacity="0.9" />
          <path d="M15.6 27.5 Q14.2 32 15.6 36.5" fill="none" stroke="#fff" strokeWidth="1.3" strokeLinecap="round" opacity="0.55" />
          <path d="M46.6 23.4 Q51.6 26.8 52 31" fill="none" stroke="#a78bfa" strokeWidth="1" strokeLinecap="round" opacity="0.8" filter={`url(#${id}-soft)`} />

          {/* Mắt. */}
          <g>
            <g className={styles.eyes} filter={`url(#${id}-glow)`}>
              <circle cx="27" cy="31" r="4.4" fill="#fff" />
              <circle cx="37.5" cy="31" r="4.4" fill="#fff" />
            </g>
            <g className={styles.happy} filter={`url(#${id}-glow)`} fill="none" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
              <path d="M23 32.8 L27 28.4 L31 32.8" />
              <path d="M33.5 32.8 L37.5 28.4 L41.5 32.8" />
            </g>
          </g>
        </g>
      </g>
    </svg>
  );
}

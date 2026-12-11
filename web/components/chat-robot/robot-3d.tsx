"use client";

// Robot trợ lý dựng 3D thật bằng Three.js (đã có trong package.json, cùng cách làm với cảnh 3D ở trang chào mừng):
// - Vỏ bầu dục trắng bóng (MeshPhysicalMaterial + clearcoat, phản xạ RoomEnvironment), mặt kính đen lõm có rãnh tối
//   quanh viền (ambient occlusion), mắt phát sáng trắng tím + quầng sáng (bloom nhẹ, không dùng postprocessing),
//   đèn chính tạo specular, đèn tím phía sau bên phải tạo rim light, bóng mềm bên dưới bằng một lớp CSS.
// - Chuyển động: lơ lửng; nghiêng theo con trỏ tối đa ~12° ngang / ~8° dọc (không bao giờ quay nghiêng thành một
//   đường thẳng), đèn chính dịch theo nên vệt phản chiếu đổi nhẹ; `near` (rê chuột) thì tiến lại gần; thinking: mắt
//   ngả tím, sáng theo nhịp và quét nhẹ; speaking: mắt nhún; `happy`: mắt "^ ^".
// - Hiệu năng: tải three sau khi component hiện (trước đó hiện robot SVG cùng kích thước); dừng vẽ khi tab ẩn, khi
//   khuất màn hình hoặc khi `paused`; "giảm chuyển động" thì chỉ vẽ một khung mỗi lần trạng thái đổi; không có
//   WebGL thì giữ robot SVG. Gỡ component thì giải phóng WebGL context.
import { useEffect, useRef, useState } from "react";

import { cn } from "@/lib/utils";

import { RobotFace, type RobotState } from "./robot-face";

/** Khoảng cách (px) từ tâm robot để nghiêng hết cỡ về một phía. */
const REACH = 260;
const MAX_YAW = 0.21; // ~12°
const MAX_PITCH = 0.14; // ~8°

interface Props {
  state?: RobotState;
  happy?: boolean;
  /** Tiến lại gần người dùng (rê chuột lên robot). */
  near?: boolean;
  /** Nghiêng theo con trỏ chuột. */
  track?: boolean;
  /** Tạm dừng vẽ (ví dụ cửa sổ chat đang che robot). */
  paused?: boolean;
  /** Khoảng cách camera: lớn hơn thì robot nhỏ lại trong khung (chừa chỗ khi tiến lại gần). */
  distance?: number;
  className?: string;
}

export function Robot3D({ state = "idle", happy = false, near = false, track = true, paused = false, distance = 5.1, className }: Props) {
  const hostRef = useRef<HTMLDivElement>(null);
  const shadowRef = useRef<HTMLDivElement>(null);
  const [ready, setReady] = useState(false);
  // Props mới nhất cho vòng lặp vẽ đọc mà không phải dựng lại cảnh.
  const live = useRef({ state, happy, near, track, paused });
  const redraw = useRef<() => void>(() => {});
  useEffect(() => {
    live.current = { state, happy, near, track, paused };
    redraw.current();
  }, [state, happy, near, track, paused]);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    let disposed = false;
    let cleanup = () => {};

    void Promise.all([import("three"), import("three/examples/jsm/environments/RoomEnvironment.js")]).then(([THREE, { RoomEnvironment }]) => {
      if (disposed) return;
      let renderer: InstanceType<typeof THREE.WebGLRenderer>;
      try {
        renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" });
      } catch {
        return; // không có WebGL: giữ robot SVG
      }
      // Vẽ dư độ phân giải (robot chỉ vài chục px) cho viền và mắt sắc nét; vẫn rẻ vì canvas nhỏ.
      renderer.setPixelRatio(Math.min((window.devicePixelRatio || 1) * 1.5, 3));
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.toneMapping = THREE.NeutralToneMapping; // giữ trắng sạch, tương phản rõ hơn ACES
      renderer.toneMappingExposure = 1;
      renderer.domElement.style.cssText = "position:absolute;left:0;top:0;display:block";
      host.appendChild(renderer.domElement);

      const scene = new THREE.Scene();
      const pmrem = new THREE.PMREMGenerator(renderer);
      const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
      scene.environment = envTex;
      const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 50);
      camera.position.set(0, 0, distance);

      // Đèn: chính (trên trái, tạo specular), tím phía sau phải (rim), tím nhẹ phía trước dưới phải (hắt lên vỏ).
      const key = new THREE.DirectionalLight(0xffffff, 2.6);
      key.position.set(-2.2, 3, 4);
      const rim = new THREE.PointLight(0x7c5cff, 14, 8, 1.2);
      rim.position.set(2.4, -0.6, -1.4);
      const bounce = new THREE.PointLight(0x7c5cff, 12, 8, 1.6);
      bounce.position.set(2.7, -1.7, 1.1);
      scene.add(key, rim, bounce, new THREE.AmbientLight(0xffffff, 0.12));

      const disposables: { dispose: () => void }[] = [envTex, pmrem];
      const track3 = <T extends { dispose: () => void }>(o: T) => {
        disposables.push(o);
        return o;
      };

      const robot = new THREE.Group();
      const body = new THREE.Group(); // nghiêng / tiến gần
      robot.add(body);
      scene.add(robot);

      // Vỏ bầu dục trắng bóng.
      const shell = new THREE.Mesh(
        track3(new THREE.SphereGeometry(1, 96, 64)),
        track3(
          new THREE.MeshPhysicalMaterial({
            color: 0xf3f1fa,
            roughness: 0.22,
            metalness: 0,
            clearcoat: 1,
            clearcoatRoughness: 0.025,
            sheen: 0.4,
            sheenColor: new THREE.Color(0xd9d0ff),
            envMapIntensity: 0.9,
          }),
        ),
      );
      shell.scale.set(1.16, 1, 0.82); // = SHELL (khai báo bên dưới)
      body.add(shell);

      // Viền tím ở mép vỏ phía dưới phải (fresnel): mép càng nghiêng so với mắt nhìn càng tím, chỉ ở phía đèn tím.
      const rimMat = track3(
        new THREE.ShaderMaterial({
          uniforms: { uColor: { value: new THREE.Color(0x7c5cff) }, uStrength: { value: 0.85 } },
          vertexShader: `
            varying vec3 vN; varying vec3 vV;
            void main() {
              vec4 mv = modelViewMatrix * vec4(position, 1.0);
              vN = normalize(normalMatrix * normal);
              vV = normalize(-mv.xyz);
              gl_Position = projectionMatrix * mv;
            }`,
          fragmentShader: `
            uniform vec3 uColor; uniform float uStrength;
            varying vec3 vN; varying vec3 vV;
            void main() {
              float f = pow(1.0 - max(dot(normalize(vN), normalize(vV)), 0.0), 2.4);
              float side = smoothstep(-0.15, 0.85, dot(normalize(vN), normalize(vec3(0.85, -0.55, 0.15))));
              // Mép phía đèn tím: viền tím; các mép còn lại: tối dần (khối tròn, tách khỏi nền trắng).
              vec3 edge = mix(vec3(0.33, 0.32, 0.4), uColor, side);
              float a = f * mix(0.42, uStrength, side);
              gl_FragColor = vec4(edge, clamp(a, 0.0, 1.0));
            }`,
          transparent: true,
          depthWrite: false,
        }),
      );
      const rimShell = new THREE.Mesh(shell.geometry, rimMat);
      rimShell.scale.copy(shell.scale).multiplyScalar(1.004);
      body.add(rimShell);

      // Mặt kính đen bóng, lõm trong vỏ.
      const VISOR = { x: 0.78, y: 0.55, z: 0.47, cz: 0.48 };
      const SHELL = { x: 1.16, y: 1, z: 0.82 };

      // Rãnh tối chạy đúng theo đường mặt kính gặp vỏ: chỗ tiếp giáp bị che sáng (ambient occlusion).
      const ellZ = (e: { x: number; y: number; z: number }, x: number, y: number) => e.z * Math.sqrt(Math.max(0, 1 - (x / e.x) ** 2 - (y / e.y) ** 2));
      const seam: InstanceType<typeof THREE.Vector3>[] = [];
      for (let i = 0; i < 72; i++) {
        const a = (i / 72) * Math.PI * 2;
        const dx = Math.cos(a) * VISOR.x;
        const dy = Math.sin(a) * VISOR.y;
        let lo = 0;
        let hi = 1;
        for (let n = 0; n < 24; n++) {
          const s = (lo + hi) / 2;
          if (VISOR.cz + ellZ(VISOR, s * dx, s * dy) > ellZ(SHELL, s * dx, s * dy)) lo = s;
          else hi = s;
        }
        seam.push(new THREE.Vector3(lo * dx, lo * dy, ellZ(SHELL, lo * dx, lo * dy) - 0.01));
      }
      const groove = new THREE.Mesh(
        track3(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(seam, true), 180, 0.062, 16, true)),
        track3(new THREE.MeshStandardMaterial({ color: 0x0c0b12, roughness: 0.85, metalness: 0 })),
      );
      body.add(groove);
      const visor = new THREE.Mesh(
        track3(new THREE.SphereGeometry(1, 96, 64)),
        track3(
          new THREE.MeshPhysicalMaterial({
            color: 0x000000,
            roughness: 0.03,
            metalness: 0,
            clearcoat: 1,
            clearcoatRoughness: 0.01,
            envMapIntensity: 0.22,
          }),
        ),
      );
      visor.scale.set(VISOR.x, VISOR.y, VISOR.z);
      visor.position.z = VISOR.cz;
      body.add(visor);
      /** Điểm trên bề mặt trước của mặt kính (để đặt mắt sát mặt kính). */
      const visorZ = (x: number, y: number) => VISOR.cz + VISOR.z * Math.sqrt(Math.max(0, 1 - (x / VISOR.x) ** 2 - (y / VISOR.y) ** 2)) + 0.012;

      // Quầng sáng của mắt: sprite cộng sáng với texture tròn mờ dần.
      const glowCanvas = document.createElement("canvas");
      glowCanvas.width = glowCanvas.height = 64;
      const g = glowCanvas.getContext("2d")!;
      const grad = g.createRadialGradient(32, 32, 0, 32, 32, 32);
      grad.addColorStop(0, "rgba(255,255,255,1)");
      grad.addColorStop(0.3, "rgba(255,255,255,0.55)");
      grad.addColorStop(0.6, "rgba(255,255,255,0.12)");
      grad.addColorStop(1, "rgba(255,255,255,0)");
      g.fillStyle = grad;
      g.fillRect(0, 0, 64, 64);
      const glowTex = track3(new THREE.CanvasTexture(glowCanvas));
      glowTex.colorSpace = THREE.SRGBColorSpace;

      const eyeMat = track3(new THREE.MeshBasicMaterial({ color: 0xffffff, toneMapped: false }));
      const glowMat = track3(
        new THREE.SpriteMaterial({ map: glowTex, color: 0x8b5cf6, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, opacity: 1, toneMapped: false }),
      );
      const eyeGeo = track3(new THREE.CircleGeometry(0.13, 48));
      const EYE_X = 0.235;
      const EYE_Y = 0.02;
      const eyes = new THREE.Group();
      const glows: InstanceType<typeof THREE.Sprite>[] = [];
      for (const sx of [-1, 1]) {
        const x = sx * EYE_X;
        const eye = new THREE.Mesh(eyeGeo, eyeMat);
        eye.position.set(x, EYE_Y, visorZ(x, EYE_Y));
        eye.lookAt(x * 1.6, EYE_Y * 1.6, 3); // theo độ cong của mặt kính
        eyes.add(eye);
        const glow = new THREE.Sprite(glowMat);
        glow.position.set(x, EYE_Y, visorZ(x, EYE_Y) + 0.02);
        glow.scale.setScalar(0.62);
        glows.push(glow);
        body.add(glow);
      }
      body.add(eyes);

      // Mắt cười "^ ^": ống mảnh chạy theo hình chữ V ngược.
      const happyEyes = new THREE.Group();
      for (const sx of [-1, 1]) {
        const x = sx * EYE_X;
        const z = visorZ(x, EYE_Y) + 0.01;
        const path = new THREE.CurvePath<InstanceType<typeof THREE.Vector3>>();
        const a = new THREE.Vector3(x - 0.12, EYE_Y - 0.06, z);
        const b = new THREE.Vector3(x, EYE_Y + 0.07, z + 0.005);
        const c = new THREE.Vector3(x + 0.12, EYE_Y - 0.06, z);
        path.add(new THREE.LineCurve3(a, b));
        path.add(new THREE.LineCurve3(b, c));
        happyEyes.add(new THREE.Mesh(track3(new THREE.TubeGeometry(path, 24, 0.03, 10, false)), eyeMat));
      }
      happyEyes.scale.y = 0.001;
      body.add(happyEyes);

      const eyeColor = new THREE.Color();
      const WHITE = new THREE.Color(0xffffff);
      const VIOLET = new THREE.Color(0xc4b5fd);
      const GLOW_IDLE = new THREE.Color(0x7c4dff);
      const GLOW_THINK = new THREE.Color(0xa855f7);

      const resize = () => {
        // Canvas đúng kích thước px của khung (không kéo giãn bằng CSS, tránh mờ).
        const r = host.getBoundingClientRect();
        const w = Math.max(1, Math.round(r.width));
        const h = Math.max(1, Math.round(r.height));
        renderer.setSize(w, h, true);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
      };
      resize();
      const ro = new ResizeObserver(() => {
        resize();
        redraw.current();
      });
      ro.observe(host);

      // Trạng thái chuyển động (đuổi theo đích cho mượt).
      const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      const fine = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
      let aimX = 0;
      let aimY = 0;
      let yaw = 0;
      let pitch = 0;
      let nearT = 0;
      let happyT = 0;
      let thinkT = 0;
      let nextBlink = 2.5;
      const clock = new THREE.Clock();

      const onMove = (e: PointerEvent) => {
        if (!live.current.track) return;
        const r = host.getBoundingClientRect();
        aimX = Math.max(-1, Math.min(1, (e.clientX - (r.left + r.width / 2)) / REACH));
        aimY = Math.max(-1, Math.min(1, (e.clientY - (r.top + r.height / 2)) / REACH));
        wake();
      };
      const onOut = (e: PointerEvent) => {
        if (!e.relatedTarget) {
          aimX = 0;
          aimY = 0;
        }
      };
      if (fine && !reduce) {
        window.addEventListener("pointermove", onMove, { passive: true });
        document.addEventListener("pointerout", onOut);
      }

      const draw = (dt: number, t: number) => {
        const p = live.current;
        const k = reduce ? 1 : 1 - Math.exp(-dt * 7); // hệ số đuổi theo, không phụ thuộc tốc độ khung hình
        const tx = p.track ? aimX : 0;
        const ty = p.track ? aimY : 0;
        yaw += (tx * MAX_YAW - yaw) * k;
        pitch += (ty * MAX_PITCH - pitch) * k;
        nearT += ((p.near ? 1 : 0) - nearT) * k;
        happyT += ((p.happy && p.state === "idle" ? 1 : 0) - happyT) * (reduce ? 1 : 1 - Math.exp(-dt * 12));
        thinkT += ((p.state === "thinking" ? 1 : 0) - thinkT) * k;

        // Lơ lửng + tiến lại gần.
        const float = reduce ? 0 : Math.sin(t * 1.7) * 0.07;
        robot.position.y = float;
        body.rotation.set(pitch, yaw, -yaw * 0.15);
        body.position.z = nearT * 0.55;
        body.scale.setScalar(1 + nearT * 0.04);
        // Vệt phản chiếu đổi nhẹ theo hướng nhìn.
        key.position.set(-2.2 - yaw * 4, 3 + pitch * 4, 4);
        rim.intensity = 14 + nearT * 4;
        rimMat.uniforms.uStrength.value = 0.85 + nearT * 0.2 + thinkT * 0.15;

        // Bóng mềm: nhỏ và nhạt đi khi robot bay lên / tiến lại gần.
        const sh = shadowRef.current;
        if (sh) {
          const s = 1 - float * 1.4 + nearT * 0.06;
          sh.style.transform = `scale(${s.toFixed(3)}, 1)`;
          sh.style.opacity = (0.55 - float * 1.5 - nearT * 0.1).toFixed(3);
        }

        // Mắt.
        let sy = 1;
        let ex = 0;
        if (!reduce && t > nextBlink && p.state === "idle") {
          const b = (t - nextBlink) / 0.16;
          if (b >= 1) nextBlink = t + 2.8 + Math.random() * 3.2;
          else sy = 1 - Math.sin(b * Math.PI) * 0.9;
        }
        if (p.state === "thinking") {
          sy = 0.45;
          if (!reduce) ex = Math.sin(t * 3.4) * 0.045;
        } else if (p.state === "speaking" && !reduce) {
          sy = 1 - Math.abs(Math.sin(t * 13)) * 0.5;
        }
        eyes.scale.y += (sy * (1 - happyT) + 0.001 - eyes.scale.y) * (reduce ? 1 : 0.5);
        eyes.position.x = ex;
        happyEyes.scale.y = 0.001 + happyT;
        eyeColor.copy(WHITE).lerp(VIOLET, thinkT * 0.6);
        eyeMat.color.copy(eyeColor);
        const pulse = reduce ? 0 : thinkT * (0.5 + 0.5 * Math.sin(t * 4.2));
        glowMat.color.copy(GLOW_IDLE).lerp(GLOW_THINK, thinkT);
        glowMat.opacity = 0.85 + pulse * 0.15;
        for (const gl of glows) {
          gl.position.x = Math.sign(gl.position.x) * EYE_X + ex;
          gl.scale.setScalar(0.62 * (0.55 + 0.45 * Math.max(sy, happyT)) + pulse * 0.12);
        }

        renderer.render(scene, camera);
      };

      // Vòng lặp: chỉ chạy khi thấy được (tab hiện, trong màn hình, không bị tạm dừng) và không "giảm chuyển động".
      let frame = 0;
      let onScreen = true;
      const canRun = () => !reduce && onScreen && !document.hidden && !live.current.paused;
      const loop = () => {
        frame = 0;
        if (!canRun()) return;
        draw(Math.min(clock.getDelta(), 0.05), clock.elapsedTime);
        frame = requestAnimationFrame(loop);
      };
      const wake = () => {
        if (!frame && canRun()) {
          clock.getDelta();
          frame = requestAnimationFrame(loop);
        }
      };
      redraw.current = () => {
        if (reduce) draw(0, 0);
        else wake();
      };
      const io = new IntersectionObserver(([entry]) => {
        onScreen = entry.isIntersecting;
        wake();
      });
      io.observe(host);
      const onVis = () => wake();
      document.addEventListener("visibilitychange", onVis);

      draw(0.016, 0);
      setReady(true);
      wake();

      cleanup = () => {
        cancelAnimationFrame(frame);
        io.disconnect();
        ro.disconnect();
        document.removeEventListener("visibilitychange", onVis);
        window.removeEventListener("pointermove", onMove);
        document.removeEventListener("pointerout", onOut);
        redraw.current = () => {};
        for (const d of disposables) d.dispose();
        renderer.dispose();
        renderer.forceContextLoss();
        renderer.domElement.remove();
      };
    });

    return () => {
      disposed = true;
      cleanup();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- dựng cảnh một lần; khoảng cách camera cố định theo chỗ dùng
  }, []);

  return (
    <div className={cn("relative size-full", className)}>
      {/* Bóng mềm dưới robot. */}
      <div
        ref={shadowRef}
        aria-hidden
        className="pointer-events-none absolute bottom-[2%] left-1/2 h-[12%] w-[62%] -translate-x-1/2 rounded-[50%] bg-[radial-gradient(closest-side,rgb(20_10_40/0.55),rgb(60_30_120/0.18)_60%,transparent)] blur-[2px]"
      />
      <div ref={hostRef} className="absolute inset-x-0 top-0 bottom-[8%]">
        {/* Trước khi three tải xong / không có WebGL: robot SVG cùng chỗ. */}
        {!ready ? <RobotFace state={state} happy={happy} className="absolute inset-[6%]" /> : null}
      </div>
    </div>
  );
}

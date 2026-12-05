"use client";

// Cảnh 3D hạ tầng server ở đầu trang (Three.js, tải riêng sau khi trang hiện). Một rack đổi đỏ rồi xanh lại như
// một sự cố được xử lý. Dừng vẽ khi ra khỏi màn hình; prefers-reduced-motion chỉ vẽ một khung; không có WebGL thì
// để trống (phần chữ vẫn đủ nghĩa).
import { useEffect, useRef } from "react";

export function ServerScene({ className }: { className?: string }) {
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    let disposed = false;
    let cleanup = () => {};

    void import("three").then((THREE) => {
      if (disposed) return;
      let renderer: InstanceType<typeof THREE.WebGLRenderer>;
      try {
        renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
      } catch {
        return;
      }
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
      renderer.domElement.style.cssText = "display:block;width:100%;height:100%";
      el.appendChild(renderer.domElement);

      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 100);
      camera.position.set(7.5, 5.4, 9.5);
      camera.lookAt(0, -0.1, 0);
      scene.add(new THREE.AmbientLight(0xffffff, 0.7));
      const sun = new THREE.DirectionalLight(0x93c5fd, 2.2);
      sun.position.set(4, 8, 6);
      scene.add(sun);

      const world = new THREE.Group();
      scene.add(world);
      const grid = new THREE.GridHelper(12, 24, 0x1e3a8a, 0x172554);
      grid.position.y = -1.3;
      world.add(grid);

      const unit = new THREE.BoxGeometry(1.3, 0.3, 1.1);
      const edges = new THREE.EdgesGeometry(unit);
      const led = new THREE.BoxGeometry(0.62, 0.05, 0.02);
      const body = new THREE.MeshStandardMaterial({ color: 0x0f1e3d, metalness: 0.5, roughness: 0.45 });
      const line = new THREE.LineBasicMaterial({ color: 0x3b82f6, transparent: true, opacity: 0.55 });
      const blue = new THREE.MeshBasicMaterial({ color: 0x60a5fa });
      const alarm = new THREE.MeshBasicMaterial({ color: 0x60a5fa });
      const spots: [number, number, number][] = [
        [-2.6, 0.6, 5],
        [0, -1.6, 7],
        [2.6, 0.4, 6],
        [0.2, 2.1, 4],
      ];
      spots.forEach(([x, z, height], rack) => {
        for (let i = 0; i < height; i++) {
          const y = -1.1 + i * 0.37;
          const server = new THREE.Mesh(unit, body);
          server.position.set(x, y, z);
          server.add(new THREE.LineSegments(edges, line));
          const light = new THREE.Mesh(led, rack === 2 ? alarm : blue);
          light.position.set(-0.2, 0, 0.56);
          server.add(light);
          world.add(server);
        }
      });

      // Đường nối giữa các rack và gói tin chạy trên đó.
      const dot = new THREE.SphereGeometry(0.07, 12, 12);
      const dotMat = new THREE.MeshBasicMaterial({ color: 0xbfdbfe });
      const links = ([[0, 1], [1, 2], [2, 3], [3, 0]] as const).map(([a, b], i) => {
        const from = new THREE.Vector3(spots[a][0], -1.22, spots[a][1]);
        const to = new THREE.Vector3(spots[b][0], -1.22, spots[b][1]);
        world.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([from, to]), line));
        const packet = new THREE.Mesh(dot, dotMat);
        world.add(packet);
        return { from, to, packet, offset: i * 0.27 };
      });

      const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      let pointer = 0;
      const draw = (time: number) => {
        const t = time / 1000;
        world.rotation.y = still ? 0 : Math.sin(t * 0.22) * 0.28 + pointer * 0.12;
        const phase = t % 9;
        alarm.color.setHex(phase > 3 && phase < 6 ? 0xf87171 : phase >= 6 && phase < 7.5 ? 0x34d399 : 0x60a5fa);
        for (const l of links) l.packet.position.lerpVectors(l.from, l.to, still ? 0.5 : (t * 0.3 + l.offset) % 1);
        renderer.render(scene, camera);
      };
      const resize = () => {
        const { clientWidth: w, clientHeight: h } = el;
        if (!w || !h) return;
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        // Khung hẹp thì lùi camera để không cắt rack.
        camera.zoom = 1.3 * Math.min(1, camera.aspect / 1.15);
        camera.updateProjectionMatrix();
        draw(performance.now());
      };
      const sizer = new ResizeObserver(resize);
      sizer.observe(el);
      const viewer = new IntersectionObserver(([entry]) => renderer.setAnimationLoop(!still && entry.isIntersecting ? draw : null));
      viewer.observe(el);
      const move = (e: PointerEvent) => {
        pointer = e.clientX / window.innerWidth - 0.5;
      };
      window.addEventListener("pointermove", move, { passive: true });
      resize();

      cleanup = () => {
        window.removeEventListener("pointermove", move);
        sizer.disconnect();
        viewer.disconnect();
        renderer.setAnimationLoop(null);
        scene.traverse((o) => {
          if (o instanceof THREE.Mesh || o instanceof THREE.Line) o.geometry.dispose();
        });
        for (const m of [body, line, blue, alarm, dotMat]) m.dispose();
        grid.dispose();
        renderer.dispose();
        // Trả WebGL context ngay: trình duyệt giới hạn số context, vào ra trang nhiều lần không được dồn lại.
        renderer.forceContextLoss();
        renderer.domElement.remove();
      };
    });

    return () => {
      disposed = true;
      cleanup();
    };
  }, []);

  return <div ref={host} aria-hidden className={className} />;
}

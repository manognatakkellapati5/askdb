import { useEffect, useRef, useState } from "react";
import * as THREE from "three";

interface FloatingShape {
  mesh: THREE.Object3D;
  baseX: number;
  baseY: number;
  baseZ: number;
  floatSpeed: number;
  floatAmp: number;
  rotSpeedX: number;
  rotSpeedY: number;
  phase: number;
}

function createGlassDatabaseCylinder(
  bodyMat: THREE.Material,
  ringMat: THREE.Material,
  disposables: Array<{ dispose: () => void }>
): THREE.Group {
  const group = new THREE.Group();
  const cylGeo = new THREE.CylinderGeometry(0.62, 0.62, 1.05, 28, 1, false);
  const ringGeo = new THREE.TorusGeometry(0.63, 0.032, 12, 36);
  disposables.push(cylGeo, ringGeo);

  const body = new THREE.Mesh(cylGeo, bodyMat);
  group.add(body);

  for (const yOffset of [-0.32, 0, 0.32]) {
    const ring = new THREE.Mesh(ringGeo, ringMat);
    ring.rotation.x = Math.PI / 2;
    ring.position.y = yOffset;
    group.add(ring);
  }
  return group;
}

export function AuroraHeroCanvas() {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [webglAvailable, setWebglAvailable] = useState(true);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let renderer: THREE.WebGLRenderer | null = null;
    try {
      renderer = new THREE.WebGLRenderer({
        alpha: true,
        antialias: true,
        powerPreference: "low-power",
      });
    } catch {
      setWebglAvailable(false);
      return;
    }

    const width = container.clientWidth || window.innerWidth;
    const height = container.clientHeight || 360;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(width, height);
    renderer.domElement.style.width = "100%";
    renderer.domElement.style.height = "100%";
    renderer.domElement.style.display = "block";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
    camera.position.set(0, 0.15, 9.5);

    const ambientLight = new THREE.AmbientLight(0xffffff, 1.25);
    scene.add(ambientLight);

    const keyLight = new THREE.DirectionalLight(0x6c63ff, 1.6);
    keyLight.position.set(6, 7, 6);
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0x2dd4bf, 1.4);
    rimLight.position.set(-7, -3, 4);
    scene.add(rimLight);

    const disposables: Array<{ dispose: () => void }> = [];

    const periwinkleGlass = new THREE.MeshPhysicalMaterial({
      color: 0x6c63ff,
      transparent: true,
      opacity: 0.24,
      roughness: 0.18,
      metalness: 0.08,
      clearcoat: 0.9,
      clearcoatRoughness: 0.12,
    });
    const mintGlass = new THREE.MeshPhysicalMaterial({
      color: 0x2dd4bf,
      transparent: true,
      opacity: 0.22,
      roughness: 0.2,
      metalness: 0.05,
      clearcoat: 0.85,
      clearcoatRoughness: 0.15,
    });
    const pearlGlass = new THREE.MeshPhysicalMaterial({
      color: 0xe0e7ff,
      transparent: true,
      opacity: 0.34,
      roughness: 0.14,
      metalness: 0.04,
      clearcoat: 0.95,
    });
    const ringAccent = new THREE.MeshStandardMaterial({
      color: 0x6c63ff,
      transparent: true,
      opacity: 0.38,
      roughness: 0.25,
    });
    const mintRingAccent = new THREE.MeshStandardMaterial({
      color: 0x2dd4bf,
      transparent: true,
      opacity: 0.42,
      roughness: 0.25,
    });

    disposables.push(periwinkleGlass, mintGlass, pearlGlass, ringAccent, mintRingAccent);

    const cubeGeo = new THREE.BoxGeometry(0.95, 0.95, 0.95);
    const prismGeo = new THREE.OctahedronGeometry(0.75, 0);
    const tetraGeo = new THREE.ConeGeometry(0.7, 1.1, 4);
    disposables.push(cubeGeo, prismGeo, tetraGeo);

    const rootGroup = new THREE.Group();
    scene.add(rootGroup);

    const specs: Array<{
      mesh: THREE.Object3D;
      x: number;
      y: number;
      z: number;
      scale: number;
      speed: number;
      amp: number;
      rx: number;
      ry: number;
      phase: number;
    }> = [
      {
        mesh: createGlassDatabaseCylinder(periwinkleGlass, ringAccent, disposables),
        x: -4.6,
        y: 0.5,
        z: -0.6,
        scale: 1.05,
        speed: 0.7,
        amp: 0.26,
        rx: 0.12,
        ry: 0.22,
        phase: 0.2,
      },
      {
        mesh: createGlassDatabaseCylinder(mintGlass, mintRingAccent, disposables),
        x: 4.5,
        y: -0.35,
        z: -0.8,
        scale: 0.95,
        speed: 0.62,
        amp: 0.24,
        rx: -0.1,
        ry: -0.2,
        phase: 1.8,
      },
      {
        mesh: new THREE.Mesh(cubeGeo, pearlGlass),
        x: -2.4,
        y: -1.1,
        z: -1.4,
        scale: 0.9,
        speed: 0.8,
        amp: 0.2,
        rx: 0.18,
        ry: 0.15,
        phase: 0.9,
      },
      {
        mesh: new THREE.Mesh(prismGeo, mintGlass),
        x: 2.5,
        y: 1.15,
        z: -1.1,
        scale: 0.85,
        speed: 0.75,
        amp: 0.22,
        rx: 0.14,
        ry: -0.18,
        phase: 2.6,
      },
      {
        mesh: new THREE.Mesh(tetraGeo, periwinkleGlass),
        x: 0.2,
        y: 1.55,
        z: -2.0,
        scale: 0.82,
        speed: 0.65,
        amp: 0.18,
        rx: -0.12,
        ry: 0.16,
        phase: 3.7,
      },
      {
        mesh: new THREE.Mesh(cubeGeo, mintGlass),
        x: 5.8,
        y: 1.3,
        z: -2.1,
        scale: 0.7,
        speed: 0.55,
        amp: 0.2,
        rx: 0.16,
        ry: 0.12,
        phase: 4.4,
      },
      {
        mesh: new THREE.Mesh(prismGeo, pearlGlass),
        x: -5.7,
        y: -1.25,
        z: -1.8,
        scale: 0.78,
        speed: 0.6,
        amp: 0.18,
        rx: 0.11,
        ry: 0.21,
        phase: 5.1,
      },
    ];

    const shapes: FloatingShape[] = specs.map((item) => {
      item.mesh.position.set(item.x, item.y, item.z);
      item.mesh.scale.setScalar(item.scale);
      rootGroup.add(item.mesh);
      return {
        mesh: item.mesh,
        baseX: item.x,
        baseY: item.y,
        baseZ: item.z,
        floatSpeed: item.speed,
        floatAmp: item.amp,
        rotSpeedX: item.rx,
        rotSpeedY: item.ry,
        phase: item.phase,
      };
    });

    let targetMouseX = 0;
    let targetMouseY = 0;
    const handleMouseMove = (event: MouseEvent) => {
      const normX = (event.clientX / window.innerWidth) * 2 - 1;
      const normY = (event.clientY / window.innerHeight) * 2 - 1;
      targetMouseX = normX * 0.45;
      targetMouseY = -normY * 0.3;
    };

    const handleResize = () => {
      if (!renderer || !container) return;
      const nextWidth = container.clientWidth || window.innerWidth;
      const nextHeight = container.clientHeight || 360;
      camera.aspect = nextWidth / nextHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(nextWidth, nextHeight);
    };

    window.addEventListener("mousemove", handleMouseMove, { passive: true });
    window.addEventListener("resize", handleResize);

    const clock = new THREE.Clock();
    let frameId = 0;

    const animate = () => {
      frameId = window.requestAnimationFrame(animate);
      const elapsed = clock.getElapsedTime();

      for (const shape of shapes) {
        shape.mesh.position.y =
          shape.baseY + Math.sin(elapsed * shape.floatSpeed + shape.phase) * shape.floatAmp;
        shape.mesh.rotation.x = elapsed * shape.rotSpeedX + shape.phase;
        shape.mesh.rotation.y = elapsed * shape.rotSpeedY + shape.phase;
      }

      rootGroup.position.x += (targetMouseX - rootGroup.position.x) * 0.04;
      rootGroup.position.y += (targetMouseY - rootGroup.position.y) * 0.04;
      rootGroup.rotation.y += (targetMouseX * 0.14 - rootGroup.rotation.y) * 0.03;

      renderer?.render(scene, camera);
    };

    animate();

    return () => {
      window.cancelAnimationFrame(frameId);
      window.removeEventListener("mousemove", handleMouseMove);
      window.removeEventListener("resize", handleResize);

      for (const item of disposables) {
        item.dispose();
      }
      if (renderer) {
        renderer.dispose();
        if (renderer.domElement.parentNode === container) {
          container.removeChild(renderer.domElement);
        }
      }
    };
  }, []);

  if (!webglAvailable) {
    return (
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 overflow-hidden bg-[radial-gradient(ellipse_at_top_left,_rgba(108,99,255,0.16),_transparent_55%),radial-gradient(ellipse_at_top_right,_rgba(45,212,191,0.18),_transparent_50%)]"
      />
    );
  }

  return (
    <div
      ref={containerRef}
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 overflow-hidden"
    />
  );
}

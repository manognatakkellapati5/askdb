import { useEffect, useRef, useState } from "react";
import * as THREE from "three";

interface TerrainHeroCanvasProps {
  loading?: boolean;
}

const GRID_WIDTH = 26;
const GRID_DEPTH = 15;
const SEGMENTS_X = 76;
const SEGMENTS_Y = 44;
const PARTICLE_COUNT = 150;

function computeWaveHeight(x: number, y: number, phase: number): number {
  const primary = Math.sin(x * 0.38 + phase) * Math.cos(y * 0.48 - phase * 0.72) * 1.15;
  const secondary = Math.sin((x * 0.72 - y * 0.55) + phase * 1.18) * 0.42;
  const ridge = Math.cos(Math.sqrt(x * x * 0.14 + y * y * 0.22) - phase * 0.85) * 0.35;
  return primary + secondary + ridge;
}

export function TerrainHeroCanvas({ loading = false }: TerrainHeroCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const loadingRef = useRef(loading);
  const [webglAvailable, setWebglAvailable] = useState(true);

  useEffect(() => {
    loadingRef.current = loading;
  }, [loading]);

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
    const height = container.clientHeight || 450;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(width, height);
    renderer.domElement.style.width = "100%";
    renderer.domElement.style.height = "100%";
    renderer.domElement.style.display = "block";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(44, width / height, 0.1, 100);
    camera.position.set(-0.6, 3.8, 10.6);
    camera.lookAt(1.8, -0.4, 0);

    const terrainGroup = new THREE.Group();
    terrainGroup.position.set(2.2, -0.65, -0.5);
    terrainGroup.rotation.x = -Math.PI / 2.65;
    terrainGroup.rotation.z = -0.18;
    scene.add(terrainGroup);

    const disposables: Array<{ dispose: () => void }> = [];

    // Primary golden-bronze wireframe terrain mesh
    const baseGeo = new THREE.PlaneGeometry(GRID_WIDTH, GRID_DEPTH, SEGMENTS_X, SEGMENTS_Y);
    const basePos = baseGeo.attributes.position as THREE.BufferAttribute;
    const baseCount = basePos.count;
    const baseX = new Float32Array(baseCount);
    const baseY = new Float32Array(baseCount);
    for (let i = 0; i < baseCount; i++) {
      baseX[i] = basePos.getX(i);
      baseY[i] = basePos.getY(i);
    }

    const primaryWireMat = new THREE.MeshBasicMaterial({
      color: 0xc86d2d,
      wireframe: true,
      transparent: true,
      opacity: 0.42,
    });
    const primaryMesh = new THREE.Mesh(baseGeo, primaryWireMat);
    terrainGroup.add(primaryMesh);

    // Secondary glowing warm gold contour wireframe subtly offset above
    const contourGeo = baseGeo.clone();
    const contourPos = contourGeo.attributes.position as THREE.BufferAttribute;
    const contourMat = new THREE.MeshBasicMaterial({
      color: 0xe6a15c,
      wireframe: true,
      transparent: true,
      opacity: 0.18,
    });
    const contourMesh = new THREE.Mesh(contourGeo, contourMat);
    contourMesh.position.z = 0.08;
    terrainGroup.add(contourMesh);

    // Soft glowing vertex contour nodes along terrain ridges
    const nodePointsMat = new THREE.PointsMaterial({
      color: 0xf4c28a,
      size: 0.048,
      transparent: true,
      opacity: 0.36,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const ridgePoints = new THREE.Points(contourGeo, nodePointsMat);
    ridgePoints.position.z = 0.1;
    terrainGroup.add(ridgePoints);

    // Floating warm ember / data particles above the terrain
    const particleGeo = new THREE.BufferGeometry();
    const particlePositions = new Float32Array(PARTICLE_COUNT * 3);
    const particleSeeds = new Float32Array(PARTICLE_COUNT * 3);
    for (let i = 0; i < PARTICLE_COUNT; i++) {
      const px = (Math.random() - 0.35) * 22;
      const py = (Math.random() - 0.5) * 11;
      const pz = 0.4 + Math.random() * 4.2;
      particlePositions[i * 3] = px;
      particlePositions[i * 3 + 1] = py;
      particlePositions[i * 3 + 2] = pz;

      particleSeeds[i * 3] = px;
      particleSeeds[i * 3 + 1] = pz;
      particleSeeds[i * 3 + 2] = Math.random() * Math.PI * 2;
    }
    particleGeo.setAttribute("position", new THREE.BufferAttribute(particlePositions, 3));
    const particleMat = new THREE.PointsMaterial({
      color: 0xe6a15c,
      size: 0.085,
      transparent: true,
      opacity: 0.72,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const particles = new THREE.Points(particleGeo, particleMat);
    terrainGroup.add(particles);

    disposables.push(
      baseGeo,
      contourGeo,
      particleGeo,
      primaryWireMat,
      contourMat,
      nodePointsMat,
      particleMat
    );

    let targetMouseX = 0;
    let targetMouseY = 0;
    const handleMouseMove = (event: MouseEvent) => {
      targetMouseX = (event.clientX / window.innerWidth) * 2 - 1;
      targetMouseY = (event.clientY / window.innerHeight) * 2 - 1;
    };

    const handleResize = () => {
      if (!renderer || !container) return;
      const nextW = container.clientWidth || window.innerWidth;
      const nextH = container.clientHeight || 450;
      camera.aspect = nextW / nextH;
      camera.updateProjectionMatrix();
      renderer.setSize(nextW, nextH);
    };

    window.addEventListener("mousemove", handleMouseMove, { passive: true });
    window.addEventListener("resize", handleResize);

    let lastTime = performance.now();
    let simPhase = 0;
    let speedMultiplier = 1;
    let frameId = 0;

    const animate = (now: number) => {
      frameId = window.requestAnimationFrame(animate);
      const dt = Math.min((now - lastTime) / 1000, 0.05);
      lastTime = now;

      const targetSpeed = loadingRef.current ? 2.85 : 1.0;
      speedMultiplier += (targetSpeed - speedMultiplier) * 0.06;
      simPhase += dt * 0.72 * speedMultiplier;

      for (let i = 0; i < baseCount; i++) {
        const z = computeWaveHeight(baseX[i], baseY[i], simPhase);
        basePos.setZ(i, z);
        contourPos.setZ(i, z);
      }
      basePos.needsUpdate = true;
      contourPos.needsUpdate = true;

      const pAttr = particleGeo.attributes.position as THREE.BufferAttribute;
      for (let i = 0; i < PARTICLE_COUNT; i++) {
        const seedX = particleSeeds[i * 3];
        const seedZ = particleSeeds[i * 3 + 1];
        const phase = particleSeeds[i * 3 + 2];
        const driftZ = ((seedZ + simPhase * 0.35 + phase * 0.2) % 4.6) + 0.35;
        pAttr.setX(i, seedX + Math.sin(simPhase * 0.5 + phase) * 0.35);
        pAttr.setZ(i, driftZ);
      }
      pAttr.needsUpdate = true;

      // Subtle mouse parallax orientation
      const targetRotX = -Math.PI / 2.65 + targetMouseY * 0.09;
      const targetRotZ = -0.18 + targetMouseX * 0.14;
      terrainGroup.rotation.x += (targetRotX - terrainGroup.rotation.x) * 0.045;
      terrainGroup.rotation.z += (targetRotZ - terrainGroup.rotation.z) * 0.045;

      renderer?.render(scene, camera);
    };

    frameId = window.requestAnimationFrame(animate);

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
        className="pointer-events-none absolute inset-0 overflow-hidden bg-[radial-gradient(ellipse_at_70%_45%,_rgba(200,109,45,0.24),_transparent_58%)]"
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

"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { Creature } from "./Creature";

/** The Mind and its Twin, side by side on a white floor. */
export default function StageCanvas({ leaves, calm }: { leaves: number; calm: boolean }) {
  return (
    <Canvas camera={{ position: [0, 1.25, 7.2], fov: 30 }} dpr={[1, 2]} gl={{ alpha: true, toneMapping: THREE.NeutralToneMapping }}>
      <Light />
      <Pair leaves={leaves} calm={calm} />
    </Canvas>
  );
}

function Pair({ leaves, calm }: { leaves: number; calm: boolean }) {
  const width = useThree((s) => s.viewport.width);
  const pointer = useRef({ x: 0, y: 0 });
  const canvas = useThree((s) => s.gl.domElement);
  const invalidate = useThree((s) => s.invalidate);

  // Follow the visitor across the whole page, not only while they hover the canvas.
  useEffect(() => {
    const move = (event: PointerEvent) => {
      const box = canvas.getBoundingClientRect();
      pointer.current.x = clamp((event.clientX - (box.left + box.width * 0.4)) / (box.width * 0.5));
      pointer.current.y = clamp(-(event.clientY - (box.top + box.height * 0.45)) / (box.height * 0.6));
      invalidate();
    };
    window.addEventListener("pointermove", move, { passive: true });
    return () => window.removeEventListener("pointermove", move);
  }, [canvas, invalidate]);

  const gap = Math.min(width * 0.22, 1);
  const scale = Math.min(width / 4.2, 1);
  return (
    <group position={[0, -0.72, 0]} scale={scale}>
      <Glow x={-gap / scale} colour="#1237e6" strength={0.34} />
      <Glow x={gap / scale} colour="#7aa6ee" strength={0.3} />
      <group position={[-gap / scale, 0, 0]}>
        <Follower pointer={pointer} leaves={leaves} calm={calm} />
      </group>
      <group position={[gap / scale, 0, -0.12]}>
        <Creature frozen calm={calm} />
      </group>
    </group>
  );
}

function Follower({
  pointer,
  leaves,
  calm,
}: {
  pointer: React.RefObject<{ x: number; y: number }>;
  leaves: number;
  calm: boolean;
}) {
  // Passing the live object lets the creature read it each frame without re-rendering React.
  const live = useMemo(
    () => ({
      get x() {
        return pointer.current.x;
      },
      get y() {
        return pointer.current.y;
      },
    }),
    [pointer],
  );
  return <Creature leaves={leaves} calm={calm} pointer={live} />;
}

/** Each body lends its colour to the white floor: a tight shadow and a long soft reflection. */
function Glow({ x, colour, strength }: { x: number; colour: string; strength: number }) {
  const material = useMemo(
    () =>
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        uniforms: { uColour: { value: new THREE.Color(colour) }, uStrength: { value: strength } },
        vertexShader:
          "varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
        fragmentShader: `
          uniform vec3 uColour; uniform float uStrength; varying vec2 vUv;
          void main() {
            vec2 p = (vUv - vec2(0.5, 0.86)) * vec2(3.6, 4.4);
            float contact = exp(-dot(p * vec2(1.0, 5.5), p * vec2(1.0, 5.5)) * 2.2);
            float down = max(-p.y, 0.0);
            float mirror = exp(-p.x * p.x * 2.6) * exp(-down * 1.15) * step(p.y, 0.0) * smoothstep(0.0, 0.35, down);
            float edge = smoothstep(0.0, 0.12, vUv.x) * smoothstep(1.0, 0.88, vUv.x) * smoothstep(0.0, 0.2, vUv.y);
            gl_FragColor = vec4(uColour, (contact * 1.3 + mirror * 0.8) * uStrength * edge);
          }`,
      }),
    [colour, strength],
  );
  return (
    <mesh position={[x, -0.86, 0.3]} material={material}>
      <planeGeometry args={[3.2, 2.5]} />
    </mesh>
  );
}

function Light() {
  const { gl, scene } = useThree();
  useEffect(() => {
    const maker = new THREE.PMREMGenerator(gl);
    const room = maker.fromScene(new RoomEnvironment(), 0.05);
    scene.environment = room.texture;
    scene.environmentIntensity = 0.42;
    return () => {
      scene.environment = null;
      room.dispose();
      maker.dispose();
    };
  }, [gl, scene]);
  const sun = useRef<THREE.DirectionalLight>(null);
  useFrame(() => sun.current?.lookAt(0, 0, 0));
  return (
    <>
      <directionalLight ref={sun} position={[-3.5, 5, 5]} intensity={2.4} />
      <directionalLight position={[4, 2, -3]} intensity={1.3} color="#a9c4ff" />
      <hemisphereLight args={["#ffffff", "#8fb0ff", 0.5]} />
    </>
  );
}

const clamp = (value: number) => Math.min(Math.max(value, -1), 1);

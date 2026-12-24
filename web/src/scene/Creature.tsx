"use client";

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";

interface Props {
  /** The Mind moves, looks and grows. The Twin is the same body, stopped on day one. */
  frozen?: boolean;
  /** One leaf per lesson that survived. */
  leaves?: number;
  calm: boolean;
  pointer?: { x: number; y: number };
}

/** Height and radius down the body: a soft bell with a low belly. */
const PROFILE: [radius: number, height: number][] = [
  [0, 0.1],
  [0.34, 0.09],
  [0.56, 0.15],
  [0.675, 0.32],
  [0.705, 0.56],
  [0.68, 0.86],
  [0.63, 1.14],
  [0.56, 1.38],
  [0.45, 1.58],
  [0.29, 1.72],
  [0.13, 1.78],
  [0, 1.79],
];

export function Creature({ frozen = false, leaves = 0, calm, pointer }: Props) {
  const body = useRef<THREE.Group>(null);
  const face = useRef<THREE.Group>(null);
  const arms = [useRef<THREE.Mesh>(null), useRef<THREE.Mesh>(null)] as const;
  const sprout = useRef<THREE.Group>(null);
  const alive = !frozen && !calm;

  const shape = useMemo(() => {
    const curve = new THREE.SplineCurve(PROFILE.map(([r, y]) => new THREE.Vector2(r, y)));
    const outline = curve.getPoints(72).map((p) => new THREE.Vector2(Math.max(p.x, 0), p.y));
    return new THREE.LatheGeometry(outline, 96);
  }, []);
  const stalk = useMemo(
    () =>
      new THREE.TubeGeometry(
        new THREE.CatmullRomCurve3([
          new THREE.Vector3(0, 0, 0),
          new THREE.Vector3(0.015, 0.12, 0),
          new THREE.Vector3(-0.02, 0.25, 0.01),
        ]),
        20,
        0.036,
        12,
      ),
    [],
  );
  const leaf = useMemo(() => {
    const geometry = new THREE.SphereGeometry(0.2, 32, 24);
    geometry.scale(1, 0.24, 0.52);
    geometry.translate(0.19, 0, 0);
    // Curl the tip upward.
    const at = geometry.attributes.position as THREE.BufferAttribute;
    for (let i = 0; i < at.count; i++) at.setY(i, at.getY(i) + at.getX(i) ** 2 * 0.8);
    geometry.computeVertexNormals();
    return geometry;
  }, []);
  const arm = useMemo(() => {
    // A soft teardrop: narrow at the shoulder, round at the hand.
    const outline = Array.from({ length: 41 }, (_, i) => {
      const s = i / 40;
      const radius = Math.sin(Math.PI * Math.min(s, 1)) ** 0.62 * (0.105 + 0.085 * s);
      return new THREE.Vector2(Math.max(radius, 0), -s * 0.68 + 0.08);
    });
    return new THREE.LatheGeometry(outline.reverse(), 40);
  }, []);
  const lid = useMemo(() => new THREE.TorusGeometry(0.062, 0.0115, 10, 24, Math.PI), []);

  useFrame(({ clock }, delta) => {
    if (!alive || !body.current || !face.current || !sprout.current) return;
    const t = clock.elapsedTime;
    const breath = Math.sin(t * 1.7);
    body.current.scale.set(1 - breath * 0.008, 1 + breath * 0.014, 1 - breath * 0.008);
    const ease = 1 - Math.exp(-delta * 4);
    const look = { x: pointer?.x ?? 0, y: pointer?.y ?? 0 };
    body.current.rotation.y += (look.x * 0.42 - body.current.rotation.y) * ease;
    body.current.rotation.x += (-look.y * 0.07 - body.current.rotation.x) * ease;
    body.current.rotation.z = Math.sin(t * 0.8) * 0.012;
    // Two quick blinks close together, then a long look, like something thinking.
    const beat = t % 5.4;
    const blink = Math.max(pulse(beat, 0.12), pulse(beat, 0.42) * 0.9);
    face.current.scale.y = 1 - blink * 0.94;
    arms.forEach((limb, i) => {
      if (limb.current) limb.current.rotation.z = (i ? 1 : -1) * (0.42 + breath * 0.04);
    });
    sprout.current.rotation.z = Math.sin(t * 1.3) * 0.07 - body.current.rotation.y * 0.18;
  });

  const skin = frozen ? (
    <meshPhysicalMaterial
      color="#a9c8f2"
      roughness={0.3}
      clearcoat={0.55}
      clearcoatRoughness={0.25}
      emissive="#8db6f2"
      emissiveIntensity={0.2}
    />
  ) : (
    <meshPhysicalMaterial color="#0a2be0" roughness={0.68} sheen={0.35} sheenRoughness={0.5} sheenColor="#4f72ff" />
  );

  return (
    <group ref={body} rotation={[0, frozen ? -0.12 : 0, 0]}>
      <mesh geometry={shape}>{skin}</mesh>
      {([-1, 1] as const).map((side, i) => (
        <group key={side} position={[side * 0.6, 0.98, 0.06]}>
          <mesh ref={arms[i]} geometry={arm} rotation={[0.1, 0, side * 0.42]}>
            {skin}
          </mesh>
        </group>
      ))}
      {([-1, 1] as const).map((side) => (
        <mesh key={side} position={[side * 0.29, 0.1, 0.14]} scale={[1, 0.62, 1.2]}>
          <sphereGeometry args={[0.23, 32, 24]} />
          {skin}
        </mesh>
      ))}

      <group position={[0, 1.24, 0]}>
        <group ref={face}>
          {([-1, 1] as const).map((side) =>
            frozen ? (
              <mesh key={side} geometry={lid} position={[side * 0.2, 0.01, 0.585]} rotation={[-0.12, side * 0.32, Math.PI]}>
                <meshStandardMaterial color="#4a6fa8" roughness={0.5} />
              </mesh>
            ) : (
              <mesh key={side} position={[side * 0.2, 0, 0.556]} scale={[1, 1.18, 0.62]}>
                <sphereGeometry args={[0.064, 32, 24]} />
                <meshPhysicalMaterial color="#05060d" roughness={0.08} clearcoat={1} />
              </mesh>
            ),
          )}
        </group>
      </group>

      <group ref={sprout} position={[0, 1.775, 0]}>
        <mesh geometry={stalk}>{skin}</mesh>
        <mesh position={[-0.02, 0.25, 0.01]}>
          <sphereGeometry args={[0.0365, 20, 16]} />
          {skin}
        </mesh>
        {Array.from({ length: Math.min(leaves, 8) }, (_, i) => (
          <mesh
            key={i}
            geometry={leaf}
            position={[-0.018, 0.24 - i * 0.022, 0.01]}
            rotation={[0, i * 2.4 - 0.35, 0.34]}
            scale={1 - i * 0.05}
          >
            {skin}
          </mesh>
        ))}
      </group>
    </group>
  );
}

function pulse(time: number, at: number): number {
  return Math.max(0, 1 - Math.abs(time - at) / 0.085);
}

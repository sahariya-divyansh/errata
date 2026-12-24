"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Bloom, EffectComposer } from "@react-three/postprocessing";
import { useEffect, useMemo, useRef, type RefObject } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { DOTS_PER_FORECAST, NO_READING, type Season, type Theory } from "@/lib/record";
import { eastward } from "@/lib/grids";
import { growBrain, type Anatomy, type Shape } from "./anatomy";
import * as arrangements from "./arrangements";
import { seeded } from "./random";
import { dotFragment, dotVertex, fogFragment, strandFragment, strandVertex } from "./shaders";

export type Form = "brain" | "twins" | "season" | "weeks";

export interface View {
  form: Form;
  colours: boolean;
  /** 0 to 1: how much of the season has happened yet. */
  until: number;
  grid: string | null;
  theory: string | null;
}

interface Props {
  season: Season;
  dots: Int16Array;
  view: View;
  calm: boolean;
  labels: RefObject<HTMLDivElement | null>;
}

const TWIN = 1;
const MIND = 2;

export default function BrainCanvas(props: Props) {
  return (
    <Canvas
      camera={{ position: [0, 0.25, 4.1], fov: 42 }}
      dpr={[1, 1.75]}
      gl={{ antialias: false, powerPreference: "high-performance" }}
    >
      <Scene {...props} />
    </Canvas>
  );
}

function Scene({ season, dots, view, calm, labels }: Props) {
  const shape = useMemo<Shape>(
    () => ({ days: season.days, hours: season.hours, grids: season.grids.map((g) => g.id) }),
    [season],
  );
  const anatomy = useMemo(() => growBrain(shape), [shape]);
  const small = useThree((s) => s.size.width < 760);

  return (
    <>
      <Fog />
      <Camera view={view} calm={calm} small={small} />
      <Forecasts who={MIND} {...{ season, dots, shape, anatomy, view, calm, small }} />
      <Forecasts who={TWIN} {...{ season, dots, shape, anatomy, view, calm, small }} />
      <Strands {...{ season, anatomy, view, calm, small }} />
      <Labels {...{ season, anatomy, view, labels, small }} />
      <EffectComposer multisampling={0}>
        <Bloom mipmapBlur intensity={0.62} luminanceThreshold={0.26} luminanceSmoothing={0.5} radius={0.72} />
      </EffectComposer>
    </>
  );
}

/** Where the Mind and the Twin sit for each form. */
function placement(who: number, form: Form, small: boolean) {
  if (form !== "twins") return { x: 0, y: 0, scale: small ? 0.52 : 1, show: who === MIND ? 1 : 0 };
  const side = who === MIND ? -1 : 1;
  return small
    ? { x: 0, y: side * -0.72, scale: 0.5, show: 1 }
    : { x: side * 0.95, y: 0, scale: 0.64, show: 0.6 };
}

interface ForecastProps {
  who: number;
  season: Season;
  dots: Int16Array;
  shape: Shape;
  anatomy: Anatomy;
  view: View;
  calm: boolean;
  small: boolean;
}

function Forecasts({ who, season, dots, shape, anatomy, view, calm, small }: ForecastProps) {
  const points = useRef<THREE.Points>(null);

  const geometry = useMemo(() => {
    const total = anatomy.ridge.length;
    const perGrid = shape.days * shape.hours;
    const signed = new Float32Array(total);
    const attributes = {
      aMiss: new Float32Array(total),
      aDay: new Float32Array(total),
      aGrid: new Float32Array(total),
      aHue: new Float32Array(total),
      aSeed: new Float32Array(total),
    };
    const random = seeded(3);
    const rank = eastward(shape.grids);
    for (let i = 0; i < total; i++) {
      const grid = Math.floor(i / perGrid);
      const raw = dots[i * DOTS_PER_FORECAST + who]!;
      const usual = season.grids[grid]!.mind / season.dots.unit;
      signed[i] = raw === NO_READING ? 0 : raw / usual;
      attributes.aMiss[i] = raw === NO_READING ? 60 : Math.abs(signed[i]!);
      attributes.aDay[i] = Math.floor((i % perGrid) / shape.hours) / shape.days;
      attributes.aGrid[i] = grid;
      attributes.aHue[i] = rank[grid]! / (shape.grids.length - 1);
      attributes.aSeed[i] = random();
    }
    const result = new THREE.BufferGeometry();
    result.setAttribute("position", new THREE.BufferAttribute(anatomy.positions, 3));
    result.setAttribute("aRidge", new THREE.BufferAttribute(anatomy.ridge, 1));
    result.setAttribute("aSeason", new THREE.BufferAttribute(arrangements.season(shape, signed), 3));
    result.setAttribute("aWeeks", new THREE.BufferAttribute(arrangements.weeks(shape, signed), 3));
    for (const [name, values] of Object.entries(attributes)) {
      result.setAttribute(name, new THREE.BufferAttribute(values, 1));
    }
    return result;
  }, [anatomy, dots, season, shape, who]);

  const material = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: dotVertex,
        fragmentShader: dotFragment,
        blending: THREE.AdditiveBlending,
        depthTest: false,
        depthWrite: false,
        transparent: true,
        uniforms: {
          uForm: { value: new THREE.Vector3(1, 0, 0) },
          uTime: { value: 0 },
          uUntil: { value: 1 },
          uSize: { value: 20 },
          uFocus: { value: -1 },
          uColours: { value: 0 },
          uFrozen: { value: who === TWIN ? 1 : 0 },
          uShow: { value: 0 },
        },
      }),
    [who],
  );

  useEffect(
    () => () => {
      geometry.dispose();
      material.dispose();
    },
    [geometry, material],
  );

  const target = useMemo(() => new THREE.Vector3(), []);
  useFrame(({ clock, gl, size }, delta) => {
    if (!points.current) return;
    const ease = calm ? 1 : 1 - Math.exp(-delta * 2.6);
    const u = material.uniforms;
    target.set(
      view.form === "brain" || view.form === "twins" ? 1 : 0,
      view.form === "season" ? 1 : 0,
      view.form === "weeks" ? 1 : 0,
    );
    u.uForm!.value.lerp(target, ease);
    u.uTime!.value = calm ? 0 : clock.elapsedTime;
    u.uUntil!.value = view.until;
    u.uColours!.value += ((view.colours ? 1 : 0) - u.uColours!.value) * ease;
    u.uFocus!.value = view.grid ? shape.grids.indexOf(view.grid) : -1;
    const place = placement(who, view.form, small);
    u.uShow!.value += (place.show - u.uShow!.value) * ease;
    u.uSize!.value = (size.height / 900) * gl.getPixelRatio() * 23 * (small ? 0.8 : 1);
    points.current.visible = u.uShow!.value > 0.01;
    points.current.position.x += (place.x - points.current.position.x) * ease;
    points.current.position.y += (place.y - points.current.position.y) * ease;
    points.current.scale.setScalar(points.current.scale.x + (place.scale - points.current.scale.x) * ease);
  });

  return <points ref={points} geometry={geometry} material={material} frustumCulled={false} />;
}

/** Each living theory is a nerve joining the places it helps most. */
function Strands({
  season,
  anatomy,
  view,
  calm,
  small,
}: Pick<ForecastProps, "season" | "anatomy" | "view" | "calm" | "small">) {
  const group = useRef<THREE.Group>(null);
  const strands = useMemo(() => {
    const at = (id: string) => {
      const i = season.grids.findIndex((g) => g.id === id) * 3;
      return new THREE.Vector3().fromArray(anatomy.centres, i);
    };
    return season.theories.flatMap((theory: Theory) => {
      const stops = theory.helps_most.map(at);
      if (stops.length < 2) return [];
      const path: THREE.Vector3[] = [];
      stops.forEach((stop, i) => {
        path.push(stop.clone().multiplyScalar(1.03));
        const next = stops[i + 1];
        if (next) {
          const lift = stop.clone().add(next).multiplyScalar(0.5);
          lift.z += 0.34 + stop.distanceTo(next) * 0.22;
          path.push(lift);
        }
      });
      const curve = new THREE.CatmullRomCurve3(path, false, "centripetal");
      const material = new THREE.ShaderMaterial({
        vertexShader: strandVertex,
        fragmentShader: strandFragment,
        blending: THREE.AdditiveBlending,
        depthTest: false,
        depthWrite: false,
        transparent: true,
        uniforms: { uTime: { value: 0 }, uShow: { value: 0 }, uStrong: { value: 0 } },
      });
      return [{ theory, material, geometry: new THREE.TubeGeometry(curve, 120, 0.0055, 5) }];
    });
  }, [anatomy, season]);

  useFrame(({ clock }, delta) => {
    if (!group.current) return;
    const ease = calm ? 1 : 1 - Math.exp(-delta * 3);
    const place = placement(MIND, view.form, small);
    group.current.position.x += (place.x - group.current.position.x) * ease;
    group.current.position.y += (place.y - group.current.position.y) * ease;
    group.current.scale.setScalar(group.current.scale.x + (place.scale - group.current.scale.x) * ease);
    const inBrain = view.form === "brain" || view.form === "twins";
    strands.forEach(({ theory, material }, i) => {
      const born = theory.born === null || theory.born / season.days <= view.until;
      const wanted = view.theory === null || view.theory === theory.id;
      const { uShow, uStrong, uTime } = material.uniforms;
      const show = !inBrain || !born || !wanted ? 0 : view.theory === theory.id ? 1 : 0.42;
      uShow!.value += (show - uShow!.value) * ease;
      uStrong!.value += ((view.theory === theory.id ? 1 : 0) - uStrong!.value) * ease;
      uTime!.value = calm ? 1.2 : clock.elapsedTime + i * 1.7;
    });
  });

  return (
    <group ref={group}>
      {strands.map(({ theory, geometry, material }) => (
        <mesh key={theory.id} geometry={geometry} material={material} frustumCulled={false} />
      ))}
    </group>
  );
}

/** Keeps the HTML labels pinned to their patch of cortex. */
function Labels({
  season,
  anatomy,
  view,
  labels,
  small,
}: Pick<ForecastProps, "season" | "anatomy" | "view" | "small"> & Pick<Props, "labels">) {
  const point = useMemo(() => new THREE.Vector3(), []);
  const normal = useMemo(() => new THREE.Vector3(), []);
  useFrame(({ camera, size }) => {
    const place = placement(MIND, view.form, small);
    for (const element of labels.current?.children ?? []) {
      const label = element as HTMLElement;
      const i = season.grids.findIndex((g) => g.id === label.dataset.grid) * 3;
      point.fromArray(anatomy.centres, i);
      // Roughly the outward direction of the surface, matching the dot shader.
      normal.set(point.x * 0.55, point.y * 0.8, point.z * 1.6).normalize();
      point.multiplyScalar(place.scale).add(normal.clone().multiplyScalar(0.04));
      point.x += place.x;
      point.y += place.y;
      const facing = normal.dot(camera.position.clone().sub(point).normalize());
      point.project(camera);
      const x = (point.x * 0.5 + 0.5) * size.width;
      const y = (-point.y * 0.5 + 0.5) * size.height;
      const visible = view.form === "brain" && facing > 0.1 && !small;
      label.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
      label.style.opacity = visible ? "1" : "0";
      label.style.pointerEvents = visible ? "auto" : "none";
    }
  });
  return null;
}

const VIEWPOINT: Record<Form, [number, number, number]> = {
  brain: [-0.5, 0.3, 4.1],
  twins: [0, 0.35, 4.4],
  season: [0, 2.7, 3.7],
  weeks: [0, 3, 4.4],
};

function Camera({ view, calm, small }: { view: View; calm: boolean; small: boolean }) {
  const camera = useThree((s) => s.camera);
  const canvas = useThree((s) => s.gl.domElement);
  const controls = useRef<OrbitControls>(null);
  const travel = useRef(0);
  const goal = useMemo(() => new THREE.Vector3(), []);

  useEffect(() => {
    const orbit = new OrbitControls(camera, canvas);
    orbit.enableDamping = true;
    orbit.enablePan = false;
    orbit.minDistance = 1.1;
    orbit.maxDistance = 7;
    orbit.rotateSpeed = 0.55;
    orbit.zoomSpeed = 0.6;
    // Once a visitor takes the wheel, the camera is theirs.
    orbit.addEventListener("start", () => (travel.current = 0));
    controls.current = orbit;
    return () => orbit.dispose();
  }, [camera, canvas]);

  useEffect(() => {
    travel.current = 1;
  }, [view.form]);

  // Nudge the picture right so the brain sits in the space the side panel leaves free.
  const { width, height } = useThree((s) => s.size);
  useEffect(() => {
    if (!(camera instanceof THREE.PerspectiveCamera)) return;
    if (small) camera.clearViewOffset();
    else camera.setViewOffset(width, height, -Math.min(width * 0.085, 130), 0, width, height);
  }, [camera, width, height, small]);

  useFrame((_, delta) => {
    if (!controls.current) return;
    if (travel.current > 0.002) {
      goal.fromArray(VIEWPOINT[view.form]).multiplyScalar(small ? 1.12 : 1);
      camera.position.lerp(goal, calm ? 1 : 1 - Math.exp(-delta * 2.2));
      travel.current *= Math.exp(-delta * 0.9);
    }
    controls.current.autoRotate = !calm && (view.form === "brain" || view.form === "weeks") && view.grid === null;
    controls.current.autoRotateSpeed = view.form === "weeks" ? 0.5 : 0.28;
    controls.current.update(delta);
  });
  return null;
}

function Fog() {
  const material = useRef<THREE.ShaderMaterial>(null);
  useFrame(({ clock, size }) => {
    if (!material.current) return;
    material.current.uniforms.uTime!.value = clock.elapsedTime;
    material.current.uniforms.uAspect!.value = size.width / size.height;
  });
  const uniforms = useMemo(() => ({ uTime: { value: 0 }, uAspect: { value: 1.6 } }), []);
  return (
    <mesh renderOrder={-1} frustumCulled={false}>
      <planeGeometry args={[2, 2]} />
      <shaderMaterial
        ref={material}
        depthTest={false}
        depthWrite={false}
        uniforms={uniforms}
        vertexShader="varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 1.0, 1.0); }"
        fragmentShader={fogFragment}
      />
    </mesh>
  );
}

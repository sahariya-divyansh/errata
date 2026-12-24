import { SimplexNoise } from "three/addons/math/SimplexNoise.js";
import { PLACE } from "@/lib/grids";
import { seeded } from "./random";

/**
 * Places every forecast somewhere in a brain.
 *
 * Seen from its left side the brain is a map: west is the forehead, north is the crown. Each
 * grid owns a patch of cortex on both halves, afternoon hours on the near side and evening
 * hours on the far side, and its patch grows outward from the middle as days go by.
 */

export interface Shape {
  days: number;
  hours: number;
  grids: string[];
}

export interface Anatomy {
  /** xyz per forecast, in the same order as the record: grid, then day, then hour. */
  positions: Float32Array;
  /** 0 deep in a fold, 1 on top of a ridge. */
  ridge: Float32Array;
  /** Middle of each grid's patch on the near side. */
  centres: Float32Array;
}

type Point = { x: number; y: number; z: number; ridge: number };

const COLUMNS = 6;

export function growBrain({ days, hours, grids }: Shape): Anatomy {
  const random = seeded(7);
  const noise = new SimplexNoise({ random });
  const perGrid = days * hours;
  const perSide = perGrid / 2;
  const positions = new Float32Array(grids.length * perGrid * 3);
  const ridge = new Float32Array(grids.length * perGrid);
  const centres = new Float32Array(grids.length * 3);
  const patches = arrange(grids);

  for (const side of [1, -1] as const) {
    const points = Array.from({ length: grids.length * perSide }, () => sample(random, noise));
    points.sort((a, b) => a.x - b.x);
    const columnSize = (grids.length / COLUMNS) * perSide;

    patches.forEach((column, c) => {
      const strip = points.slice(c * columnSize, (c + 1) * columnSize).sort((a, b) => a.y - b.y);
      column.forEach((grid, r) => {
        const patch = strip.slice(r * perSide, (r + 1) * perSide);
        const middle = mean(patch);
        patch.sort((a, b) => distance(a, middle) - distance(b, middle));
        if (side === 1) centres.set(nearest(patch, middle), grid * 3);

        patch.forEach((point, i) => {
          const day = Math.floor(i / (hours / 2));
          const hour = (i % (hours / 2)) + (side === 1 ? 0 : hours / 2);
          const at = (grid * days + day) * hours + hour;
          positions[at * 3] = point.x;
          positions[at * 3 + 1] = point.y;
          positions[at * 3 + 2] = point.z * side;
          ridge[at] = point.ridge;
        });
      });
    });
  }
  return { positions, ridge, centres };
}

/** Grid indices in equal columns west to east, each ordered south to north. */
function arrange(grids: string[]): number[][] {
  const place = (i: number) => PLACE[grids[i]!] ?? { lon: -98, lat: 39 };
  const west = grids.map((_, i) => i).sort((a, b) => place(a).lon - place(b).lon);
  const size = grids.length / COLUMNS;
  return Array.from({ length: COLUMNS }, (_, c) =>
    west.slice(c * size, (c + 1) * size).sort((a, b) => place(a).lat - place(b).lat),
  );
}

/** One random point on half a brain. Rejects points that fall inside another part. */
function sample(random: () => number, noise: SimplexNoise): Point {
  for (;;) {
    const pick = random();
    const point =
      pick < 0.77
        ? cerebrum(random, noise)
        : pick < 0.88
          ? temporal(random, noise)
          : pick < 0.975
            ? cerebellum(random)
            : stem(random);
    if (point) return point;
  }
}

function direction(random: () => number): [number, number, number] {
  const y = random() * 2 - 1;
  const angle = random() * Math.PI * 2;
  const r = Math.sqrt(1 - y * y);
  return [Math.cos(angle) * r, y, Math.abs(Math.sin(angle) * r)];
}

/** Winding folds: the noise crosses zero along the bottom of each groove. */
function fold(noise: SimplexNoise, x: number, y: number, z: number, scale: number): number {
  const bend = 0.32;
  const wx = noise.noise3d(x * 1.7, y * 1.7, z * 1.7 + 11) * bend;
  const wy = noise.noise3d(x * 1.7 + 31, y * 1.7, z * 1.7) * bend;
  const value = noise.noise3d((x + wx) * scale, (y + wy) * scale, (z + wx) * scale);
  return Math.min(Math.abs(value) / 0.46, 1);
}

function cerebrum(random: () => number, noise: SimplexNoise): Point | null {
  const [dx, dy, dz] = direction(random);
  const height = fold(noise, dx * 1.25, dy * 0.95, dz * 0.75, 2.15);
  if (random() > 0.12 + 0.88 * height) return null;
  const r = 0.86 + 0.14 * Math.sqrt(height) + (random() - 0.5) * 0.012;
  let x = dx * 1.32 * r;
  let y = dy * 0.94 * r;
  let z = dz * 0.66 * r + 0.028;
  if (y < 0) y *= 0.62; // The underside is flatter than the crown.
  y += 0.1 * Math.cos(x * 1.25) + 0.05 * x; // High in the middle, a little higher at the back.
  if (x < -0.7) z *= 1 - 0.28 * smooth(-0.7, -1.35, x); // The forehead narrows.
  if (x > 0.75) y -= 0.16 * smooth(0.75, 1.35, x); // The back rounds off downward.
  x *= 1.02;
  if (inTemporal(x, y, z) || inCerebellum(x, y, z)) return null;
  return { x, y, z, ridge: height };
}

const TEMPORAL = { x: -0.22, y: -0.44, z: 0.4, a: 0.74, b: 0.27, c: 0.25, tilt: 0.24 };

function temporal(random: () => number, noise: SimplexNoise): Point | null {
  const [dx, dy, dz] = direction(random);
  const height = fold(noise, dx * 1.4 + 5, dy * 0.7, dz * 0.7, 2.1);
  if (random() > 0.12 + 0.88 * height) return null;
  const r = 0.88 + 0.12 * Math.sqrt(height) + (random() - 0.5) * 0.012;
  const u = dx * TEMPORAL.a * r;
  const v = dy * TEMPORAL.b * r;
  const x = TEMPORAL.x + u * Math.cos(TEMPORAL.tilt) - v * Math.sin(TEMPORAL.tilt);
  const y = TEMPORAL.y + u * Math.sin(TEMPORAL.tilt) + v * Math.cos(TEMPORAL.tilt);
  const z = TEMPORAL.z + dz * TEMPORAL.c * r;
  if (inCerebellum(x, y, z)) return null;
  return { x, y, z, ridge: height };
}

function inTemporal(x: number, y: number, z: number): boolean {
  const px = x - TEMPORAL.x;
  const py = y - TEMPORAL.y;
  const u = px * Math.cos(TEMPORAL.tilt) + py * Math.sin(TEMPORAL.tilt);
  const v = -px * Math.sin(TEMPORAL.tilt) + py * Math.cos(TEMPORAL.tilt);
  const w = Math.max(z - TEMPORAL.z, 0);
  return (u / TEMPORAL.a) ** 2 + (v / TEMPORAL.b) ** 2 + (w / TEMPORAL.c) ** 2 < 0.96 && z > 0.18;
}

const CEREBELLUM = { x: 0.88, y: -0.6, z: 0.02, a: 0.46, b: 0.29, c: 0.5 };

function cerebellum(random: () => number): Point {
  const [dx, dy, dz] = direction(random);
  // Fine leaves, stacked like pages.
  const leaf = 0.5 + 0.5 * Math.cos((dy + dx * 0.25) * 34);
  const r = 0.94 + 0.06 * leaf;
  return {
    x: CEREBELLUM.x + dx * CEREBELLUM.a * r,
    y: CEREBELLUM.y + dy * CEREBELLUM.b * r,
    z: CEREBELLUM.z + dz * CEREBELLUM.c * r,
    ridge: 0.25 + 0.75 * leaf,
  };
}

function inCerebellum(x: number, y: number, z: number): boolean {
  return (
    ((x - CEREBELLUM.x) / CEREBELLUM.a) ** 2 +
      ((y - CEREBELLUM.y) / CEREBELLUM.b) ** 2 +
      ((z - CEREBELLUM.z) / CEREBELLUM.c) ** 2 <
    0.97
  );
}

function stem(random: () => number): Point {
  const t = random();
  const angle = random() * Math.PI;
  const width = 0.15 - 0.05 * t;
  return {
    x: 0.34 + 0.16 * t + Math.cos(angle) * width,
    y: -0.5 - 0.72 * t,
    z: Math.sin(angle) * width,
    ridge: 0.35 + 0.35 * random(),
  };
}

function smooth(from: number, to: number, value: number): number {
  const t = Math.min(Math.max((value - from) / (to - from), 0), 1);
  return t * t * (3 - 2 * t);
}

function mean(points: Point[]): Point {
  const total = { x: 0, y: 0, z: 0, ridge: 1 };
  for (const p of points) {
    total.x += p.x / points.length;
    total.y += p.y / points.length;
    total.z += p.z / points.length;
  }
  return total;
}

function distance(a: Point, b: Point): number {
  return (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2;
}

/** The outermost of the points closest to the middle, so labels sit on the surface. */
function nearest(sorted: Point[], middle: Point): [number, number, number] {
  const near = sorted.slice(0, 40).reduce((a, b) => (b.z > a.z ? b : a), middle);
  return [near.x, near.y, near.z];
}

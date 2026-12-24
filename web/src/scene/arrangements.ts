import { eastward } from "@/lib/grids";
import { seeded } from "./random";
import type { Shape } from "./anatomy";

/** Other ways to lay out the same forecasts. Each one answers a different question. */

/** One furrow per grid, west at the back. Time runs left to right and height is the miss. */
export function season({ days, hours, grids }: Shape, misses: Float32Array): Float32Array {
  const row = eastward(grids);
  const out = new Float32Array(misses.length * 3);
  for (let i = 0; i < misses.length; i++) {
    const grid = Math.floor(i / (days * hours));
    const hour = i % hours;
    const day = Math.floor(i / hours) % days;
    out[i * 3] = ((day + hour / hours) / days - 0.5) * 3.7;
    out[i * 3 + 1] = Math.min(Math.abs(misses[i]!), 9) * 0.05 - 0.3;
    out[i * 3 + 2] = (row[grid]! / (grids.length - 1) - 0.5) * 2.7;
  }
  return out;
}

/** A spiral where one full turn is four weeks, so the same weekday always lines up. */
export function weeks({ days, hours, grids }: Shape, misses: Float32Array): Float32Array {
  const random = seeded(11);
  const out = new Float32Array(misses.length * 3);
  for (let i = 0; i < misses.length; i++) {
    const grid = Math.floor(i / (days * hours));
    const hour = i % hours;
    const day = Math.floor(i / hours) % days;
    const time = (day + hour / hours) / days;
    const angle = ((day + hour / hours) / 28) * Math.PI * 2;
    const spread = (grid / (grids.length - 1) - 0.5) * 0.2 + (random() - 0.5) * 0.03;
    const radius = 0.32 + 1.75 * time + spread;
    const thickness = (random() - 0.5) * 0.22 * (1 - time * 0.7);
    out[i * 3] = Math.cos(angle) * radius;
    out[i * 3 + 1] = thickness + Math.max(misses[i]!, 0) * 0.02;
    out[i * 3 + 2] = Math.sin(angle) * radius;
  }
  return out;
}

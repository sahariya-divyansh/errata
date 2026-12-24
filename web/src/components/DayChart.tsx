"use client";

import { useState, type PointerEvent } from "react";
import type { Outcome, SealedForecast } from "@/lib/live";
import { count } from "@/lib/record";
import styles from "./DayChart.module.css";

const W = 860;
const H = 360;
const PAD = { top: 16, right: 20, bottom: 36, left: 66 };

/** One grid, one day: what the operator said, what the Mind said, and what happened. */
export function DayChart({
  forecast,
  outcome,
  grid,
  name,
}: {
  forecast: SealedForecast;
  outcome: Outcome | null;
  grid: string;
  name: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const row = forecast.grids.indexOf(grid);
  const mind = forecast.forecasts.mind.mw[row] ?? [];
  const official = forecast.forecasts.official.mw[row] ?? [];
  const range = forecast.forecasts.mind.range_mw[row] ?? [];
  const actual = outcome?.actual_mw[row] ?? [];
  const block = Math.max(1, mind.length / Math.max(range.length, 1));
  const edge = (i: number, last: boolean) => {
    const levels = range[Math.min(Math.floor(i / block), range.length - 1)];
    return mind[i] === null || !levels ? null : mind[i]! + (last ? levels.at(-1)! : levels[0]!);
  };
  const low = mind.map((_, i) => edge(i, false));
  const high = mind.map((_, i) => edge(i, true));

  const values = [...low, ...high, ...official, ...actual].filter((v): v is number => v != null);
  if (values.length === 0) {
    return (
      <p className={styles.empty}>
        Nothing was sealed for {name} on this day, because its hours had already started. Pick
        another grid.
      </p>
    );
  }
  const step = niceStep((Math.max(...values) - Math.min(...values)) / 4);
  const bottom = Math.floor(Math.min(...values) / step) * step;
  const top = Math.ceil(Math.max(...values) / step) * step;
  const ticks = Array.from({ length: Math.round((top - bottom) / step) + 1 }, (_, i) => bottom + i * step);
  const x = (i: number) => PAD.left + (i / (mind.length - 1)) * (W - PAD.left - PAD.right);
  const y = (v: number) => PAD.top + ((top - v) / (top - bottom)) * (H - PAD.top - PAD.bottom);
  const line = (series: (number | null)[]) =>
    series.map((v, i) => (v == null ? null : `${x(i)},${y(v)}`)).filter(Boolean).join(" ");

  const first = mind.findIndex((v) => v !== null);
  const at = hover ?? (first < 0 ? 0 : first);
  const track = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const place = (((event.clientX - box.left) / box.width) * W - PAD.left) / (W - PAD.left - PAD.right);
    setHover(Math.min(Math.max(Math.round(place * (mind.length - 1)), 0), mind.length - 1));
  };
  const say = (v: number | null | undefined) => (v == null ? "not sealed" : `${count(v)} MW`);

  return (
    <figure className={styles.figure}>
      <ul className={styles.legend}>
        <li className={styles.keyMind}>The Mind, with its 90% range</li>
        <li className={styles.keyOfficial}>Official forecast</li>
        <li className={styles.keyActual}>What happened</li>
      </ul>
      <p className={styles.readout} aria-live="polite">
        {name}, {clock(forecast.first_hour - 1 + at)}: the Mind says <strong>{say(mind[at])}</strong>, the
        operator {say(official[at])}
        {outcome ? `, and it was ${actual[at] == null ? "not reported" : `${count(actual[at]!)} MW`}` : ""}.
      </p>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={`Electricity demand forecast for ${name} from noon to midnight`}
        onPointerMove={track}
        onPointerLeave={() => setHover(null)}
      >
        {ticks.map((tick) => (
          <g key={tick}>
            <line className={styles.grid} x1={PAD.left} x2={W - PAD.right} y1={y(tick)} y2={y(tick)} />
            <text x={PAD.left - 10} y={y(tick) + 4} textAnchor="end">
              {count(tick)}
            </text>
          </g>
        ))}
        {mind.map((_, i) =>
          i % 3 === 0 || i === mind.length - 1 ? (
            <text key={i} x={x(i)} y={H - 10} textAnchor="middle">
              {clock(forecast.first_hour - 1 + i)}
            </text>
          ) : null,
        )}
        <polygon className={styles.band} points={`${line(high)} ${line(low).split(" ").reverse().join(" ")}`} />
        <polyline className={styles.official} points={line(official.map((v, i) => (mind[i] === null ? null : v)))} />
        <polyline className={styles.mind} points={line(mind)} />
        {actual.map((v, i) => v != null && <circle key={i} className={styles.actual} cx={x(i)} cy={y(v)} r={5} />)}
        {hover !== null && <line className={styles.cross} x1={x(at)} x2={x(at)} y1={PAD.top} y2={H - PAD.bottom} />}
      </svg>
      <figcaption>
        Megawatts, local time. Sealed on {forecast.issued_at.slice(0, 10)} at {forecast.issued_at.slice(11, 16)} UTC.
        Hours that had already started were left out.
      </figcaption>
    </figure>
  );
}

function niceStep(rough: number): number {
  const power = 10 ** Math.floor(Math.log10(Math.max(rough, 1)));
  const scaled = rough / power;
  return (scaled > 5 ? 10 : scaled > 2 ? 5 : scaled > 1 ? 2 : 1) * power;
}

function clock(hour: number): string {
  const twelve = hour % 12 === 0 ? 12 : hour % 12;
  return `${twelve} ${hour % 24 < 12 ? "am" : "pm"}`;
}

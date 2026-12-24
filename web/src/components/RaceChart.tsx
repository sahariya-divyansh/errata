"use client";

import { useId, useState, type PointerEvent } from "react";
import { longDate, percent, type Band, type Season } from "@/lib/record";
import styles from "./RaceChart.module.css";

const RIVALS = {
  twin: "its Twin",
  rule: "the standard method",
  blind: "the blind writer",
} as const;
type Rival = keyof typeof RIVALS;

const W = 760;
const H = 340;
const PAD = { top: 18, right: 18, bottom: 34, left: 50 };
const LOW = -0.04;
const HIGH = 0.06;

/** The Mind's lead over one rival, week by week, with the line it has to reach. */
export function RaceChart({ season }: { season: Season }) {
  const [rival, setRival] = useState<Rival>("twin");
  const [hover, setHover] = useState<number | null>(null);
  const clip = useId();
  const rows = season.race;
  const first = rows[0]!.week;
  const last = rows.at(-1)!.week;
  const x = (week: number) => PAD.left + ((week - first) / (last - first)) * (W - PAD.left - PAD.right);
  const y = (value: number) => PAD.top + ((HIGH - value) / (HIGH - LOW)) * (H - PAD.top - PAD.bottom);
  const path = (pick: (band: Band) => number) => rows.map((r) => `${x(r.week)},${y(pick(r[rival]))}`);
  const goal = season.protocol.min_gain_over_twin;
  const shown = rows[hover ?? rows.length - 1]!;

  const track = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const week = first + (((event.clientX - box.left) / box.width) * W - PAD.left) / ((W - PAD.left - PAD.right) / (last - first));
    setHover(Math.min(Math.max(Math.round(week - first), 0), rows.length - 1));
  };

  return (
    <figure className={styles.figure}>
      <div className={styles.controls} role="group" aria-label="Compare the Mind with">
        {(Object.keys(RIVALS) as Rival[]).map((key) => (
          <button key={key} type="button" aria-pressed={rival === key} onClick={() => setRival(key)}>
            Against {RIVALS[key]}
          </button>
        ))}
      </div>
      <p className={styles.readout} aria-live="polite">
        After {shown.week} weeks, on {longDate(shown.day)}, the Mind was{" "}
        <strong>
          {percent(Math.abs(shown[rival][0]), 2)} {shown[rival][0] >= 0 ? "ahead of" : "behind"} {RIVALS[rival]}
        </strong>
        <span> (95% range {signed(shown[rival][1])} to {signed(shown[rival][2])})</span>
      </p>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={`The Mind's lead over ${RIVALS[rival]} from week ${first} to week ${last}. It ends at ${signed(rows.at(-1)![rival][0])}.`}
        onPointerMove={track}
        onPointerLeave={() => setHover(null)}
      >
        <clipPath id={clip}>
          <rect x={PAD.left} y={PAD.top} width={W - PAD.left - PAD.right} height={H - PAD.top - PAD.bottom} />
        </clipPath>
        {[-0.04, -0.02, 0, 0.02, 0.04, 0.06].map((tick) => (
          <g key={tick}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y(tick)} y2={y(tick)} className={tick === 0 ? styles.zero : styles.grid} />
            <text x={PAD.left - 10} y={y(tick) + 4} textAnchor="end">
              {tick > 0 ? "+" : ""}
              {(tick * 100).toFixed(0)}%
            </text>
          </g>
        ))}
        {[4, 8, 12, 16, 20, 26].map((week) => (
          <text key={week} x={x(week)} y={H - 10} textAnchor={week === last ? "end" : week === first ? "start" : "middle"}>
            Week {week}
          </text>
        ))}
        {rival === "twin" && (
          <g className={styles.goal}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y(goal)} y2={y(goal)} />
            <text x={W - PAD.right} y={y(goal) - 8} textAnchor="end">
              Needed to pass: +{percent(goal, 0)}
            </text>
          </g>
        )}
        <g clipPath={`url(#${clip})`}>
          <polygon className={styles.band} points={[...path((b) => b[2]), ...path((b) => b[1]).reverse()].join(" ")} />
          <polyline className={styles.line} points={path((b) => b[0]).join(" ")} />
        </g>
        {hover !== null && <line className={styles.cross} x1={x(shown.week)} x2={x(shown.week)} y1={PAD.top} y2={H - PAD.bottom} />}
        <circle className={styles.dot} cx={x(shown.week)} cy={y(shown[rival][0])} r={5} />
      </svg>
      <details className={styles.table}>
        <summary>See the numbers</summary>
        <table>
          <thead>
            <tr>
              <th scope="col">Week</th>
              <th scope="col">Lead over {RIVALS[rival]}</th>
              <th scope="col">95% range</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.week}>
                <td>{row.week}</td>
                <td>{signed(row[rival][0])}</td>
                <td>
                  {signed(row[rival][1])} to {signed(row[rival][2])}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}

const signed = (value: number) => `${value >= 0 ? "+" : "−"}${percent(Math.abs(value), 2)}`;

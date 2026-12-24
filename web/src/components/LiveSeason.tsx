"use client";

import { useEffect, useMemo, useState } from "react";
import { openLive, readDay, stage, type Live, type Outcome, type SealedForecast } from "@/lib/live";
import { count, longDate, percent } from "@/lib/record";
import { DayChart } from "./DayChart";
import styles from "./LiveSeason.module.css";

type Loaded = { forecast: SealedForecast; outcome: Outcome | null };

export function LiveSeason({ names }: { names: Record<string, string> }) {
  const [live, setLive] = useState<Live | "failed" | null>(null);
  const [day, setDay] = useState<string | null>(null);
  const [grid, setGrid] = useState("ERCO");
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [today] = useState(() => new Date().toISOString().slice(0, 10));

  useEffect(() => {
    const stop = new AbortController();
    openLive(stop.signal)
      .then((found) => {
        setLive(found);
        setDay(found.summary.days.at(-1)?.day ?? null);
      })
      .catch(() => {
        if (!stop.signal.aborted) setLive("failed");
      });
    return () => stop.abort();
  }, []);

  useEffect(() => {
    if (!day || !live || live === "failed") return;
    const stop = new AbortController();
    readDay(live, day, stop.signal)
      .then(setLoaded)
      .catch(() => {
        if (!stop.signal.aborted) setLoaded(null);
      });
    return () => stop.abort();
  }, [live, day]);

  const options = useMemo(
    () => Object.entries(names).sort(([, a], [, b]) => a.localeCompare(b)),
    [names],
  );

  if (live === "failed") {
    return (
      <main className={styles.live}>
        <h1>The live season</h1>
        <p className={styles.lead}>
          The live record could not be reached. Check your connection and reload the page.
        </p>
      </main>
    );
  }
  const summary = live?.summary;
  const sealed = summary?.days.reduce((total, d) => total + d.hours, 0) ?? 0;

  return (
    <main className={styles.live}>
      <h1>Sealed before it happens</h1>
      <p className={styles.lead}>
        Every morning the Mind and its Twin write down the rest of the day for {options.length} US
        grids. The forecast is locked and published first. Then the day happens.
      </p>

      <dl className={styles.facts}>
        <div>
          <dt>Season 2</dt>
          <dd>{summary ? stage(summary, today) : "Loading"}</dd>
        </div>
        <div>
          <dt>Forecasts sealed</dt>
          <dd>{summary ? count(sealed) : "Loading"}</dd>
        </div>
        <div>
          <dt>Lead over the Twin</dt>
          <dd>
            {summary
              ? summary.lead
                ? percent(summary.lead.twin[0], 2)
                : "Not enough days yet"
              : "Loading"}
          </dd>
        </div>
      </dl>
      {summary && today < summary.starts && (
        <p className={styles.note}>
          The season starts on {longDate(summary.starts)}. Until its first lesson the Mind is an exact
          copy of its Twin, so their forecasts match.
        </p>
      )}

      {summary && summary.days.length > 0 && (
        <section aria-labelledby="day">
          <div className={styles.pick}>
            <h2 id="day">{day ? longDate(day) : ""}</h2>
            <label>
              Grid
              <select value={grid} onChange={(event) => setGrid(event.target.value)}>
                {options.map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Day
              <select value={day ?? ""} onChange={(event) => setDay(event.target.value)}>
                {[...summary.days].reverse().map((d) => (
                  <option key={d.day} value={d.day}>
                    {longDate(d.day)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {loaded && loaded.forecast.day === day && (
            <DayChart forecast={loaded.forecast} outcome={loaded.outcome} grid={grid} name={names[grid] ?? grid} />
          )}
        </section>
      )}

      {summary && summary.days.length > 0 && (
        <section aria-labelledby="days">
          <h2 id="days">Day by day</h2>
          <p>Usual miss as a share of a normal hour. Lower is better.</p>
          <div className={styles.scroll}>
            <table>
              <thead>
                <tr>
                  <th scope="col">Day</th>
                  <th scope="col">Sealed at</th>
                  <th scope="col">Official</th>
                  <th scope="col">Standard method</th>
                  <th scope="col">Twin</th>
                  <th scope="col">Mind</th>
                </tr>
              </thead>
              <tbody>
                {[...summary.days].reverse().map((d) => (
                  <tr key={d.day}>
                    <td>{longDate(d.day)}</td>
                    <td>{d.issued_at.slice(11, 16)} UTC</td>
                    {d.marks ? (
                      (["official", "rule", "twin", "mind"] as const).map((who) => (
                        <td key={who}>{percent(d.marks![who], 2)}</td>
                      ))
                    ) : (
                      <td colSpan={4}>Waiting for the day to finish</td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </main>
  );
}

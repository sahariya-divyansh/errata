import type { Metadata } from "next";
import { Nav } from "@/components/Nav";
import { SealCheck } from "@/components/SealCheck";
import { StatusMark } from "@/components/StatusMark";
import { addDays, count, longDate, percent, plainTitle } from "@/lib/record";
import { loadLedger, loadSeason } from "@/lib/record.server";
import styles from "./page.module.css";

export const metadata: Metadata = {
  title: "The record",
  description: "Every rule, every check and every failed idea.",
};

export default function RecordPage() {
  const season = loadSeason();
  const ledger = loadLedger();
  return (
    <>
      <Nav />
      <main className={styles.record}>
        <h1>The record</h1>
        <p className={styles.lead}>
          {season.title} ran from {longDate(season.first_day)} to {longDate(season.last_day)} on{" "}
          {season.grids.length} grids. It is a replay of past data: each forecast used only what was
          known that morning. Forecasts sealed before the event come next.
        </p>

        <section aria-labelledby="checks">
          <h2 id="checks">{season.verdict.headline}</h2>
          <p>
            The test could reliably notice a gain of {percent(season.verdict.detectable, 2)}, so a
            small result is not a blind spot.
          </p>
          <div className={styles.scroll}>
            <table>
              <thead>
                <tr>
                  <th scope="col">Question</th>
                  <th scope="col">Answer</th>
                  <th scope="col">95% range</th>
                  <th scope="col">Result</th>
                </tr>
              </thead>
              <tbody>
                {season.verdict.checks.map((check) => (
                  <tr key={check.question}>
                    <td>
                      <strong>{check.question}</strong>
                      <small>{check.rule}</small>
                    </td>
                    <td>{check.answer}</td>
                    <td className={styles.number}>
                      {check.low === null || check.high === null
                        ? "Not measured"
                        : `${percent(check.low, 2)} to ${percent(check.high, 2)}`}
                    </td>
                    <td>
                      <StatusMark status={check.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section aria-labelledby="contestants">
          <h2 id="contestants">The contestants</h2>
          <p>
            The Twin and the blind writer each differ from the Mind in one way only, so a gap to them has
            only one possible cause.
          </p>
          <div className={styles.scroll}>
            <table>
              <thead>
                <tr>
                  <th scope="col">Name</th>
                  <th scope="col">Score, lower is better</th>
                  <th scope="col">Usual miss</th>
                </tr>
              </thead>
              <tbody>
                {[...season.contestants]
                  .sort((a, b) => a.score - b.score)
                  .map((c) => (
                    <tr key={c.id}>
                      <td>
                        <strong>{c.label}</strong>
                        <small>{c.about}</small>
                      </td>
                      <td className={styles.number}>{c.score.toFixed(4)}</td>
                      <td className={styles.number}>{percent(c.typical_miss, 2)}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </section>

        <section aria-labelledby="theories">
          <h2 id="theories">What it believes now</h2>
          <ul className={styles.theories}>
            {season.theories.map((theory) => (
              <li key={theory.id}>
                <h3>{plainTitle(theory)}</h3>
                {plainTitle(theory) !== theory.title && <small>Sealed as “{theory.title}”</small>}
                <p>{theory.story}</p>
                <code>{theory.terms.join(", ")}</code>
                <p>
                  {theory.exam
                    ? `Learned on ${longDate(addDays(season.first_day, theory.born ?? 0))}. It cut the error by ${percent(theory.exam.gain, 2)} on hidden weeks.`
                    : "Born with it, and so was the Twin."}{" "}
                  {theory.died !== null &&
                    `Dropped on ${longDate(addDays(season.first_day, theory.died))}.`}
                </p>
                <p>
                  <strong>What would change its mind:</strong> {theory.mind_changer}
                </p>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="failed">
          <h2 id="failed">{season.failed.length} ideas that failed</h2>
          <p>
            Each one looked good on the weeks its writer could see. The hidden weeks disagreed, or
            were not sure enough.
          </p>
          <div className={`${styles.scroll} ${styles.tall}`} tabIndex={0} role="region" aria-label="Failed ideas">
            <table>
              <thead>
                <tr>
                  <th scope="col">Date</th>
                  <th scope="col">Idea</th>
                  <th scope="col">Change on hidden weeks</th>
                  <th scope="col">Chance it was luck</th>
                </tr>
              </thead>
              <tbody>
                {season.failed.map((idea, i) => (
                  <tr key={i}>
                    <td className={styles.number}>{addDays(season.first_day, idea.day)}</td>
                    <td>
                      {idea.title}
                      <small>
                        <code>{idea.terms.join(", ")}</code>
                      </small>
                    </td>
                    <td className={styles.number}>
                      {percent(Math.abs(idea.gain), 2)} {idea.gain >= 0 ? "better" : "worse"}
                    </td>
                    <td className={styles.number}>{percent(idea.p, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section aria-labelledby="grids">
          <h2 id="grids">Grid by grid</h2>
          <p>Usual miss as a share of a normal hour’s demand.</p>
          <div className={`${styles.scroll} ${styles.tall}`} tabIndex={0} role="region" aria-label="Results by grid">
            <table>
              <thead>
                <tr>
                  <th scope="col">Grid</th>
                  <th scope="col">Normal hour</th>
                  <th scope="col">Official</th>
                  <th scope="col">Twin</th>
                  <th scope="col">Mind</th>
                </tr>
              </thead>
              <tbody>
                {[...season.grids]
                  .sort((a, b) => b.normal_mw - a.normal_mw)
                  .map((grid) => (
                    <tr key={grid.id}>
                      <td>{grid.name}</td>
                      <td className={styles.number}>{count(grid.normal_mw)} MW</td>
                      <td className={styles.number}>{percent(grid.official, 2)}</td>
                      <td className={styles.number}>{percent(grid.twin, 2)}</td>
                      <td className={styles.number}>{percent(grid.mind, 2)}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </section>

        <section aria-labelledby="chain">
          <h2 id="chain">The sealed chain</h2>
          <SealCheck />
          <ol className={styles.chain}>
            {ledger.map((entry) => (
              <li key={entry.hash}>
                <strong>{entry.title}</strong>
                <span>Sealed {entry.sealed_at.replace("T", " at ").replace("Z", " UTC")}</span>
                <a href={`/record/${entry.file}`}>{entry.file}</a>
                <code>{entry.hash}</code>
              </li>
            ))}
          </ol>
        </section>
      </main>
    </>
  );
}

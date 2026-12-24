import Link from "next/link";
import { AskBox } from "@/components/AskBox";
import { Nav } from "@/components/Nav";
import { RaceChart } from "@/components/RaceChart";
import { SchoolChart } from "@/components/SchoolChart";
import { SealCheck } from "@/components/SealCheck";
import { Stage } from "@/components/Stage";
import { SUGGESTIONS } from "@/lib/ask";
import { count, lessons, longDate, percent, plainTitle } from "@/lib/record";
import { loadSeason, loadWorstMiss } from "@/lib/record.server";
import { loadExam, loadPracticeRuns, loadSchool, type PracticeRun } from "@/lib/school";
import styles from "./page.module.css";

export default function Home() {
  const season = loadSeason();
  const worst = loadWorstMiss(season);
  const school = loadSchool();
  const exam = loadExam();
  const practice = loadPracticeRuns();
  const kept = lessons(season);
  const newest = kept.at(-1);
  const [twin, rule, , official] = season.verdict.checks;
  const mind = season.contestants.find((c) => c.id === "mind")!;
  const published = season.contestants.find((c) => c.id === "official")!;

  return (
    <>
      <section className={styles.hero}>
        <Nav />
        <div className={styles.words}>
          <h1>
            A mind that grows
            <br />
            by being wrong
          </h1>
          <p>
            It forecasts America’s electricity, sees where it was wrong, and writes new theories to
            fix it. Beside it stands an identical twin that is not allowed to learn.
          </p>
        </div>

        <div className={styles.stage} aria-hidden="true">
          <Stage leaves={kept.length} />
        </div>
        <svg className={styles.threads} viewBox="0 0 1440 520" preserveAspectRatio="none" aria-hidden="true">
          <path d="M214 214C250 330 380 372 566 300" />
          <path d="M1226 250C1210 350 1060 380 872 316" />
        </svg>
        <Link href="/mind?ask=What is your newest lesson?" className={`${styles.card} ${styles.left}`}>
          <span>The Mind</span>
          <strong>{newest ? plainTitle(newest) : "Still waiting for its first lesson"}</strong>
          <small>
            {newest
              ? "The one lesson that passed. It grew a leaf for it."
              : "Every idea so far has failed the hidden exam."}
          </small>
        </Link>
        <Link href="/mind?view=twins" className={`${styles.card} ${styles.right}`}>
          <span>The Twin</span>
          <strong>Frozen since {longDate(season.first_day)}</strong>
          <small>Same body, same data, no new ideas. If the Mind is not ahead of it, it is not learning.</small>
        </Link>
        <div className={styles.ask}>
          <AskBox suggestions={SUGGESTIONS} />
        </div>
      </section>

      <main>
        <section id="result" className={styles.result}>
          <div>
            <h2>{season.verdict.headline}</h2>
            <p>
              We replayed {season.protocol.weeks} weeks of real history, {count(season.forecasts)}{" "}
              forecasts, showing it only what was known each morning. The Mind beat the official
              forecast by {percent(official!.value!)}. It beat its own Twin by only{" "}
              {percent(twin!.value!)}, and lost to a standard method by {percent(Math.abs(rule!.value!))}.
            </p>
            <p>
              We set the pass line at {percent(season.protocol.min_gain_over_twin, 0)} before running
              the test, so this is a fail. Season 1 had no neural network and no weather. It is the
              score that Season 2 has to beat.
            </p>
            <p>
              <Link href="/record">Read every check and every failed idea</Link>
            </p>
          </div>
          <RaceChart season={season} />
        </section>

        <section id="network" className={styles.network}>
          <SchoolChart school={school} />
          <div>
            <h2>It taught itself, from nothing</h2>
            <p>
              For Season 2 the Mind has a small neural network that we built and trained ourselves, in{" "}
              {Math.round(school.minutes)} minutes on an ordinary computer chip. It has never read a
              word of text. It wrote {count(school.rounds.reduce((n, r) => n + r.theories, 0))} theories
              about the past, saw which ones helped in the weeks that followed, and learned from that.
            </p>
            <p>
              To check it, we ended its schooling in June 2025 and gave it six months it had never
              seen. Its best ideas cut the error by {exam.writers.network[0].toFixed(2)}% each. A plain
              search managed {exam.writers.search[0].toFixed(2)}%, and random ideas made it worse.
            </p>
            <p>
              In practice seasons the Mind now leads its Twin by {percent(average(practice.windows["2025"]))}{" "}
              on late 2025 and {percent(average(practice.windows["2026"]))} on late 2026, averaged over
              three runs each. That is real learning, and still short of the{" "}
              {percent(season.protocol.min_gain_over_twin, 0)} it needs. Practice proves nothing, so the
              real test is live.
            </p>
            <p>
              <Link href="/live">Watch it forecast today, live</Link>
            </p>
          </div>
        </section>

        <section id="how" className={styles.how}>
          <h2>How it learns, and how we would know</h2>
          <ol>
            <li>
              <h3>It bets against the experts</h3>
              <p>
                Each grid operator publishes its own forecast. The Mind predicts how wrong that
                forecast will be. The usual official miss is {percent(published.typical_miss)} of a
                normal hour. The Mind’s is {percent(mind.typical_miss)}.
              </p>
            </li>
            <li>
              <h3>Reality marks it</h3>
              <p>
                Its worst hour was in {worst.grid} on {longDate(worst.day)}. Mistakes like that are
                what it studies to write a new theory, as a small piece of code anyone can read.
              </p>
              {newest && (
                <figure>
                  <pre>{newest.terms.join("\n")}</pre>
                  <figcaption>Its newest lesson: {plainTitle(newest).toLowerCase()}.</figcaption>
                </figure>
              )}
            </li>
            <li>
              <h3>A hidden exam decides</h3>
              <p>
                A theory is kept only if it helps on weeks its writer never saw. This season{" "}
                {season.exams} ideas sat the exam and {season.exams - season.failed.length} passed.
                Without that step, luck looks exactly like learning.
              </p>
            </li>
          </ol>
        </section>

        <section className={styles.sealed}>
          <h2>Nobody can quietly fix the past</h2>
          <p>
            The rules were sealed before the test, and each result is locked to the one before it.
            Change a single old forecast and the whole chain breaks.
          </p>
          <SealCheck />
        </section>
      </main>

      <footer className={styles.footer}>
        <p>
          Demand and official forecasts come from the US Energy Information Administration (EIA-930),
          archived by Catalyst Cooperative on Zenodo.
        </p>
        <p>
          <a href="https://github.com/sahariya-divyansh/Stratum/tree/main/errata">Source code</a>
        </p>
      </footer>
    </>
  );
}

const average = (runs: PracticeRun[]) =>
  runs.reduce((total, run) => total + run.lead_over_twin, 0) / runs.length;

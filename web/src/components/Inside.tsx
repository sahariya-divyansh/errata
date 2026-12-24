"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { ask, SUGGESTIONS, type Answer } from "@/lib/ask";
import { addDays, count, longDate, percent, plainTitle, type Season, type WorstMiss } from "@/lib/record";
import type { Form, View } from "@/scene/BrainCanvas";
import { Guard } from "./Guard";
import styles from "./Inside.module.css";
import { useCalm } from "./useCalm";

const BrainCanvas = dynamic(() => import("@/scene/BrainCanvas"), { ssr: false });

const FORMS: { id: Form; label: string; about: string }[] = [
  { id: "brain", label: "Brain", about: "A map of America. West is the forehead, north is the crown." },
  { id: "twins", label: "Twins", about: "The Mind on the left, its frozen Twin on the right." },
  { id: "season", label: "Season", about: "One row per grid, west at the back, June to December. Height is the miss." },
  { id: "weeks", label: "Weeks", about: "Time winds outward. One turn is four weeks." },
];
const LABELLED = ["BPAT", "CISO", "ERCO", "MISO", "NYIS", "FPL", "PSCO", "SOCO"];
const GROW_SECONDS = 16;

export interface Head {
  id: string;
  label: string;
  note: string;
  folder: string;
  season: Season;
  worst: WorstMiss;
}

/** The Mind as it was after one season. Switching season starts a fresh view. */
export function Inside({ heads }: { heads: Head[] }) {
  const [chosen, choose] = useState(0);
  return <OneHead key={chosen} heads={heads} chosen={chosen} choose={choose} />;
}

function OneHead({
  heads,
  chosen,
  choose,
}: {
  heads: Head[];
  chosen: number;
  choose: (index: number) => void;
}) {
  const { season, worst, folder, note } = heads[chosen]!;
  const calm = useCalm();
  const search = useSearchParams();
  const labels = useRef<HTMLDivElement>(null);
  const [dots, setDots] = useState<Int16Array | "failed" | null>(null);
  const [view, setView] = useState<View>(() => ({
    form: FORMS.find((f) => f.id === search.get("view"))?.id ?? "brain",
    colours: false,
    until: 1,
    grid: null,
    theory: null,
  }));
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<(Answer & { question: string }) | null>(() => {
    const first = search.get("ask");
    return first ? { question: first, ...ask(first, season, worst) } : null;
  });
  const [growing, setGrowing] = useState(false);

  useEffect(() => {
    const stop = new AbortController();
    fetch(`${folder}${season.dots.file}`, { signal: stop.signal })
      .then((response) => (response.ok ? response.arrayBuffer() : Promise.reject(new Error("missing"))))
      .then((buffer) => setDots(new Int16Array(buffer)))
      .catch(() => {
        if (!stop.signal.aborted) setDots("failed");
      });
    return () => stop.abort();
  }, [folder, season]);

  useEffect(() => {
    if (!growing) return;
    let frame = 0;
    const start = performance.now();
    const step = (now: number) => {
      const until = Math.min((now - start) / 1000 / GROW_SECONDS, 1);
      setView((v) => ({ ...v, until }));
      if (until < 1) frame = requestAnimationFrame(step);
      else setGrowing(false);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [growing]);

  const answerTo = useCallback(
    (text: string) => {
      const reply = ask(text, season, worst);
      setAnswer({ question: text, ...reply });
      setQuestion("");
      setView((v) => ({
        ...v,
        form: reply.grid || reply.theory ? "brain" : v.form,
        grid: reply.grid ?? null,
        theory: reply.theory ?? null,
      }));
    },
    [season, worst],
  );
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (question.trim()) answerTo(question.trim());
  };

  const day = Math.min(Math.floor(view.until * season.days), season.days - 1);
  const alive = season.theories.filter((t) => t.born === null || t.born <= day);
  const failedSoFar = season.failed.filter((f) => f.day <= day).length;
  const theory = season.theories.find((t) => t.id === view.theory);
  const grid = season.grids.find((g) => g.id === view.grid);
  const form = FORMS.find((f) => f.id === view.form)!;
  // The camera work should start from the answer the visitor arrived with.
  const shown = useMemo<View>(
    () => (answer && view.grid === null && view.theory === null ? { ...view, grid: answer.grid ?? null, theory: answer.theory ?? null } : view),
    [answer, view],
  );

  return (
    <main className={styles.inside}>
      <h1 className={styles.hidden}>Inside the Mind</h1>
      <div className={styles.canvas} aria-hidden="true">
        {dots instanceof Int16Array && (
          <Guard instead={<p className={styles.notice}>This view needs WebGL, which your browser has switched off. The record page shows the same data as tables.</p>}>
            <BrainCanvas season={season} dots={dots} view={shown} calm={calm} labels={labels} />
          </Guard>
        )}
      </div>
      {dots === null && <p className={styles.notice}>Loading {count(season.forecasts)} forecasts</p>}
      {dots === "failed" && (
        <p className={styles.notice}>
          The forecasts could not be downloaded. Check your connection and reload the page.
        </p>
      )}
      <div ref={labels} className={styles.labels}>
        {LABELLED.map((id) => season.grids.find((g) => g.id === id)).map(
          (g) =>
            g && (
              <button key={g.id} type="button" data-grid={g.id} onClick={() => answerTo(`How do you do in ${g.name}?`)}>
                <span>
                  {g.name}
                  <small>misses by {percent(g.mind)}</small>
                </span>
              </button>
            ),
        )}
      </div>

      <header className={styles.top}>
        <Link href="/" className={styles.mark}>
          errata
        </Link>
        <div className={styles.actions}>
          <button
            type="button"
            aria-pressed={growing}
            onClick={() => {
              setAnswer(null);
              setView((v) => ({ ...v, until: growing ? 1 : 0, grid: null, theory: null }));
              setGrowing(!growing);
            }}
          >
            {growing ? "Skip to the end" : "Watch it grow"}
          </button>
          <button type="button" className={styles.wide} aria-pressed={view.form === "twins"} onClick={() => setView((v) => ({ ...v, form: v.form === "twins" ? "brain" : "twins", grid: null }))}>
            Split from its Twin
          </button>
          <button type="button" aria-pressed={view.colours} onClick={() => setView((v) => ({ ...v, colours: !v.colours }))}>
            Colours
          </button>
        </div>
      </header>

      <aside className={styles.side}>
        <div className={styles.heads} role="group" aria-label="Season">
          {heads.map((head, index) => (
            <button key={head.id} type="button" aria-pressed={index === chosen} onClick={() => choose(index)}>
              {head.label}
            </button>
          ))}
        </div>
        <p className={styles.seasonNote}>
          {note} {longDate(season.first_day)} to {longDate(season.last_day)}.
        </p>
        <dl>
          <div>
            <dt>Forecasts</dt>
            <dd>{count(Math.round((season.forecasts * (day + 1)) / season.days))}</dd>
          </div>
          <div>
            <dt>Grids</dt>
            <dd>{season.grids.length}</dd>
          </div>
          <div>
            <dt>Ideas that failed</dt>
            <dd>{failedSoFar}</dd>
          </div>
          <div>
            <dt>Theories alive</dt>
            <dd>{alive.length}</dd>
          </div>
        </dl>
        <ul>
          {alive.map((t) => (
            <li key={t.id}>
              <button
                type="button"
                aria-pressed={shown.theory === t.id}
                onClick={() => {
                  setAnswer(null);
                  setView((v) => ({ ...v, form: "brain", grid: null, theory: v.theory === t.id ? null : t.id }));
                }}
              >
                {plainTitle(t)}
                {t.exam && <em>learned</em>}
              </button>
            </li>
          ))}
        </ul>
        <p>{view.until < 1 ? longDate(addDays(season.first_day, day)) : "Every dot is one real forecast. Bright is close, orange is badly wrong."}</p>
      </aside>

      {(answer || theory || grid) && (
        <section className={styles.panel} aria-live="polite">
          <button
            type="button"
            className={styles.close}
            aria-label="Close"
            onClick={() => {
              setAnswer(null);
              setView((v) => ({ ...v, grid: null, theory: null }));
            }}
          >
            <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
              <path d="M3 3l10 10M13 3 3 13" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
          </button>
          {answer ? (
            <>
              <h2>{answer.question}</h2>
              <p>{answer.text}</p>
            </>
          ) : (
            theory && (
              <>
                <h2>{plainTitle(theory)}</h2>
                <p>{theory.story}</p>
                <code>{theory.terms.join(", ")}</code>
                <p>
                  {theory.exam
                    ? `It cut the error by ${percent(theory.exam.gain, 2)} on weeks its writer had never seen.`
                    : "The Mind was born with this one, and so was its Twin."}
                </p>
                <p>What would change its mind: {theory.mind_changer}</p>
              </>
            )
          )}
        </section>
      )}

      <nav className={styles.forms} aria-label="Ways to see it">
        <div>
          {FORMS.map(({ id, label }) => (
            <button key={id} type="button" aria-pressed={view.form === id} onClick={() => setView((v) => ({ ...v, form: id, grid: null, theory: null }))}>
              {label}
            </button>
          ))}
        </div>
        <p>{form.about}</p>
      </nav>

      <form className={styles.ask} onSubmit={submit}>
        <input
          aria-label="Ask the Mind a question"
          list="suggestions"
          placeholder="Ask the Mind"
          value={question}
          maxLength={200}
          onChange={(event) => setQuestion(event.target.value)}
        />
        <datalist id="suggestions">
          {SUGGESTIONS.map((text) => (
            <option key={text} value={text} />
          ))}
        </datalist>
      </form>
    </main>
  );
}

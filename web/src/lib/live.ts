/** The live season, read from the public repository so that the site never needs rebuilding. */

const REPOSITORY = "https://raw.githubusercontent.com/sahariya-divyansh/Stratum";
const SOURCES = [
  `${REPOSITORY}/main/errata/record/`,
  `${REPOSITORY}/claude/wonderful-volta-cx7bri/errata/record/`,
  "/record/",
];

export type Rival = "official" | "rule" | "twin" | "mind" | "blind";
type Band = [value: number, low: number, high: number];

export interface LiveDay {
  day: string;
  issued_at: string;
  hours: number;
  marks: Record<Rival, number> | null;
}

export interface LiveSummary {
  rules: string;
  starts: string;
  ends: string;
  weeks: number;
  needed: number;
  days: LiveDay[];
  lead: ({ days: number } & Record<"twin" | "rule" | "blind" | "official", Band>) | null;
  alive: { theory: { title: string; story: string; terms: string[]; author: string }; born: string }[];
  exams: number;
  failed: { day: string; title: string; terms: string[] }[];
}

export interface SealedForecast {
  day: string;
  issued_at: string;
  first_hour: number;
  grids: string[];
  normal_mw: number[];
  forecasts: Record<Rival, { mw: (number | null)[][]; range_mw: number[][][] }>;
}

export interface Outcome {
  day: string;
  actual_mw: (number | null)[][];
}

export interface Live {
  base: string;
  summary: LiveSummary;
}

/** The freshest copy of the record that answers. */
export async function openLive(signal?: AbortSignal): Promise<Live> {
  for (const base of SOURCES) {
    try {
      const response = await fetch(`${base}live/summary.json`, { signal, cache: "no-store" });
      if (response.ok) return { base, summary: (await response.json()) as LiveSummary };
    } catch (error) {
      if (signal?.aborted) throw error;
    }
  }
  throw new Error("No copy of the live record answered");
}

export async function readDay(
  live: Live,
  day: string,
  signal?: AbortSignal,
): Promise<{ forecast: SealedForecast; outcome: Outcome | null }> {
  const read = async <T>(name: string) => {
    const response = await fetch(`${live.base}live/${name}/${day}.json`, { signal });
    if (!response.ok) throw new Error(`${name} for ${day} is missing`);
    return (await response.json()) as T;
  };
  const marked = live.summary.days.find((d) => d.day === day)?.marks;
  const [forecast, outcome] = await Promise.all([
    read<SealedForecast>("forecasts"),
    marked ? read<Outcome>("outcomes") : null,
  ]);
  return { forecast, outcome };
}

/** What to say about how far the season has got. */
export function stage(summary: LiveSummary, today: string): string {
  const marked = summary.days.filter((d) => d.marks && d.day >= summary.starts).length;
  if (today < summary.starts) return "Dress rehearsal";
  if (marked < 14) return `Day ${daysBetween(summary.starts, today) + 1}, too early to judge`;
  return `Week ${Math.floor(daysBetween(summary.starts, today) / 7) + 1} of ${summary.weeks}`;
}

export function daysBetween(from: string, to: string): number {
  return Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000);
}

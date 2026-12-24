/** Types for the sealed season file, plus the few facts the site works out from it. */

export type Status = "pass" | "fail" | "unproven";
export type Band = [value: number, low: number, high: number];

export interface Theory {
  id: string;
  title: string;
  story: string;
  author: "founder" | "search" | "network" | "model";
  mind_changer: string;
  terms: string[];
  born: number | null;
  died: number | null;
  exam: { gain: number; p: number } | null;
  saved_by_week: (number | null)[];
  helps_most: string[];
  hurts_most: string[];
}

export interface Grid {
  id: string;
  name: string;
  normal_mw: number;
  official: number;
  twin: number;
  mind: number;
}

export interface Season {
  title: string;
  writer: "search" | "network" | "model";
  first_day: string;
  last_day: string;
  days: number;
  first_hour: number;
  hours: number;
  forecasts: number;
  exams: number;
  protocol: { digest: string; min_gain_over_twin: number; futility_gain: number; weeks: number };
  verdict: {
    status: Status;
    headline: string;
    detectable: number;
    checks: {
      question: string;
      rule: string;
      answer: string;
      status: Status;
      value: number | null;
      low: number | null;
      high: number | null;
    }[];
  };
  contestants: {
    id: "mind" | "twin" | "blind" | "rule" | "official";
    label: string;
    about: string;
    score: number;
    typical_miss: number;
    theories: number;
  }[];
  race: { week: number; day: string; twin: Band; rule: Band; blind: Band }[];
  grids: Grid[];
  theories: Theory[];
  failed: { day: number; title: string; terms: string[]; gain: number; p: number }[];
  dots: { file: string; sha256: string; unit: number; fields: string[] };
}

export const DOTS_PER_FORECAST = 3;
export const NO_READING = -32768;

export interface WorstMiss {
  grid: string;
  day: string;
  hour: number;
  miss: number;
}

/** The single worst hour in the season. */
export function worstMiss(season: Season, dots: Int16Array): WorstMiss {
  let at = 0;
  let size = -1;
  for (let i = 0; i * DOTS_PER_FORECAST < dots.length; i++) {
    const miss = dots[i * DOTS_PER_FORECAST + 2]!;
    if (miss !== NO_READING && Math.abs(miss) > size) {
      size = Math.abs(miss);
      at = i;
    }
  }
  const perGrid = season.days * season.hours;
  const within = at % perGrid;
  return {
    grid: season.grids[Math.floor(at / perGrid)]!.name,
    day: addDays(season.first_day, Math.floor(within / season.hours)),
    hour: season.first_hour + (within % season.hours),
    miss: dots[at * DOTS_PER_FORECAST + 2]! * season.dots.unit,
  };
}

export function addDays(day: string, count: number): string {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + count);
  return date.toISOString().slice(0, 10);
}

export function longDate(day: string): string {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}

export function percent(value: number, places = 1): string {
  return `${(value * 100).toFixed(places)}%`;
}

export function count(value: number): string {
  return value.toLocaleString("en-US");
}

/** The search writer's titles are built from parts. These say the same thing the way a person would. */
const PLAIN: Record<string, string> = {
  "neg(fc_shape)": "Experts misjudge the quiet hours of the day",
};

export function plainTitle(theory: Pick<Theory, "title" | "terms">): string {
  return PLAIN[theory.terms.join("\n")] ?? theory.title;
}

/** Lessons the Mind earned and still uses. Each one is a leaf on its sprout. */
export function lessons(season: Season): Theory[] {
  return season.theories.filter((t) => t.exam && t.died === null);
}

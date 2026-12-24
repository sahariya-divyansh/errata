import "server-only";
import { readFileSync } from "node:fs";
import { join } from "node:path";

export interface School {
  studied_until: string;
  numbers: number;
  minutes: number;
  rounds: { round: number; theories: number; helped: number; average_gain: number }[];
}

export interface Exam {
  schooling_ended: string;
  examined_until: string;
  /** Mean gain in percent and its standard error, per kind of writer. */
  writers: Record<"chance" | "search" | "network, blindfolded" | "network", [number, number]>;
}

export interface PracticeRun {
  seed: number;
  lead_over_twin: number;
  lead_over_standard: number;
}

const read = <T>(...path: string[]) =>
  JSON.parse(readFileSync(join(process.cwd(), "public", ...path), "utf8")) as T;

export const loadSchool = () => read<School>("school", "network.json");
export const loadExam = () => read<Exam>("school", "exam.json");
export const loadPracticeRuns = () =>
  read<{ windows: Record<"2025" | "2026", PracticeRun[]> }>("practice", "seeds.json");

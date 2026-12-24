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

const read = <T>(name: string) =>
  JSON.parse(readFileSync(join(process.cwd(), "public", "school", name), "utf8")) as T;

export const loadSchool = () => read<School>("weights.json");
export const loadExam = () => read<Exam>("exam.json");

import "server-only";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { Entry } from "./ledger";
import { worstMiss, type Season, type WorstMiss } from "./record";

const folder = join(process.cwd(), "public", "record");

/** The newest sealed season, read once when the site is built. */
export function loadSeason(): Season {
  const newest = loadLedger().findLast((entry) => entry.kind === "replay");
  if (!newest) throw new Error("The record holds no season yet. Run `errata confirm` first.");
  return JSON.parse(readFileSync(join(folder, newest.file), "utf8")) as Season;
}

export function loadLedger(): Entry[] {
  return readFileSync(join(folder, "ledger.jsonl"), "utf8")
    .split("\n")
    .filter(Boolean)
    .map((line) => JSON.parse(line) as Entry);
}

export function loadWorstMiss(season: Season): WorstMiss {
  const raw = readFileSync(join(folder, season.dots.file));
  return worstMiss(season, new Int16Array(raw.buffer, raw.byteOffset, raw.byteLength / 2));
}

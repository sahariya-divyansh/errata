/** Re-checks the record in the visitor's own browser, with nothing but SHA-256. */

export interface Entry {
  seq: number;
  kind: "protocol" | "replay" | "lesson" | "forecast" | "outcome";
  title: string;
  sealed_at: string;
  file: string;
  sha256: string;
  prev: string;
  hash: string;
}

export type SealResult =
  | { intact: true; entries: number; files: number }
  | { intact: false; entry: number; reason: string };

type ReadFile = (name: string) => Promise<ArrayBuffer>;

const GENESIS = "0".repeat(64);

async function sha256(data: BufferSource): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

/** The same byte string the engine fingerprints: compact JSON with sorted keys. */
function fingerprintText(entry: Entry): string {
  const fields: Record<string, unknown> = { ...entry };
  delete fields.hash;
  return JSON.stringify(fields, Object.keys(fields).sort());
}

export async function checkSeal(entries: Entry[], read: ReadFile): Promise<SealResult> {
  const broken = (entry: number, reason: string): SealResult => ({ intact: false, entry, reason });

  let prev = GENESIS;
  for (const [position, entry] of entries.entries()) {
    if (entry.seq !== position || entry.prev !== prev) {
      return broken(position, "it does not follow the entry before it");
    }
    if ((await sha256(new TextEncoder().encode(fingerprintText(entry)))) !== entry.hash) {
      return broken(position, "it was edited after it was sealed");
    }
    prev = entry.hash;
  }

  let files = 0;
  for (let start = 0; start < entries.length; start += AT_ONCE) {
    const checked = await Promise.all(
      entries.slice(start, start + AT_ONCE).map((entry) => checkFiles(entry, read)),
    );
    const bad = checked.findIndex((result) => typeof result === "string");
    if (bad >= 0) return broken(start + bad, checked[bad] as string);
    files += (checked as number[]).reduce((total, n) => total + n, 0);
  }
  return { intact: true, entries: entries.length, files };
}

const AT_ONCE = 12;

/** How many files an entry seals, or what is wrong with them. */
async function checkFiles(entry: Entry, read: ReadFile): Promise<number | string> {
  const content = await read(entry.file);
  if ((await sha256(content)) !== entry.sha256) return "the file it seals has changed";
  if (entry.kind !== "replay") return 1;
  // A season file seals its own dot file, so follow that link too.
  const { dots } = JSON.parse(new TextDecoder().decode(content)) as {
    dots: { file: string; sha256: string };
  };
  if ((await sha256(await read(dots.file))) !== dots.sha256) return "its forecast dots have changed";
  return 2;
}

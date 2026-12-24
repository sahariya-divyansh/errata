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
  let prev = GENESIS;
  let files = 0;
  const broken = (entry: number, reason: string): SealResult => ({ intact: false, entry, reason });

  for (const [position, entry] of entries.entries()) {
    if (entry.seq !== position || entry.prev !== prev) {
      return broken(position, "it does not follow the entry before it");
    }
    const text = new TextEncoder().encode(fingerprintText(entry));
    if ((await sha256(text)) !== entry.hash) {
      return broken(position, "it was edited after it was sealed");
    }
    const content = await read(entry.file);
    if ((await sha256(content)) !== entry.sha256) {
      return broken(position, "the file it seals has changed");
    }
    files += 1;
    // A season file seals its own dot file, so follow that link too.
    if (entry.kind === "replay") {
      const { dots } = JSON.parse(new TextDecoder().decode(content)) as {
        dots: { file: string; sha256: string };
      };
      if ((await sha256(await read(dots.file))) !== dots.sha256) {
        return broken(position, "its forecast dots have changed");
      }
      files += 1;
    }
    prev = entry.hash;
  }
  return { intact: true, entries: entries.length, files };
}

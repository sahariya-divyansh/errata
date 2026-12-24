import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { checkSeal, type Entry } from "./ledger";

const folder = new URL("../../../record/", import.meta.url);
const read = async (name: string) => {
  const file = readFileSync(new URL(name, folder));
  return new Uint8Array(file).buffer;
};
const entries = readFileSync(new URL("ledger.jsonl", folder), "utf8")
  .split("\n")
  .filter(Boolean)
  .map((line) => JSON.parse(line) as Entry);

describe("the real record, checked the way a visitor's browser does it", () => {
  it("is intact", async () => {
    const result = await checkSeal(entries, read);
    expect(result).toMatchObject({ intact: true, entries: entries.length });
  });

  it("breaks if an entry is edited", async () => {
    const forged = entries.map((e, i) => (i === 0 ? { ...e, title: "Easier rules" } : e));
    expect(await checkSeal(forged, read)).toMatchObject({ intact: false, entry: 0 });
  });

  it("breaks if an entry is removed", async () => {
    expect(await checkSeal(entries.slice(1), read)).toMatchObject({ intact: false, entry: 0 });
  });

  it("breaks if a single forecast dot changes", async () => {
    const tampered = async (name: string) => {
      const content = await read(name);
      if (name.endsWith(".bin")) new Uint8Array(content)[1000]! ^= 1;
      return content;
    };
    expect(await checkSeal(entries, tampered)).toMatchObject({
      intact: false,
      reason: "its forecast dots have changed",
    });
  });
});

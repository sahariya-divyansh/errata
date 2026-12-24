import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { ask, SUGGESTIONS } from "./ask";
import { PLACE } from "./grids";
import { worstMiss, type Season } from "./record";

const folder = new URL("../../../record/", import.meta.url);
const season = JSON.parse(readFileSync(new URL("season-1.json", folder), "utf8")) as Season;
const raw = readFileSync(new URL(season.dots.file, folder));
const dots = new Int16Array(new Uint8Array(raw).buffer);
const worst = worstMiss(season, dots);

describe("asking the Mind", () => {
  it("admits when it is not learning enough", () => {
    expect(season.verdict.status).toBe("fail");
    expect(ask("Are you really learning?", season, worst).text).toMatch(/^Not enough yet/);
  });

  it("never claims to be a language model or AGI", () => {
    expect(ask("Are you AGI?", season, worst).text).toMatch(/^No/);
  });

  it("knows about a place by name", () => {
    const answer = ask("How do you do in Texas?", season, worst);
    expect(answer.grid).toBe("ERCO");
    expect(answer.text).toContain("Texas");
  });

  it("does not mistake a longer place name for a shorter one", () => {
    expect(ask("what about south carolina coast", season, worst).grid).toBe("SC");
  });

  it("has a real answer for every suggestion", () => {
    for (const question of SUGGESTIONS) {
      expect(ask(question, season, worst).text).not.toContain("I can only answer");
    }
  });

  it("says what it can do when it does not understand", () => {
    expect(ask("banana", season, worst).text).toContain("I can only answer from my record");
  });
});

describe("the season file", () => {
  it("has one dot triple per forecast slot", () => {
    expect(dots.length).toBe(season.grids.length * season.days * season.hours * 3);
  });

  it("has a place on the map for every grid", () => {
    for (const grid of season.grids) expect(PLACE[grid.id], grid.id).toBeDefined();
  });
});

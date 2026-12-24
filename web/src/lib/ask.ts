import { count, lessons, longDate, percent, plainTitle, type Season, type WorstMiss } from "./record";

/**
 * Answers a question from the sealed record.
 *
 * There is no language model here. Every sentence is filled in from the record, so the Mind
 * cannot say anything about itself that the numbers do not support.
 */

export interface Answer {
  text: string;
  /** What the brain should light up, if anything. */
  grid?: string;
  theory?: string;
}

export const SUGGESTIONS = [
  "Are you really learning?",
  "What was your worst mistake?",
  "What is your newest lesson?",
  "What would change your mind?",
] as const;

const has = (question: string, ...words: string[]) =>
  words.some((word) => new RegExp(`\\b${word}`, "i").test(question));

export function ask(question: string, season: Season, worst: WorstMiss): Answer {
  const newest = lessons(season).at(-1);
  const check = (index: number) => season.verdict.checks[index]!;

  const grid = season.grids
    .filter((g) => question.toLowerCase().includes(g.name.toLowerCase()))
    .sort((a, b) => b.name.length - a.name.length)[0];
  if (grid) {
    const better = grid.mind < grid.official;
    const lead = grid.twin - grid.mind;
    return {
      grid: grid.id,
      text:
        `In ${grid.name} I usually miss by ${percent(grid.mind)} of a normal hour. The official ` +
        `forecast misses by ${percent(grid.official)}, so I ${better ? "do better" : "do worse"}. ` +
        (Math.abs(lead) < 0.00005
          ? "My Twin does exactly as well as I do there."
          : `My Twin is ${lead > 0 ? "slightly behind" : "slightly ahead of"} me there.`),
    };
  }
  if (has(question, "agi", "alive", "conscious", "language model", "llm", "chatgpt", "claude", "real ai")) {
    return {
      text:
        season.writer === "search"
          ? "No. In Season 1 a plain search program wrote my theories. Season 2 gives me a small neural network, trained from nothing, that writes theories about electricity. That is all it can do."
          : "No. A small neural network writes my theories. It was built for me and trained from nothing, and it knows only electricity. A hidden exam decides which theories I keep.",
    };
  }
  if (has(question, "trust", "cheat", "fake", "edit", "proof", "prove", "honest", "sealed")) {
    return {
      text: "You do not have to trust me. My rules were sealed before the test, and every result is chained to the one before it. Open the record page and press “Check the seal”. Your own browser does the maths.",
    };
  }
  if (has(question, "change your mind", "convince", "disprove", "doubt")) {
    return newest
      ? { theory: newest.id, text: `Take “${plainTitle(newest)}”. What would change my mind: ${lower(newest.mind_changer)}` }
      : { text: "I have not earned a lesson yet, so there is nothing to talk me out of." };
  }
  if (has(question, "fail", "dead", "graveyard", "reject", "ideas")) {
    const example = season.failed.at(-1);
    return {
      text:
        `${season.failed.length} of my ${season.exams} ideas failed the hidden exam. ` +
        (example ? `The latest was “${example.title}”.` : ""),
    };
  }
  if (has(question, "worst", "mistake", "wrong", "miss", "biggest", "error")) {
    const side = worst.miss > 0 ? "low" : "high";
    return {
      grid: season.grids.find((g) => g.name === worst.grid)?.id,
      text: `My worst hour was in ${worst.grid} on ${longDate(worst.day)}, the hour ending ${worst.hour}:00. I was too ${side} by ${percent(Math.abs(worst.miss), 0)} of a normal hour's power. It may have been a faulty meter, but it still counts against me.`,
    };
  }
  if (has(question, "learn", "twin", "better", "improv", "smart", "win")) {
    const twin = check(0);
    const practice = season.writer === "search" ? "" : "This was practice, not evidence. In it: ";
    return {
      text: sentence(
        season.verdict.status === "pass"
          ? `${practice}yes, by the rules. I beat my Twin by ${percent(twin.value ?? 0)}.`
          : `${practice}not enough yet. I beat my frozen Twin by ${percent(twin.value ?? 0)}, and the rules ask for ${percent(season.protocol.min_gain_over_twin, 0)}. A standard method with no theories ${(check(1).value ?? 0) < 0 ? "still beats me" : "is behind me"}.`,
      ),
    };
  }
  if (has(question, "lesson", "theor", "believe", "know", "newest", "latest", "why")) {
    return newest
      ? {
          theory: newest.id,
          text: `My newest surviving lesson is “${plainTitle(newest)}”. ${newest.story} It cut my error by ${percent(newest.exam!.gain)} on weeks I had never seen.`,
        }
      : { text: "None of my ideas has passed the hidden exam yet." };
  }
  return {
    text: `I can only answer from my record: ${count(season.forecasts)} forecasts for ${season.grids.length} grids. Try asking about Texas, my worst mistake, or whether I am really learning.`,
  };
}

const lower = (text: string) => text.charAt(0).toLowerCase() + text.slice(1);

const sentence = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

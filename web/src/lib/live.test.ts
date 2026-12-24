import { describe, expect, it } from "vitest";
import { stage, type LiveSummary } from "./live";

const summary = {
  starts: "2026-12-28",
  weeks: 26,
  days: [{ day: "2026-12-24", issued_at: "", hours: 1, marks: { mind: 0.1 } }],
} as unknown as LiveSummary;

describe("how the live season describes itself", () => {
  it("is a rehearsal before day one, even when days are already marked", () => {
    expect(stage(summary, "2026-12-27")).toBe("Dress rehearsal");
  });

  it("refuses to judge early", () => {
    expect(stage(summary, "2026-12-28")).toBe("Day 1, too early to judge");
  });

  it("counts weeks once there is enough to go on", () => {
    const days = Array.from({ length: 14 }, (_, i) => ({
      day: `2027-01-${String(i + 1).padStart(2, "0")}`,
      issued_at: "",
      hours: 1,
      marks: { mind: 0.1 },
    }));
    expect(stage({ ...summary, days } as unknown as LiveSummary, "2027-01-15")).toBe("Week 3 of 26");
  });
});

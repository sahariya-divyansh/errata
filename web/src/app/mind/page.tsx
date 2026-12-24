import type { Metadata } from "next";
import { Suspense } from "react";
import { Inside } from "@/components/Inside";
import { loadPractice, loadSeason, loadWorstMiss } from "@/lib/record.server";

export const metadata: Metadata = {
  title: "Inside its head",
  description: "Every dot is one real forecast. Watch the Mind grow, or split it from its Twin.",
};

export default function MindPage() {
  const practice = loadPractice();
  const season = loadSeason();
  return (
    <Suspense>
      <Inside
        heads={[
          {
            id: "practice",
            label: "Practice",
            note: "Practice with the neural network. Not evidence.",
            folder: "/practice/",
            season: practice,
            worst: loadWorstMiss(practice, "practice"),
          },
          {
            id: "season-1",
            label: "Season 1",
            note: "The sealed test, without the network.",
            folder: "/record/",
            season,
            worst: loadWorstMiss(season),
          },
        ]}
      />
    </Suspense>
  );
}

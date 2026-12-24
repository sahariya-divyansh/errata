import type { Metadata } from "next";
import { Suspense } from "react";
import { Inside } from "@/components/Inside";
import { loadSeason, loadWorstMiss } from "@/lib/record.server";

export const metadata: Metadata = {
  title: "Inside its head",
  description: "Every dot is one real forecast. Watch the Mind grow, or split it from its Twin.",
};

export default function MindPage() {
  const season = loadSeason();
  return (
    <Suspense>
      <Inside season={season} worst={loadWorstMiss(season)} />
    </Suspense>
  );
}

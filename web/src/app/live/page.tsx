import type { Metadata } from "next";
import { LiveSeason } from "@/components/LiveSeason";
import { Nav } from "@/components/Nav";
import { loadSeason } from "@/lib/record.server";

export const metadata: Metadata = {
  title: "Live season",
  description: "Forecasts sealed before the hours they describe, and marked by what happened.",
};

export default function LivePage() {
  const names = Object.fromEntries(loadSeason().grids.map((g) => [g.id, g.name]));
  return (
    <>
      <Nav />
      <LiveSeason names={names} />
    </>
  );
}

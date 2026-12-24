"use client";

import { useState } from "react";
import { checkSeal, type Entry, type SealResult } from "@/lib/ledger";
import { openLive } from "@/lib/live";
import styles from "./SealCheck.module.css";

type State = SealResult | "idle" | "checking" | "unreachable";

export function SealCheck() {
  const [state, setState] = useState<State>("idle");

  const check = async () => {
    setState("checking");
    try {
      // GitHub holds the newest record. The copy inside this site can be a day behind.
      const { base } = await openLive().catch(() => ({ base: "/record/" }));
      const fetchFile = async (name: string) => {
        const response = await fetch(`${base}${name}`, { cache: "no-store" });
        if (!response.ok) throw new Error(name);
        return response.arrayBuffer();
      };
      const lines = new TextDecoder().decode(await fetchFile("ledger.jsonl")).split("\n").filter(Boolean);
      setState(await checkSeal(lines.map((line) => JSON.parse(line) as Entry), fetchFile));
    } catch {
      setState("unreachable");
    }
  };

  return (
    <div className={styles.seal}>
      <button type="button" className="button" onClick={check} disabled={state === "checking"}>
        {state === "checking" ? "Checking" : "Check the seal"}
      </button>
      <p role="status">{message(state)}</p>
    </div>
  );
}

function message(state: State): string {
  if (state === "idle") return "Your browser will download the record and redo the maths itself.";
  if (state === "checking") return "Downloading the record.";
  if (state === "unreachable") return "The record could not be downloaded. Check your connection and try again.";
  return state.intact
    ? `Intact. ${state.entries} entries and ${state.files} files match their fingerprints.`
    : `Broken at entry ${state.entry}: ${state.reason}. Do not trust this copy.`;
}

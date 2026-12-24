import type { Status } from "@/lib/record";
import styles from "./StatusMark.module.css";

const WORDS: Record<Status, string> = { pass: "Pass", fail: "Fail", unproven: "Not proven" };
const ICONS: Record<Status, string> = {
  pass: "M4 9.5 7.5 13 14 5.5",
  fail: "M5 5l8 8M13 5l-8 8",
  unproven: "M4 9h10",
};

export function StatusMark({ status }: { status: Status }) {
  return (
    <span className={`${styles.mark} ${styles[status]}`}>
      <svg viewBox="0 0 18 18" width="16" height="16" aria-hidden="true">
        <path d={ICONS[status]} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {WORDS[status]}
    </span>
  );
}

import type { School } from "@/lib/school";
import styles from "./SchoolChart.module.css";

/** Share of the network's theories that helped, one bar per round of practice. */
export function SchoolChart({ school }: { school: School }) {
  const tallest = Math.max(...school.rounds.map((r) => r.helped));
  return (
    <figure className={styles.figure}>
      <figcaption>Theories that turned out to help, by round of practice</figcaption>
      <ol className={styles.bars}>
        {school.rounds.map((round) => (
          <li key={round.round}>
            <span className={styles.value}>{Math.round(round.helped * 100)}%</span>
            <span className={styles.bar} style={{ height: `calc((100% - 3.6rem) * ${(round.helped / tallest).toFixed(4)})` }} />
            <span className={styles.name}>{round.round === 0 ? "Random" : `Round ${round.round}`}</span>
          </li>
        ))}
      </ol>
    </figure>
  );
}

import Link from "next/link";
import styles from "./Nav.module.css";

export function Nav() {
  return (
    <header className={styles.nav}>
      <Link href="/" className={styles.mark}>
        errata
      </Link>
      <nav aria-label="Main">
        <Link href="/live">Live</Link>
        <Link href="/#result">Result</Link>
        <Link href="/#how">How it works</Link>
        <Link href="/record">The record</Link>
      </nav>
      <Link href="/mind" className="button">
        Go inside its head
      </Link>
    </header>
  );
}

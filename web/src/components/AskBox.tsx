"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import styles from "./AskBox.module.css";

/** The question box under the creatures. The answer is given inside its head. */
export function AskBox({ suggestions }: { suggestions: readonly string[] }) {
  const router = useRouter();
  const [question, setQuestion] = useState("");
  const go = (text: string) => router.push(`/mind?ask=${encodeURIComponent(text)}`);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    go(question.trim() || suggestions[0]!);
  };
  return (
    <form className={styles.box} onSubmit={submit}>
      <div className={styles.chips}>
        {suggestions.slice(0, 3).map((text) => (
          <button key={text} type="button" onClick={() => go(text)}>
            {text}
          </button>
        ))}
      </div>
      <div className={styles.line}>
        <input
          aria-label="Ask the Mind a question"
          placeholder="Ask it why it was wrong"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          maxLength={200}
        />
        <button type="submit" aria-label="Ask">
          <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">
            <path d="M10 16V4m0 0L5 9m5-5 5 5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </div>
    </form>
  );
}

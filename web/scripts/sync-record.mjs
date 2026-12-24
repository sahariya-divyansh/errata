// Copies the sealed record into the site. The site never edits it, only shows it.
import { cp, rm } from "node:fs/promises";

const from = new URL("../../record/", import.meta.url);
const to = new URL("../public/record/", import.meta.url);

await rm(to, { recursive: true, force: true });
await cp(from, to, { recursive: true });
console.log("Record copied into public/record");

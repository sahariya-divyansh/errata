// Copies the sealed record, the practice season and the school report into the site.
// The site never edits them, only shows them.
import { cp, mkdir, readdir, rm } from "node:fs/promises";

const from = new URL("../../", import.meta.url);
const to = new URL("../public/", import.meta.url);

await rm(new URL("record/", to), { recursive: true, force: true });
await cp(new URL("record/", from), new URL("record/", to), { recursive: true });
await mkdir(new URL("school/", to), { recursive: true });
const networks = new URL("engine/src/errata/writers/networks/", from);
const newest = (await readdir(networks)).filter((name) => /^\d.*\.json$/.test(name)).sort().at(-1);
await cp(new URL(newest, networks), new URL("school/network.json", to));
await cp(new URL("exam.json", networks), new URL("school/exam.json", to));
await rm(new URL("practice/", to), { recursive: true, force: true });
await cp(new URL("practice/", from), new URL("practice/", to), { recursive: true });
console.log("Record and school report copied into public/");

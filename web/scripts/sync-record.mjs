// Copies the sealed record, the practice season and the school report into the site.
// The site never edits them, only shows them.
import { cp, mkdir, rm } from "node:fs/promises";

const from = new URL("../../", import.meta.url);
const to = new URL("../public/", import.meta.url);

await rm(new URL("record/", to), { recursive: true, force: true });
await cp(new URL("record/", from), new URL("record/", to), { recursive: true });
await mkdir(new URL("school/", to), { recursive: true });
for (const name of ["weights.json", "exam.json"]) {
  await cp(new URL(`engine/src/errata/writers/${name}`, from), new URL(`school/${name}`, to));
}
await rm(new URL("practice/", to), { recursive: true, force: true });
await cp(new URL("practice/", from), new URL("practice/", to), { recursive: true });
console.log("Record and school report copied into public/");

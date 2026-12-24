# Architecture

Two halves that share only files. The engine writes a sealed record; the website reads it.
Neither can reach into the other.

```
engine/  ->  record/  ->  web/
 Python      JSON, bin     static site
```

## Engine

| Module | Job |
|---|---|
| `eia930` | Download the pinned archive, check it, grid it, blank bad hours, choose grids |
| `panel` | The data type everyone shares: grids x days x hours |
| `weather` | Each morning's weather forecast, using only runs issued before the cut-off |
| `feed` | The last few days of demand and forecasts, from the live grid monitor |
| `atoms` | Every fact a theory may read. The only place demand is shifted back in time |
| `language` | Parse and evaluate theories against an allow-list |
| `theory` | What a theory is, and the four founding ones |
| `fitting` | Weighted ridge regression, all grids at once |
| `writers/` | `search` combines building blocks. `neural` is our own [network](the-writer.md). `model` asks Claude, under a hard spending cap |
| `training` | Teaches the network by letting it practise on the past |
| `exam` | Splits visible weeks from hidden ones and marks candidates |
| `contestants` | The weekly cycle: retire, learn, refit, forecast |
| `scoring`, `stats` | Ranges, CRPS, weekly tests, bootstrap |
| `replay` | Walks through history and runs contestants in parallel |
| `live` | Seals forecasts before they happen, marks them later, learns on Mondays |
| `verdict` | Applies the sealed rules |
| `ledger`, `export` | Seals results and prepares them for the site |

**Where look-ahead is prevented.** Demand reaches a theory only through `Atoms._past`, which
refuses a lag below one day. There is one door, and a test rattles it.

**Adding a data source.** Return a `Panel`. Nothing else needs to change.

**Adding a writer.** Implement `propose(briefing, count)`. A writer has no say in what is
kept, so a bad one can waste exams but cannot corrupt the result.

## Record

`ledger.jsonl` has one entry per line. An entry's `hash` is the SHA-256 of its other fields as
compact JSON with sorted keys, and `prev` is the hash of the entry before it. `season-1.json`
holds the result and the fingerprint of `season-1.dots.bin`, which has three signed 16-bit
misses per forecast (official, Twin, Mind) in grid, day, hour order.

## Website

A static export, so it can be hosted anywhere. `scripts/sync-record.mjs` copies the record in
before each build.

- **The brain** (`src/scene/anatomy.ts`) places 78,624 dots once on the CPU and then moves
  them only on the GPU. Each layout is a vertex attribute, and changing view blends between
  them.
- **Asking the Mind** (`src/lib/ask.ts`) uses no language model. Sentences are filled in from
  the record, so it cannot claim anything the numbers do not support.
- **The seal check** (`src/lib/ledger.ts`) is a second, independent implementation of the
  ledger rules. Its tests run against the real record.
- Reduced-motion settings are respected, and `/record` shows everything as plain tables.

# Errata

**A mind that grows by being wrong, beside a twin that is not allowed to.**

Many AI products say they learn from experience. Errata is a public test of that claim. It
forecasts where America's official electricity forecasts will be wrong, writes small theories
to explain its own mistakes, and runs next to an identical copy that may never write one. If
the first is not ahead of the second, it is not learning, whatever its chart looks like.

![The Mind and its frozen Twin on the landing page](docs/images/home.jpg)

## Season 1: not learning enough yet

A replay of 26 weeks of real history (15 June to 13 December 2026), 36 grids and 78,624
forecasts. The rules were [sealed and pushed](record/ledger.jsonl) before the run.

| Question | Answer | 95% range | Result |
|---|---|---|---|
| Does it beat the copy that cannot learn? | 0.3% better, needs 5% | 0.16% to 0.43% | Fail |
| Does it beat a standard method with no theories? | 1.3% worse | -2.02% to -0.68% | Fail |
| Does it matter that it sees its own mistakes? | 0.2% better | 0.07% to 0.34% | Pass |
| Does it beat the official forecast? | 12.7% better | 11.30% to 14.04% | Pass |
| Is the lead over the Twin growing? | +0.1%, then +0.5% | | Pass |
| Do lessons keep working? | 1 of 1, too few to judge | | Not proven |

No language model took part. Season 1's theories came from a search program, which makes this
the baseline a language model has to beat.

## See it think

Every dot is one real forecast. Seen from the side, the brain is a map: west is the forehead,
north is the crown. Orange dots are the worst misses.

![Inside the Mind](docs/images/mind.jpg)
![The Mind beside its Twin](docs/images/twins.jpg)

## How it works

```mermaid
flowchart LR
    EIA[Official demand<br>and forecasts] --> P[Panel<br>36 grids, hourly]
    P --> O[Official]
    P --> R[Standard method]
    P --> T[Twin]
    P --> M[Mind]
    P --> B[Blind writer]
    M -- its mistakes --> W[Theory writer]
    W --> X{Hidden exam}
    X -- passes --> M
    X -- fails --> G[Failed ideas]
    O & R & T & M & B --> V[Verdict by sealed rules]
    V --> L[(Hash-chained ledger)]
    L --> S[Website re-checks it<br>in your browser]
```

- **Theories are code, and safe to run.** A theory is one to six expressions in a
  [small language](docs/theory-language.md) that is parsed against an allow-list. There is no
  `eval`, and every value it can read was known that morning.
- **One difference at a time.** The Twin gets the same data and the same weekly refit. The
  only thing it lacks is new theories, so a gap can have only one cause.
- **A hidden exam.** A lesson is kept only if it helps on weeks its writer never saw, at a
  significance level that allows for every exam of the season.
- **Rules before results.** Settings were chosen on 2025 data. The [protocol](docs/protocol.md)
  was sealed before 2026 was run, and code applies the verdict.
- **A record you can check.** Each entry carries the fingerprint of the one before it. The
  website repeats the maths in your browser.

## Run it

You need [uv](https://docs.astral.sh/uv/) and Node 22.

```bash
make setup      # install both halves
make verify     # check the sealed record
make site       # open http://localhost:3000
make data       # download the public data (about 120 MB)
make practice   # try ideas on the 2025 window
make check      # everything CI runs
```

| Folder | What is in it |
|---|---|
| [`engine/`](engine) | Python: data, contestants, exam, statistics, ledger |
| [`web/`](web) | Next.js and three.js: a static site that reads the record |
| [`record/`](record) | The sealed results. Never edited by hand |
| [`docs/`](docs) | [Architecture](docs/architecture.md), [protocol](docs/protocol.md), [theory language](docs/theory-language.md), [decisions](docs/adr) |

## What this is not

It is not AGI, and it does not claim to be. Season 1 is a replay, not a live forecast: the
archive holds revised readings, and a replay can never be as convincing as a forecast sealed
before the event. Weather, which drives demand, is not an input yet. On the 2025 data even a
strong machine-learning model beat the Twin by only about 1% with the same inputs, so a 5% win
needs new information as well as a better writer.

## What comes next

Season 2 gives the Mind two things Season 1 lacked: weather and a language model. Both are
built and tested on made-up worlds, and neither has been run on real data yet.

```bash
cd engine
uv run errata weather                              # day-ahead weather, resumable
uv run errata practice --weather                   # does weather raise the ceiling?
uv run errata practice --weather --model-budget 10 # Claude writes, $10 at most
```

If practice looks promising, the rules are sealed again and the test runs on days that have
not happened yet. That needs a free [EIA API key](https://www.eia.gov/opendata/), because the
files that need no key arrive a day too late.

## Data

Hourly demand and day-ahead forecasts are from the US Energy Information Administration
(Form EIA-930, public domain), as
[archived by Catalyst Cooperative](https://zenodo.org/records/25447382). Quality rules follow
the [BA forecast scorecard](https://zenodo.org/records/22883589).

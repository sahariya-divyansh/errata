# Errata

**A mind that grows by being wrong, beside a twin that is not allowed to.**

Many AI products say they learn from experience. Errata is a public test of that claim. It
forecasts where America's official electricity forecasts will be wrong, writes small theories
to explain its own mistakes, and runs next to an identical copy that may never write one. If
the first is not ahead of the second, it is not learning, whatever its chart looks like.

![The Mind and its frozen Twin on the landing page](docs/images/home.jpg)

**See it live: [erratamind.vercel.app](https://erratamind.vercel.app)**

## Season 2 is live

Every morning the Mind and its Twin forecast the rest of the day for 36 US grids. The forecasts
are [sealed and published](record/live/forecasts) before the hours they describe, and marked the
next day. The season starts on 28 December 2026 and runs for 26 weeks. To pass, the Mind must
lead its Twin by 5%.

![Forecasts sealed on 24 December 2026](docs/images/live.jpg)

It has two things Season 1 lacked: the morning's weather forecast, and
[our own neural network](docs/the-writer.md). The network has about 200,000 numbers and was
trained from nothing on an ordinary CPU, at no cost. On six months it had never seen, its best
ideas helped more than twice as much as those of a plain search.

| Practice, average of three seeds | Lead over the Twin | Against a standard method |
|---|---|---|
| June to December 2025 | +1.6% | -2.7% |
| June to December 2026 | +3.6% | -0.2% |

Practice is not evidence: the settings were chosen on these windows. Every run is in
[`seeds.json`](practice/seeds.json).

## Season 1: not learning enough

A replay of 26 weeks of real history (15 June to 13 December 2026) and 78,624 forecasts. The
rules were [sealed and pushed](record/ledger.jsonl) before the run. A search program wrote the
theories, without weather.

| Question | Answer | 95% range | Result |
|---|---|---|---|
| Does it beat the copy that cannot learn? | 0.3% better, needs 5% | 0.16% to 0.43% | Fail |
| Does it beat a standard method with no theories? | 1.3% worse | -2.02% to -0.68% | Fail |
| Does it matter that it sees its own mistakes? | 0.2% better | 0.07% to 0.34% | Pass |
| Does it beat the official forecast? | 12.7% better | 11.30% to 14.04% | Pass |
| Is the lead over the Twin growing? | +0.1%, then +0.5% | | Pass |
| Do lessons keep working? | 1 of 1, too few to judge | | Not proven |

## See it think

Every dot is one real forecast. Seen from the side, the brain is a map: west is the forehead,
north is the crown. Orange dots are the worst misses.

![Inside the Mind after a practice season](docs/images/mind.jpg)
![The Mind beside its Twin](docs/images/twins.jpg)

## How it works

```mermaid
flowchart LR
    EIA[Official demand<br>and forecasts] --> P[Panel<br>36 grids, hourly]
    NWS[Weather forecast<br>issued overnight] --> P
    P --> O[Official]
    P --> R[Standard method]
    P --> T[Twin]
    P --> M[Mind]
    P --> B[Blind writer]
    M -- its mistakes --> W[Our neural network]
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
- **A hidden exam.** A lesson is kept only if it helps on weeks its writer never saw, always
  studying the past to predict what came after. Failed ideas are remembered.
- **Rules before results.** The [protocol](docs/protocol.md) is sealed before a season starts, and
  code applies the verdict.
- **A record you can check.** Each entry carries the fingerprint of the one before it. The
  website repeats the maths in your browser.

## Run it

You need [uv](https://docs.astral.sh/uv/) and Node 22.

```bash
git clone https://github.com/sahariya-divyansh/errata.git && cd errata
make setup      # install both halves
make verify     # check the sealed record
make site       # open http://localhost:3000
make data       # download the public grid data (about 120 MB)
make practice   # play a practice season
make live       # one morning of the live season
make check      # everything CI runs
```

| Folder | What is in it |
|---|---|
| [`engine/`](engine) | Python: data, contestants, exam, statistics, ledger |
| [`web/`](web) | Next.js and three.js: a static site that reads the record |
| [`record/`](record) | The sealed results and live forecasts. Never edited by hand |
| [`practice/`](practice) | Practice seasons, for looking at and never as evidence |
| [`docs/`](docs) | [Architecture](docs/architecture.md), [protocol](docs/protocol.md), [theory language](docs/theory-language.md), [the network](docs/the-writer.md), [decisions](docs/adr) |

## What this is not

It is not AGI, and it does not claim to be. The network knows 40 facts about electricity and
nothing else. In practice the Mind only ties a standard method that a careful analyst could write
in a day. What is unusual is that its learning is measured against a control, in public, with
forecasts nobody can change afterwards.

## Who else does this

The parts are not new. [Brier HQ](https://brierhq.ai) scores AI forecasters in public,
[Google's ERA](https://arxiv.org/abs/2605.16238) writes forecasting programs, and frozen copies
appear in [JockeyBench](https://arxiv.org/abs/2610.19589). We have not found another project that
runs a learner beside its frozen twin live and in public, but our search was not exhaustive.

## Data

Hourly demand and day-ahead forecasts are from the US Energy Information Administration
(Form EIA-930, public domain), as
[archived by Catalyst Cooperative](https://zenodo.org/records/25447382). Quality rules follow
the [BA forecast scorecard](https://zenodo.org/records/22883589). Live readings come from the
[EIA grid monitor](https://www.eia.gov/electricity/gridmonitor/). Weather forecasts are from the
US National Weather Service, public domain, as archived by the
[Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/mos/).

## License

[MIT](LICENSE)

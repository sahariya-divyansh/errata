# The test protocol

The rules live in [`protocol.py`](../engine/src/errata/protocol.py) as one frozen object.
Its fingerprint is sealed in the ledger before a season is run and printed in the result.

## Question

Does a system that writes new theories from its own mistakes forecast better than an identical
system that may not?

## Task

Every morning, for 36 US grids, predict how far actual demand will be from the operator's own
day-ahead forecast, for each hour from noon to midnight local time.

**What is known that morning:** the calendar, the operator's forecast for today, the weather
forecast issued overnight, and actual demand up to yesterday midnight. EIA-930 reports are due by
7 a.m. Eastern and contain exactly that. A [test](../engine/tests/test_fairness.py) rewrites the future and checks that no
theory's value for today moves.

**Which grids:** chosen by rule on 2024 data only: at least 1 GW of mean demand, 95% usable
hours, and a typical daily error between 0.5% and 15%.

## Contestants

| Name | New theories | Sees its mistakes | Purpose |
|---|---|---|---|
| Mind | Yes | Yes | The claim |
| Twin | No | | Separates learning from simply having fresher data |
| Blind writer | Yes | No | Separates learning from simply having more tries |
| Standard method | None | | What a careful analyst would build on day one, weather included |
| Official | None | | The operator's own forecast |

Everyone refits weekly on the same trailing year. Everyone's error range is made the same way,
from their own past misses. The Twin's refit matters: without it, fresh data would look like
learning.

## The hidden exam

One week in two is never shown to a theory writer. Each Monday up to 24 ideas are tried on
visible weeks, and the best six sit the exam. Up to three that pass are kept. An idea that fails
is left alone for twelve weeks. The blind writer's ideas go in untried, because
trying them would show it its mistakes.

The exam walks through the past year in six steps. At each step the models are fitted on what
came before and marked on the hidden weeks that came after, which is how a theory will be used.
An idea passes if adding it to the living theories lowers the error in a one-sided test that
gives each week one vote, at p < 0.05.

That is an ordinary pass mark, not a strict one, and some useless ideas will get through. This is
deliberate. A useless lesson costs little, because the weekly fit shrinks it, and it is dropped
when forecasts made without it have been better for eight weeks (t > 2). We first split a tiny
error budget over the whole season instead. Almost nothing passed, including ideas known to be
good. The thing that must not be fooled is the verdict, and the verdict compares sealed
forecasts with the Twin's. It does not depend on the pass mark.

## Score

CRPS, which judges a whole predicted range and rewards honesty about uncertainty. Losses are
divided by the official forecast's usual loss on that grid so that Texas does not drown out
Tampa. Ranges come from resampling whole weeks 10,000 times. All grids on one day share
weather and holidays, so a day counts once, not 36 times.

## Verdict

| Check | Pass | Fail |
|---|---|---|
| Mind against Twin | At least 5% better and range above zero | Top of the range below 3% |
| Mind against the others | Range above zero | Not better |
| Lead over time | Second half beats the first | Otherwise |
| Lessons after 30 days | At least 60% still help, five or more judged | Below 50% |

"It is learning" needs every check to pass. One fail is a fail.

## Is the test itself any good?

Four checks run in CI on made-up worlds where the truth is known:

- With a planted pattern, the Mind finds it and wins by more than 10%.
- With nothing to learn, it does not win.
- Two identical Twins agree to the last digit.
- The Mind and Twin are identical until the first lesson passes.

Two flaws were found this way and fixed before the rules were sealed. The first exam treated days
as independent and raised false alarms 10.8% of the time at a promised 5%. The second studied the
whole year at once, so it judged last winter with what it had learned this summer, and theories
about heat and cold failed unfairly.

## Two seasons

| | Season 1 | Season 2 |
|---|---|---|
| Kind | Replay of June to December 2026 | Live from 28 December 2026, 26 weeks |
| Theory writer | A search program | [Our own network](the-writer.md) |
| Weather | No | Yes |
| Hidden weeks | One in three | One in two |
| Exam | Whole year at once | Walking forward |

Season 1's rules and result are sealed in the record. The code that produced it is at commit
`d0bbd2f`.

## Live forecasts

Each morning a job marks earlier forecasts, learns if it is Monday, and seals the day. An hour is
sealed only if it has not started on that grid's own clock. Until the first lesson passes, Mind
and Twin are the same forecaster, so days before 28 December are a rehearsal.

## Known limits

- **The repository moved.** Errata was published inside another repository until 25 December 2026.
  The first four entries of the ledger were pushed there. Everything from the start of Season 2
  is pushed here.
- **Readings get revised.** Live days are marked with the first complete reading and never
  re-marked.
- **One country, one kind of data.**
- **The exam weeks are reused** within a season. Writers learn only pass or fail, but with
  six sittings a week at p < 0.05 some lessons will be luck. A new season should use new weeks.
- **Luck matters.** The same practice season played with three seeds gave leads from 0.8% to 2.4%
  on 2025 and from 3.2% to 3.8% on 2026. The live season is a single run.

# The test protocol

The rules live in [`protocol.py`](../engine/src/errata/protocol.py) as one frozen object.
Its fingerprint is sealed in the ledger before a season is run and printed in the result.

## Question

Does a system that writes new theories from its own mistakes forecast better than an identical
system that may not?

## Task

Every morning, for 36 US grids, predict how far actual demand will be from the operator's own
day-ahead forecast, for each hour from noon to midnight local time.

**What is known that morning:** the calendar, the operator's forecast for today, and actual
demand up to yesterday midnight. EIA-930 reports are due by 7 a.m. Eastern and contain exactly
that. A [test](../engine/tests/test_fairness.py) rewrites the future and checks that no
theory's value for today moves.

**Which grids:** chosen by rule on 2024 data only: at least 1 GW of mean demand, 95% usable
hours, and a typical daily error between 0.5% and 15%.

## Contestants

| Name | New theories | Sees its mistakes | Purpose |
|---|---|---|---|
| Mind | Yes | Yes | The claim |
| Twin | No | | Separates learning from simply having fresher data |
| Blind writer | Yes | No | Separates learning from simply having more tries |
| Standard method | None | | What a careful analyst would build on day one |
| Official | None | | The operator's own forecast |

Everyone refits weekly on the same trailing year. Everyone's error range is made the same way,
from their own past misses. The Twin's refit matters: without it, fresh data would look like
learning.

## The hidden exam

One week in three is never shown to a theory writer. Each round, up to eight ideas are
screened on visible weeks and at most two sit the exam. The blind writer's ideas go in
unscreened, because screening would show it its mistakes. An idea passes if adding it to the
current theories lowers the error on hidden weeks in a one-sided test that gives each week one
vote. The false-lesson budget for the whole season is 10%, split evenly over all 52 possible
exams, so each must reach p < 0.0019.

A theory is dropped when forecasts made without it have been better for eight weeks (t > 2).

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

An early version of the exam treated days as independent and raised false alarms 10.8% of the
time at a promised 5%. That was found by a test, and fixed, before the rules were sealed.

## Known limits

- **Replay, not live.** The archive holds readings as later revised.
- **One season, one country, one kind of data.**
- **The exam weeks are reused** within a season. Writers learn only pass or fail, and the
  error budget covers every sitting, but a new season should use new weeks.
- **The 2026 window is spent.** It has been looked at once and cannot confirm anything again.
  A season with a language model has to be judged on days that have not happened yet, which
  also rules out the model remembering them.

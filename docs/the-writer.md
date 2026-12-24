# The theory writer

Season 2's theories come from our own neural network. It was trained from random numbers on an
ordinary CPU, in minutes, at no cost. No outside model, text or label was used.

## What it is

A gated recurrent network with about 200,000 numbers and two outputs:

- **The writer** spells a theory token by token in the [theory language](theory-language.md).
  At each step only tokens that can still lead to a valid theory are on offer, so everything it
  writes runs.
- **The judge** guesses how much a finished theory will help, before it is tried.

It sees 160 numbers: how strongly each of 40 facts lines up with what the Mind still gets wrong
in the afternoon, the evening and at night, and which facts the living theories already use.

## How it taught itself

One exercise:

1. Stand at a random day in the past, with random grids and random living theories.
2. Summarise what those theories cannot explain, using study weeks only.
3. Write about 50 theories.
4. Turn the page. Measure how much each helped in the eight weeks that followed, and in weeks
   that were hidden.
5. Make theories that beat their rivals more likely, and correct the judge.

Round 0 writes at random. From round 1 it practises mostly on its own ideas. Rewarding what
helped *later* is the point: plenty of theories look good on the weeks they were found in.

The blind writer uses the same network with the view of the mistakes covered, and it practised
that way too, so the comparison is fair.

## Is it any better than chance?

`errata compare` sets up situations in months after the schooling ended and lets four writers
answer them. Results are in
[`exam.json`](../engine/src/errata/writers/exam.json).

## Train it yourself

```bash
cd engine
uv sync --all-groups --extra train
uv run errata data && uv run errata weather        # the weather takes about 40 minutes
uv run errata train --until 2025-06-09 --out /tmp/network.npz
uv run errata compare --start 2025-06-09 --network /tmp/network.npz
```

Running it needs only NumPy ([`neural.py`](../engine/src/errata/writers/neural.py)). JAX is
used for training alone ([`training.py`](../engine/src/errata/training.py)).

## Limits

- It knows 40 facts and five operations. It cannot invent a new kind of fact.
- Its gains are measured one theory at a time. In a full season, theories overlap and gains do
  not add up.
- It keeps the same weights all season. The Mind learns by collecting theories, not by
  retraining the network.

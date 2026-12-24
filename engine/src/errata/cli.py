"""Command line entry point."""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

# One thread per process: contestants already run in parallel, and more threads slow them down.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import typer
from rich.console import Console
from rich.table import Table

from errata import eia930, export, feed
from errata import weather as sky
from errata.atoms import Atoms
from errata.ledger import Ledger, LedgerError, canonical_json
from errata.live import Season, today_in_america
from errata.panel import Panel
from errata.protocol import PROTOCOLS
from errata.replay import Replay, WriterChoice, make_writer, replay
from errata.verdict import judge
from errata.weather import Weather
from errata.writers.neural import WEIGHTS, Network

app = typer.Typer(
    no_args_is_help=True, add_completion=False, help=__doc__, pretty_exceptions_enable=False
)
console = Console()

CACHE = Path(".cache")
RECORD = Path("../record")
HISTORY = Path("history")

PanelPath = Annotated[Path, typer.Option(help="Where the prepared data lives.")]
RecordPath = Annotated[Path, typer.Option(help="The public record folder.")]


@app.command()
def data(panel: PanelPath = CACHE / "panel.npz", archives: Path = CACHE / "eia930") -> None:
    """Download the official grid data, check it, and prepare it."""
    whole = eia930.to_panel(eia930.read_archives(eia930.fetch(archives)))
    chosen = whole.select(eia930.choose_streams(whole))
    chosen.save(panel)
    console.print(f"{len(chosen.streams)} grids, {chosen.first_day} to {chosen.last_day}")


@app.command()
def weather(panel: PanelPath = CACHE / "panel.npz", folder: Path = CACHE / "weather") -> None:
    """Download each morning's weather forecast for every grid. Safe to interrupt."""
    world = Panel.load(panel)
    try:
        found = sky.collect(world.streams, world.first_day, world.last_day, folder)
    except sky.BusyError as error:
        console.print(f"[yellow]Stopped:[/] {error}. Run this again later to carry on.")
        raise typer.Exit(1) from error
    found.save(CACHE / "weather.npz")
    console.print(f"Weather for {len(world.streams)} grids saved")


@app.command()
def train(
    until: Annotated[datetime, typer.Option(help="The writer may study days before this one.")],
    out: Annotated[Path, typer.Option(help="Where to put the finished network.")] = WEIGHTS,
    panel: PanelPath = CACHE / "panel.npz",
    rounds: int = 6,
    exercises: int = 2000,
) -> None:
    """Teach the theory writer from nothing. Needs the `train` extra and about 20 minutes."""
    from errata.training import PracticeGround
    from errata.training import train as school

    world, p = Panel.load(panel), PROTOCOLS["development"]
    atoms = Atoms(world, p.reference_days, p.first_hour, Weather.load(CACHE / "weather.npz"))
    last = min((until.date() - world.first_day).days, world.days)
    begun = time.monotonic()
    network, reports = school(
        PracticeGround(atoms, p, last), rounds=rounds, exercises=exercises, log=console.print
    )
    network.save(out)
    school_report = {
        "studied_until": world.day_at(last - 1).isoformat(),
        "numbers": network.size,
        "minutes": round((time.monotonic() - begun) / 60, 1),
        "rounds": [asdict(r) for r in reports],
    }
    out.with_suffix(".json").write_text(json.dumps(school_report, indent=1) + "\n")
    console.print(f"{network.size:,} numbers learned from nothing, saved to {out}")


@app.command()
def compare(
    start: Annotated[datetime, typer.Option(help="The day this network's schooling ended.")],
    network: Annotated[Path, typer.Option(help="The network to examine.")] = WEIGHTS,
    out: Annotated[Path | None, typer.Option(help="Also save the result as JSON.")] = None,
    panel: PanelPath = CACHE / "panel.npz",
    days: int = 182,
) -> None:
    """Does the network write better theories than chance or search, on days it never saw?"""
    from errata.training import PracticeGround
    from errata.training import compare as contest

    world, p = Panel.load(panel), PROTOCOLS["development"]
    atoms = Atoms(world, p.reference_days, p.first_hour, Weather.load(CACHE / "weather.npz"))
    first = world.index_of(start.date())
    ground = PracticeGround(atoms, p, min(first + days, world.days))
    result = contest(ground, Network.load(network), start=first)
    for name, (gain, error) in result.items():
        console.print(f"{name:22s} {gain:+.3f}% ± {error:.3f}")
    if out:
        content = {
            "schooling_ended": start.date().isoformat(),
            "examined_until": world.day_at(ground.until - 1).isoformat(),
            "writers": {k: [round(g, 4), round(e, 4)] for k, (g, e) in result.items()},
        }
        out.write_text(json.dumps(content, indent=1) + "\n")


@app.command()
def practice(
    panel: PanelPath = CACHE / "panel.npz",
    use_weather: Annotated[
        bool, typer.Option("--weather", help="Let theories see weather.")
    ] = False,
    writer: Annotated[
        str, typer.Option(help="Who writes theories: search, network, or model (Claude).")
    ] = "search",
    budget: Annotated[float, typer.Option(help="Most to spend on the model writer, USD.")] = 0.0,
) -> None:
    """Run the development window. Use this to try ideas; it is never evidence."""
    forecast = Weather.load(CACHE / "weather.npz") if use_weather else None
    result = replay(
        Panel.load(panel),
        PROTOCOLS["development"],
        weather=forecast,
        choice=_choice(writer),
        budget=budget,
    )
    _show(result)


@app.command()
def confirm(
    title: Annotated[str, typer.Option(help="Name of this season.")],
    panel: PanelPath = CACHE / "panel.npz",
    record: RecordPath = RECORD,
) -> None:
    """Run the real test and seal the result. Can only be done once per season."""
    ledger = Ledger(record)
    protocol = PROTOCOLS["confirmation"]
    if not any(e.kind == "protocol" and protocol.digest() in e.file for e in ledger.entries()):
        raise typer.BadParameter("seal these rules first with `errata lock`")
    result = replay(Panel.load(panel), protocol)
    slug = title.lower().replace(" ", "-")
    summary = export.season(result, title=title, writer="search")
    points = export.dots(result)
    summary["dots"] = {
        "file": f"{slug}.dots.bin",
        "sha256": hashlib.sha256(points).hexdigest(),
        "unit": export.DOT_UNIT,
        "fields": export.DOT_FIELDS,
    }
    entry = ledger.seal("replay", f"{title}: result", f"{slug}.json", canonical_json(summary))
    (record / f"{slug}.dots.bin").write_bytes(points)
    _show(result)
    console.print(f"Sealed as entry {entry.seq}: {entry.hash[:16]}")


@app.command()
def lock(record: RecordPath = RECORD) -> None:
    """Seal the rules of the test before running it."""
    protocol = PROTOCOLS["confirmation"]
    content = canonical_json(protocol.model_dump(mode="json"))
    entry = Ledger(record).seal(
        "protocol", "Rules of the test", f"protocol-{protocol.digest()}.json", content
    )
    console.print(f"Rules {protocol.digest()} sealed at {entry.sealed_at}")


@app.command()
def bundle(history: Path = HISTORY) -> None:
    """Pack the prepared data into the small file the live season starts from."""
    panel, weather = Panel.load(CACHE / "panel.npz"), Weather.load(CACHE / "weather.npz")
    panel.save(history / "panel.npz")
    weather.save(history / "weather.npz")
    size = sum(f.stat().st_size for f in history.glob("*.npz")) / 1e6
    console.print(f"{panel.first_day} to {panel.last_day}, {size:.1f} MB")


@app.command()
def live(record: RecordPath = RECORD, history: Path = HISTORY) -> None:
    """One morning of the live season: mark the past, learn on Mondays, seal today."""
    now = datetime.now(UTC)
    today = today_in_america(now)
    season = Season.open(Ledger(record), PROTOCOLS["live"])
    panel = feed.extend(Panel.load(history / "panel.npz"), today)
    weather = sky.extend(
        Weather.load(history / "weather.npz"), panel.streams, today, CACHE / "recent"
    )
    for entry in season.resolve(panel, now):
        console.print(f"Marked: {entry.title}")
    p = season.state.protocol
    writer = make_writer("network", Atoms(panel, p.reference_days, p.first_hour, weather), p)
    for entry in season.learn(panel, weather, writer):
        console.print(f"Studied: {entry.title}")
    sealed = season.issue(panel, weather, datetime.now(UTC))
    console.print(f"Sealed: {sealed.title}" if sealed else "Nothing left to forecast today")
    season.save()
    summary = json.dumps(season.summary(), indent=1) + "\n"
    (record / "live" / "summary.json").write_text(summary, encoding="utf-8")


@app.command()
def verify(record: RecordPath = RECORD) -> None:
    """Check that nobody has edited the record."""
    try:
        count = Ledger(record).verify()
    except LedgerError as error:
        console.print(f"[red]Broken:[/] {error}")
        raise typer.Exit(1) from error
    console.print(
        f"[green]Intact.[/] {count} entries checked {datetime.now(UTC):%Y-%m-%d %H:%M} UTC"
    )


@app.command()
def rules() -> None:
    """Print the rules of the real test."""
    console.print_json(json.dumps(PROTOCOLS["confirmation"].model_dump(mode="json")))


def _choice(name: str) -> WriterChoice:
    match name:
        case "search" | "network" | "model":
            return name
    raise typer.BadParameter("choose search, network or model")


def _show(result: Replay) -> None:
    verdict = judge(result)
    table = Table(title=f"{result.protocol.name}: {verdict.headline}")
    for column in ("Question", "Answer", "95% range", "Result"):
        table.add_column(column)
    colours = {"pass": "green", "fail": "red", "unproven": "yellow"}
    for check in verdict.checks:
        band = "" if check.low is None else f"{check.low:+.2%} to {check.high:+.2%}"
        colour = colours[check.status]
        table.add_row(check.question, check.answer, band, f"[{colour}]{check.status}[/]")
    console.print(table)
    console.print(f"This run could reliably notice a gain of {verdict.detectable:.2%} or more.")


if __name__ == "__main__":
    app()

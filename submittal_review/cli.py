"""Command line: fetch data, run evaluations."""

import asyncio
from pathlib import Path
from typing import Annotated

import typer

from submittal_review.config import Settings, settings

app = typer.Typer(no_args_is_help=True, add_completion=False, help=__doc__)
fetch_app = typer.Typer(no_args_is_help=True, help="Download public documents.")
eval_app = typer.Typer(no_args_is_help=True, help="Measure a setup.")
app.add_typer(fetch_app, name="fetch")
app.add_typer(eval_app, name="eval")

Setup = Annotated[str, typer.Option(help="single, graph, graph-no-critic, graph-small-checker or graph-drawings")]
Local = Annotated[bool, typer.Option("--local", help="Use the Claude Code signed in on this computer, not an API key")]
Parallel = Annotated[int, typer.Option(help="Cases at the same time")]
Repeat = Annotated[int, typer.Option(help="Times to run every case")]
Tag = Annotated[str, typer.Option(help="Name for this run. The same name continues it")]
Only = Annotated[str, typer.Option(help="Only cases whose id contains this")]


@fetch_app.command("practice")
def fetch_practice() -> None:
    """The practice set: project manuals and data sheets, from their publishers."""
    from submittal_review.evals import practice

    problems = practice.fetch(settings().cache_dir)
    for problem in problems:
        typer.echo(f"Could not get {problem}", err=True)
    raise typer.Exit(1 if problems else 0)


@fetch_app.command("benchmark")
def fetch_benchmark() -> None:
    """AEC-Bench submittal cases, about 200 MB."""
    from submittal_review.evals import benchmark

    benchmark.fetch(settings().cache_dir)
    typer.echo(f"{len(benchmark.cases(settings().cache_dir))} cases ready")


@eval_app.command("practice")
def eval_practice(setup: Setup = "graph", repeat: Repeat = 1, parallel: Parallel = 2, tag: Tag = "latest",
                  only: Only = "", local: Local = False) -> None:  # fmt: skip
    """Score a setup on the practice set. Tune on this one."""
    from submittal_review.evals import practice

    _evaluate("practice", practice.load(settings().cache_dir), setup, repeat, parallel, tag, only, local)


@eval_app.command("benchmark")
def eval_benchmark(setup: Setup = "graph", repeat: Repeat = 1, parallel: Parallel = 2, tag: Tag = "latest",
                   only: Only = "", level: str = "all", local: Local = False) -> None:  # fmt: skip
    """Score a setup on AEC-Bench. Never tune on this one."""
    from submittal_review.evals import benchmark

    _evaluate("benchmark", benchmark.cases(settings().cache_dir, level), setup, repeat, parallel, tag, only, local)


@app.command()
def serve(port: int = 8000, host: str = "127.0.0.1", local: Local = False) -> None:
    """Start the review app. There is no login, so keep it on this computer unless something in front of it has one."""
    import uvicorn

    from submittal_review.api.app import create_app

    chosen = settings().use_claude_cli() if local else settings()
    uvicorn.run(create_app(chosen), host=host, port=port, timeout_graceful_shutdown=5)


@app.command()
def gate(
    record: Annotated[bool, typer.Option("--record", help="Ask the models again and keep their answers")] = False,
    accept: Annotated[bool, typer.Option("--accept", help="Make this score the new one to beat")] = False,
    project: Annotated[str, typer.Option(help="Only this made-up project: library or distribution-center")] = "",
    local: Local = False,
) -> None:
    """Replay the recorded cases. Fails when a change makes the reviews worse."""
    from submittal_review.evals import gate as gates

    chosen = settings().use_claude_cli() if local else settings()
    if project and project not in gates.PROJECTS:
        raise typer.BadParameter(f"There is no project called {project}. Choose from: {', '.join(gates.PROJECTS)}.")
    found = []
    for name in [project] if project else gates.PROJECTS:
        folder = gates.PROJECTS[name]
        card, results = asyncio.run(gates.run(chosen, record=record, folder=folder))
        typer.echo(name)
        for r in results:
            typer.echo(f"  {r.case_id:22} {r.error or r.outcome}")
        typer.echo(card.model_dump_json(indent=1))
        if accept and not card.errors:
            gates.save_baseline(card, folder)
        found += gates.problems(card, results, folder)
    for problem in found:
        typer.echo(f"BLOCKED: {problem}", err=True)
    raise typer.Exit(1 if found else 0)


@app.command()
def demo(out: Path = Path("web/dist-demo/demo")) -> None:
    """Save the recorded reviews as files for the demo site. Asks no model. docs/DEMO.md has the other steps."""
    import tempfile

    from submittal_review.demo import build

    with tempfile.TemporaryDirectory() as folder:
        build(out, settings().model_copy(update={"data_dir": Path(folder), "database_url": ""}))
    typer.echo(f"Wrote {out}")


def _evaluate(name, cases, setup, repeat, parallel, tag, only, local) -> None:
    from submittal_review.evals.run import run_set, table

    cases = [c for c in cases if only in c.id]
    if not cases:
        raise typer.BadParameter("No cases. Has the set been fetched?")
    chosen = settings().use_claude_cli() if local else settings()
    folder = Path("runs") / f"{name}-{setup}-{tag}"
    results = asyncio.run(run_set(cases, _runner(setup, chosen), folder, repeats=repeat, parallel=parallel,
                                  say=typer.echo))  # fmt: skip
    typer.echo(f"\n{name}, {setup}, {len(cases)} cases\n{table(cases, results)}\nSaved in {folder}")


def _runner(setup: str, chosen: Settings):
    if setup == "single":
        from submittal_review.evals import single_agent

        _, _, rest = chosen.model_mid.partition(":")
        model, _, _ = rest.partition("/")
        return lambda case, repeat: single_agent.run(case, model, "medium", repeat=repeat)
    from submittal_review.evals import graph_runner

    if setup not in graph_runner.SETUPS:
        raise typer.BadParameter(f"Unknown setup {setup!r}. Use single, {', '.join(graph_runner.SETUPS)}")
    return graph_runner.runner(setup, chosen)


if __name__ == "__main__":
    app()

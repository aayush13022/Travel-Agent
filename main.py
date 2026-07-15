"""TravelAgent CLI — plan trips via Orchestrator (Phase 11).

Examples::

    python main.py "Plan a 5-day trip to Japan. Tokyo + Kyoto. $3,000 budget."
    python main.py "..." --json
    python main.py --run-id <uuid>
    python main.py info
"""

from __future__ import annotations

import asyncio
import sys

import typer

from src.api.factory import get_orchestrator, get_store
from src.config import settings
from src.formatter.itinerary_formatter import format_run_json, format_run_markdown
from src.storage.run_store import RunNotFoundError

app = typer.Typer(
    help="AI Travel Planner — multi-agent itinerary system.",
    add_completion=False,
    no_args_is_help=True,
)


def _rewrite_argv_for_default_plan() -> None:
    """Allow ``python main.py "<request>"`` without an explicit ``plan`` subcommand."""
    if len(sys.argv) < 2:
        return
    first = sys.argv[1]
    known = {"info", "plan", "show", "--help", "-h"}
    if first in known:
        return
    if first == "--run-id":
        sys.argv.insert(1, "show")
        return
    if first.startswith("-"):
        return
    # Bare prompt string → plan <prompt> ...
    sys.argv.insert(1, "plan")


@app.command("info")
def info() -> None:
    """Print resolved configuration (no secrets)."""
    settings.ensure_data_dirs()
    typer.echo("TravelAgent")
    typer.echo(f"  root:               {settings.root_dir}")
    typer.echo(f"  data_dir:           {settings.data_dir}")
    typer.echo(f"  chroma_dir:         {settings.chroma_dir}")
    typer.echo(f"  knowledge_dir:      {settings.knowledge_dir}")
    typer.echo(f"  artifacts_dir:      {settings.artifacts_dir}")
    typer.echo(f"  runs_db:            {settings.runs_db}")
    typer.echo(f"  trips_db:           {settings.trips_db}")
    typer.echo(f"  model_orchestrator: {settings.groq_model_orchestrator}")
    typer.echo(f"  model_fast:         {settings.groq_model_fast}")
    typer.echo(f"  max_retries:        {settings.groq_max_retries}")
    typer.echo(f"  timeout_seconds:    {settings.groq_timeout_seconds}")
    typer.echo(f"  groq_api_key_set:   {bool(settings.groq_api_key)}")
    typer.echo(f"  top_k:              {settings.top_k}")
    typer.echo(f"  chunk_size:         {settings.chunk_size}")
    typer.echo(f"  max_revisions:      {settings.max_revisions}")


@app.command("plan")
def plan_cmd(
    request: str = typer.Argument(..., help="Natural-language trip request."),
    as_json: bool = typer.Option(False, "--json", help="Print JSON instead of Markdown."),
) -> None:
    """Run the orchestrator and print the itinerary."""
    text = request.strip()
    if not text:
        typer.secho("Request must not be empty.", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)
    _plan_and_print(text, as_json=as_json)


@app.command("show")
def show_cmd(
    run_id: str = typer.Option(..., "--run-id", help="Persisted run id to fetch."),
    as_json: bool = typer.Option(False, "--json", help="Print JSON instead of Markdown."),
) -> None:
    """Fetch and print an existing persisted run."""
    _print_existing_run(run_id, as_json=as_json)


def _plan_and_print(request: str, *, as_json: bool) -> None:
    typer.echo("Planning trip… (this may take a minute)", err=True)
    orch = get_orchestrator()
    try:
        run = asyncio.run(orch.plan(request))
    except Exception as exc:
        typer.secho(f"Planning failed: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"run_id={run.run_id} status={run.status.value}", err=True)
    _emit_run(run, as_json=as_json)


def _print_existing_run(run_id: str, *, as_json: bool) -> None:
    store = get_store()
    try:
        run = store.get(run_id)
    except RunNotFoundError:
        typer.secho(f"Run not found: {run_id}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    typer.echo(f"run_id={run.run_id} status={run.status.value}", err=True)
    if run.final_itinerary is None and run.draft_itinerary is None:
        import json

        typer.echo(json.dumps(run.model_dump(mode="json"), indent=2))
        return
    _emit_run(run, as_json=as_json)


def _emit_run(run, *, as_json: bool) -> None:
    try:
        if as_json:
            typer.echo(format_run_json(run))
        else:
            typer.echo(format_run_markdown(run))
    except ValueError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc


def run() -> None:
    _rewrite_argv_for_default_plan()
    app()


if __name__ == "__main__":
    run()

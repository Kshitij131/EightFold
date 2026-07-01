#!/usr/bin/env python3
"""
EightFold Candidate Pipeline — main entry point.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.traceback import install

from pipeline.__version__ import __version__

# ------------------------------------------------------------------------------
# Logging & Console Setup
# ------------------------------------------------------------------------------
logger = logging.getLogger("eightfold")


def setup_logging(args: argparse.Namespace) -> None:
    """Map CLI flags to logging levels."""
    if getattr(args, "quiet", False):
        level = logging.ERROR
    elif getattr(args, "verbose", False):
        level = logging.DEBUG
    else:
        level = logging.INFO

    logging.basicConfig(
        level=level, format="%(message)s", handlers=[logging.StreamHandler(sys.stderr)]
    )

    if getattr(args, "verbose", False):
        install(show_locals=True)


class RichHelpFormatter(argparse.HelpFormatter):
    """Custom help formatter for a beautiful CLI."""

    def format_help(self) -> str:
        return """
[bold magenta]══════════════════════════════════════════════════════════[/bold magenta]
 [bold white]EightFold Candidate Profile Pipeline[/bold white]
 [dim]Deterministic Candidate Transformer[/dim]
[bold magenta]══════════════════════════════════════════════════════════[/bold magenta]

[bold cyan]Usage[/bold cyan]
  python main.py --csv <path> [OPTIONS]

[bold cyan]Required Inputs[/bold cyan]
  --csv      Path to recruiter CSV file (Primary Source)

[bold cyan]Optional Inputs[/bold cyan]
  --resume   Path to candidate resume PDF
  --github   GitHub username
  --notes    Path to recruiter notes TXT
  --config   Path to custom projection config JSON
  --output   Path to write the final output JSON

[bold cyan]CLI UX Options[/bold cyan]
  --show-summary    Display the execution summary table
  --show-output     Preview the generated JSON output
  --show-provenance Display data provenance 
  --show-metrics    Display performance metrics
  --verbose         Enable debug logging and rich tracebacks
  --quiet           Suppress all output except errors
  --no-color        Disable rich terminal colors
  --version         Show project version
  --help            Show this help message

[bold cyan]Environment Variables[/bold cyan]
  GEMINI_API_KEY    Required for LLM-based parsing (resume/notes)

[bold cyan]Quick Start / Examples[/bold cyan]
  1. Minimum viable pipeline:
     [dim]python main.py --csv ./data/sample_candidate.csv --notes ./data/sample_notes.txt[/dim]
  
  2. Full pipeline with custom schema:
     [dim]python main.py --csv ./data/sample_candidate.csv --resume ./data/sample_resume.pdf \\
       --github johndoe --config ./configs/custom_schema.json --show-summary[/dim]
"""


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser(formatter_class=RichHelpFormatter, add_help=False)

    # Inputs
    parser.add_argument("--csv")
    parser.add_argument("--resume")
    parser.add_argument("--github")
    parser.add_argument("--notes")
    parser.add_argument("--config")
    parser.add_argument("--output")

    # UX Options
    parser.add_argument("--show-summary", action="store_true")
    parser.add_argument("--show-output", action="store_true")
    parser.add_argument("--show-provenance", action="store_true")
    parser.add_argument("--show-metrics", action="store_true")

    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--no-color", action="store_true")
    parser.add_argument("--version", action="store_true")
    parser.add_argument("--help", action="store_true")

    return parser


def print_banner(console: Console):
    console.print(
        Panel.fit(
            "[bold magenta]══════════════════════════════════════════════════════════[/bold magenta]\n"
            " [bold white]EightFold Candidate Profile Pipeline[/bold white]\n"
            " [dim]Deterministic Candidate Transformer[/dim]\n"
            "[bold magenta]══════════════════════════════════════════════════════════[/bold magenta]",
            border_style="magenta",
        )
    )


def _load_config(config_path: str | None, console: Console) -> dict[str, Any]:
    """Load projection config from file, or return the default config."""
    default_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "configs",
        "default_schema.json",
    )

    path = config_path or default_path

    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        if config_path:
            logger.warning(f"Config file not found: {path}. Using default.")
        try:
            with open(default_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            # Hardcoded fallback default
            return {
                "fields": [
                    {"path": "candidate_id", "type": "string", "required": True},
                    {"path": "full_name", "type": "string", "required": True},
                    {"path": "emails", "type": "string[]"},
                    {"path": "phones", "type": "string[]"},
                    {"path": "location", "type": "object"},
                    {"path": "links", "type": "object"},
                    {"path": "headline", "type": "string"},
                    {"path": "years_experience", "type": "number"},
                    {"path": "skills", "type": "object[]"},
                    {"path": "experience", "type": "object[]"},
                    {"path": "education", "type": "object[]"},
                ],
                "include_confidence": True,
                "include_provenance": True,
                "on_missing": "null",
            }
    except json.JSONDecodeError as e:
        console.print(
            Panel(
                f"[red]Error: Invalid JSON in config file: {e}[/red]",
                title="Config Error",
            )
        )
        sys.exit(1)


def execute_pipeline(
    args: argparse.Namespace, console: Console
) -> tuple[dict[str, Any], dict[str, float]]:
    """Execute the full pipeline sequentially and return (output_dict, metrics_dict)."""
    # Lazy imports for speed
    from pipeline.extract.csv_extractor import CsvExtractor
    from pipeline.ingest.csv_loader import CsvLoader
    from pipeline.merge.merger import merge_sources
    from pipeline.project.config_validator import ConfigValidationError
    from pipeline.project.projector import project
    from pipeline.validate.output_validator import (
        validate_canonical,
        validate_projected,
    )

    metrics: dict[str, float] = {}
    sources_succeeded: list[str] = []
    sources_failed: list[dict] = []
    pipeline_warnings: list[str] = []

    source_outputs: dict[str, Any] = {}
    source_records: dict[str, dict] = {}

    total_start = time.time()

    def log_step(name: str):
        if not args.quiet:
            console.print(f" [green]✓[/green] {name}")

    def track_time(name: str, start_time: float):
        metrics[name] = time.time() - start_time

    # 1. CSV Source
    if args.csv:
        t0 = time.time()
        csv_loader = CsvLoader()
        csv_raw = csv_loader.load(path=args.csv)

        if csv_raw.success:
            csv_extractor = CsvExtractor()
            csv_extracted = csv_extractor.extract(csv_raw)

            if csv_extracted.success:
                sources_succeeded.append("csv")
                source_records["csv"] = csv_extracted.data
                source_outputs["csv"] = csv_extracted.data
            else:
                sources_failed.append({"source": "csv", "error": csv_extracted.error})
                source_outputs["csv"] = csv_extracted.to_dict()
            pipeline_warnings.extend(csv_extracted.warnings)
        else:
            sources_failed.append({"source": "csv", "error": csv_raw.error})
            source_outputs["csv"] = csv_raw.to_dict()
            pipeline_warnings.extend(csv_raw.warnings)
        track_time("CSV Load", t0)
        log_step("Loading CSV")
    else:
        source_outputs["csv"] = {"source": "csv", "status": "not_provided"}

    # 2. Resume PDF Source
    if args.resume:
        t0 = time.time()
        try:
            from pipeline.extract.pdf_extractor import PdfExtractor
            from pipeline.ingest.pdf_loader import PdfLoader

            pdf_loader = PdfLoader()
            pdf_raw = pdf_loader.load(path=args.resume)

            if pdf_raw.success:
                pdf_extractor = PdfExtractor()
                pdf_extracted = pdf_extractor.extract(pdf_raw)

                if pdf_extracted.success:
                    sources_succeeded.append("resume")
                    source_records["resume"] = pdf_extracted.data
                    source_outputs["resume"] = pdf_extracted.data
                else:
                    sources_failed.append(
                        {"source": "resume", "error": pdf_extracted.error}
                    )
                    source_outputs["resume"] = pdf_extracted.to_dict()
                pipeline_warnings.extend(pdf_extracted.warnings)
            else:
                sources_failed.append({"source": "resume", "error": pdf_raw.error})
                source_outputs["resume"] = pdf_raw.to_dict()
                pipeline_warnings.extend(pdf_raw.warnings)
        except ImportError as e:
            sources_failed.append(
                {"source": "resume", "error": f"Missing dependency: {e}"}
            )
            source_outputs["resume"] = {
                "source": "resume",
                "status": "failed",
                "error": str(e),
            }
        track_time("Resume Parse", t0)
        log_step("Parsing Resume")
    else:
        source_outputs["resume"] = {"source": "resume", "status": "not_provided"}

    # 3. GitHub Source
    if args.github:
        t0 = time.time()
        try:
            from pipeline.extract.github_extractor import GithubExtractor
            from pipeline.ingest.github_loader import GithubLoader

            gh_loader = GithubLoader()
            gh_raw = gh_loader.load(username=args.github)

            if gh_raw.success:
                gh_extractor = GithubExtractor()
                gh_extracted = gh_extractor.extract(gh_raw)

                if gh_extracted.success:
                    sources_succeeded.append("github")
                    source_records["github"] = gh_extracted.data
                    source_outputs["github"] = gh_extracted.data
                else:
                    sources_failed.append(
                        {"source": "github", "error": gh_extracted.error}
                    )
                    source_outputs["github"] = gh_extracted.to_dict()
                pipeline_warnings.extend(gh_extracted.warnings)
            else:
                sources_failed.append({"source": "github", "error": gh_raw.error})
                source_outputs["github"] = gh_raw.to_dict()
                pipeline_warnings.extend(gh_raw.warnings)
        except ImportError as e:
            sources_failed.append(
                {"source": "github", "error": f"Missing dependency: {e}"}
            )
            source_outputs["github"] = {
                "source": "github",
                "status": "failed",
                "error": str(e),
            }
        track_time("GitHub Fetch", t0)
        log_step("Fetching GitHub")
    else:
        source_outputs["github"] = {"source": "github", "status": "not_provided"}

    # 4. Recruiter Notes Source
    if args.notes:
        t0 = time.time()
        try:
            from pipeline.extract.notes_extractor import NotesExtractor
            from pipeline.ingest.notes_loader import NotesLoader

            notes_loader = NotesLoader()
            notes_raw = notes_loader.load(path=args.notes)

            if notes_raw.success:
                notes_extractor = NotesExtractor()
                notes_extracted = notes_extractor.extract(notes_raw)

                if notes_extracted.success:
                    sources_succeeded.append("recruiter_notes")
                    source_records["recruiter_notes"] = notes_extracted.data
                    source_outputs["notes"] = notes_extracted.data
                else:
                    sources_failed.append(
                        {"source": "notes", "error": notes_extracted.error}
                    )
                    source_outputs["notes"] = notes_extracted.to_dict()
                pipeline_warnings.extend(notes_extracted.warnings)
            else:
                sources_failed.append({"source": "notes", "error": notes_raw.error})
                source_outputs["notes"] = notes_raw.to_dict()
                pipeline_warnings.extend(notes_raw.warnings)
        except ImportError as e:
            sources_failed.append(
                {"source": "notes", "error": f"Missing dependency: {e}"}
            )
            source_outputs["notes"] = {
                "source": "notes",
                "status": "failed",
                "error": str(e),
            }
        track_time("Notes Parse", t0)
        log_step("Parsing Recruiter Notes")
    else:
        source_outputs["notes"] = {"source": "notes", "status": "not_provided"}

    # 5. Merge
    t0 = time.time()
    merged = merge_sources(source_records)
    canonical_warnings = validate_canonical(merged)
    pipeline_warnings.extend(canonical_warnings)
    track_time("Merge", t0)
    log_step("Merging Sources")

    # 6. Project
    t0 = time.time()
    config = _load_config(args.config, console)
    config_path = args.config or "default"

    try:
        projected = project(merged, config)
    except ConfigValidationError as e:
        projected = {"error": str(e)}
        pipeline_warnings.append(f"Projection failed: {e}")
    except Exception as e:
        projected = {"error": str(e)}
        pipeline_warnings.append(f"Projection error: {e}")

    # Validate projected
    if "error" not in projected:
        proj_warnings = validate_projected(projected, config)
        pipeline_warnings.extend(proj_warnings)

    track_time("Projection", t0)
    log_step("Projecting Schema")

    # 7. Assemble final output
    total_elapsed = time.time() - total_start
    metrics["Total Execution Time"] = total_elapsed

    final_output = {
        "csv": source_outputs.get("csv"),
        "resume": source_outputs.get("resume"),
        "github": source_outputs.get("github"),
        "notes": source_outputs.get("notes"),
        "merged": merged,
        "projected": projected,
        "pipeline_meta": {
            "sources_succeeded": sources_succeeded,
            "sources_failed": sources_failed,
            "total_sources_provided": sum(
                1 for x in [args.csv, args.resume, args.github, args.notes] if x
            ),
            "config_used": config_path,
            "warnings": pipeline_warnings,
            "elapsed_seconds": round(total_elapsed, 3),
        },
    }

    log_step("Validation")

    return final_output, metrics


def render_warnings(warnings: list[str], console: Console):
    if not warnings:
        return
    text = "\n".join(f"• {w}" for w in warnings)
    console.print(
        Panel(text, title="⚠ WARNINGS", border_style="yellow", style="yellow")
    )


def render_summary(output: dict, console: Console, output_path: str):
    meta = output.get("pipeline_meta", {})

    table = Table(
        title="Pipeline Summary",
        show_header=True,
        header_style="bold magenta",
        expand=True,
    )
    table.add_column("Metric", style="dim", width=25)
    table.add_column("Value")

    table.add_row("Execution Time", f"{meta.get('elapsed_seconds', 0)} sec")

    succeeded = meta.get("sources_succeeded", [])
    table.add_row(
        "Sources Loaded", ", ".join(succeeded).title() if succeeded else "None"
    )

    failed = meta.get("sources_failed", [])
    if failed:
        failed_str = ", ".join(
            f"{f['source']} ({f.get('error', 'Unknown error')})" for f in failed
        )
        table.add_row("Sources Failed", f"[red]{failed_str}[/red]")
    else:
        table.add_row("Sources Failed", "[green]None[/green]")

    warnings = meta.get("warnings", [])
    table.add_row("Warnings", str(len(warnings)))
    table.add_row("Output File", output_path if output_path else "stdout")

    merged = output.get("merged", {})
    table.add_row(
        "Overall Confidence", str(round(merged.get("overall_confidence", 0), 2))
    )
    table.add_row("Candidate ID", merged.get("candidate_id", "Unknown"))
    table.add_row("Projection", meta.get("config_used", "default"))

    console.print("\n")
    console.print(table)


def render_metrics(metrics: dict[str, float], console: Console):
    table = Table(
        title="Performance Metrics",
        show_header=True,
        header_style="bold blue",
        expand=True,
    )
    table.add_column("Stage", style="dim", width=25)
    table.add_column("Time (sec)")

    for stage, t in metrics.items():
        if stage != "Total Execution Time":
            table.add_row(stage, f"{t:.3f}")

    table.add_section()
    table.add_row(
        "[bold]Total Execution Time[/bold]",
        f"[bold]{metrics.get('Total Execution Time', 0):.3f}[/bold]",
    )

    console.print("\n")
    console.print(table)


def main():
    """CLI entry point."""
    parser = build_parser()

    # Check if user just wants help or version
    if len(sys.argv) == 1 or "--help" in sys.argv:
        console_color = Console()
        console_color.print(parser.format_help())
        sys.exit(0)

    args = parser.parse_args()

    # Configure styling based on args
    console_kwargs = {"stderr": True}
    if getattr(args, "no_color", False):
        console_kwargs["color_system"] = None

    console = Console(**console_kwargs)

    setup_logging(args)

    if getattr(args, "version", False):
        console.print(f"EightFold Pipeline v{__version__}")
        sys.exit(0)

    # Validate Inputs
    if not args.csv:
        console.print(
            Panel(
                "[red]Error: The --csv source is required.[/red]", title="Missing Input"
            )
        )
        sys.exit(1)

    if not any([args.resume, args.github, args.notes]):
        console.print(
            Panel(
                "[red]Error: At least one unstructured source must be provided (--resume, --github, or --notes).[/red]",
                title="Missing Input",
            )
        )
        sys.exit(1)

    if not args.quiet:
        print_banner(console)

    try:
        # Execute
        output, metrics = execute_pipeline(args, console)

        # Display Pretty Warnings
        if not args.quiet:
            render_warnings(
                output.get("pipeline_meta", {}).get("warnings", []), console
            )

        # Handle Output Writing
        output_json = json.dumps(output, indent=2, ensure_ascii=False, default=str)
        output_path = getattr(args, "output", None)

        if output_path:
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(output_json)

            if not args.quiet:
                console.print(f"\n[green]✓ Pipeline completed successfully[/green]")
                console.print(f"Output written to: [bold]{output_path}[/bold]")
        else:
            # If no output file provided, write to stdout (plain)
            print(output_json)

        # Display Optional Flags
        if args.show_summary and not args.quiet:
            render_summary(output, console, output_path or "stdout")

        if args.show_metrics and not args.quiet:
            render_metrics(metrics, console)

        if args.show_provenance and not args.quiet:
            prov = output.get("merged", {}).get("provenance", [])
            if prov:
                prov_str = json.dumps(prov, indent=2)
                console.print(
                    Panel(
                        Syntax(
                            prov_str,
                            "json",
                            theme="monokai",
                            background_color="default",
                        ),
                        title="Provenance",
                    )
                )

        if args.show_output and not args.quiet:
            console.print(
                Panel(
                    Syntax(
                        output_json, "json", theme="monokai", background_color="default"
                    ),
                    title="Generated Output JSON",
                )
            )

    except Exception as e:
        if args.verbose:
            console.print_exception(show_locals=True)
        else:
            console.print(
                Panel(
                    f"[red]{str(e)}[/red]\n\n[dim]Run with --verbose for detailed traceback.[/dim]",
                    title="❌ Pipeline Execution Failed",
                    border_style="red",
                )
            )
        sys.exit(1)


if __name__ == "__main__":
    main()

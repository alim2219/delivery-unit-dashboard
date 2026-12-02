"""Command line entry point.

Examples:
    uv run python -m delivery_unit.pipeline refresh
    uv run python -m delivery_unit.pipeline refresh --metric rtt
    uv run python -m delivery_unit.pipeline analyse
    uv run python -m delivery_unit.pipeline summary
"""

from __future__ import annotations

import argparse
import logging
import sys

from pandera.errors import SchemaError, SchemaErrors

from delivery_unit.pipeline.fetch import FetchError


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and run the requested pipeline command."""
    parser = argparse.ArgumentParser(prog="python -m delivery_unit.pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    refresh_cmd = sub.add_parser("refresh", help="download, validate, analyse and save data")
    refresh_cmd.add_argument("--metric", action="append", help="limit to one metric (repeatable)")
    sub.add_parser("analyse", help="re-run analysis on existing processed data")
    sub.add_parser("summary", help="print a Markdown table of target statuses")
    args = parser.parse_args(argv)
    if args.command == "summary":
        print(summary_markdown())
        return 0

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        if args.command == "refresh":
            from delivery_unit.pipeline.run import refresh

            summary = refresh(args.metric)
            for metric_id, info in summary.items():
                print(f"{metric_id}: {info['rows']} rows, data to {info['data_to']}")
        else:
            from delivery_unit.pipeline.analyse import reanalyse

            reanalyse()
            print("Analysis rewritten.")
    except (SchemaError, SchemaErrors) as error:
        print(f"VALIDATION FAILED - nothing was written.\n{error}", file=sys.stderr)
        return 1
    except FetchError as error:
        print(f"DOWNLOAD FAILED - nothing was written.\n{error}", file=sys.stderr)
        return 2
    except ValueError as error:
        print(f"PARSING OR RECONCILIATION FAILED - nothing was written.\n{error}", file=sys.stderr)
        return 3
    return 0


def summary_markdown() -> str:
    """Return the current target statuses as a Markdown table (used in the CI job summary)."""
    import pandas as pd

    from delivery_unit.config import processed_dir

    status = pd.read_parquet(processed_dir() / "status.parquet")
    lines = [
        "## Delivery Unit dashboard: target status",
        "",
        "| Target | Status | Finding |",
        "|---|---|---|",
    ]
    lines += [f"| {r.target_id} | {r.status} | {r.headline} |" for r in status.itertuples()]
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())

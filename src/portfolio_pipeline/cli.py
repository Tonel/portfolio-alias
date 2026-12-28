from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import Settings
from .database import PortfolioDatabase
from .logging_db import RunLogger
from .pipeline import PipelineError, PortfolioPipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="portfolio-atlas",
        description="Incrementally ingest the technical-articles portfolio.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("init", help="Create or validate the SQLite databases")
    sync = subparsers.add_parser("sync", help="Discover and process portfolio articles")
    sync.add_argument(
        "--discover-only",
        action="store_true",
        help=(
            "Import portfolio rows and Git added_at values without fetching articles "
            "or calling OpenAI"
        ),
    )
    sync.add_argument("--limit", type=int, help="Process only the first N portfolio entries")
    sync.add_argument(
        "--reprocess",
        action="store_true",
        help="Re-fetch and re-extract metadata for already-processed articles",
    )
    sync.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop scheduling articles after the first processing failure",
    )
    medium = subparsers.add_parser(
        "import-medium-dates",
        help="Import original publication dates for matching dev.to articles",
    )
    medium.add_argument(
        "--file",
        type=Path,
        help="Medium WXR export path (defaults to MEDIUM_EXPORT_XML)",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    settings = Settings.from_environment()
    database = PortfolioDatabase(settings.portfolio_database)
    logger = RunLogger(settings.log_database)
    if args.command == "init":
        logger.info(
            "database_initialized",
            f"Portfolio database ready: {settings.portfolio_database}",
        )
        logger.info(
            "log_database_initialized",
            f"Operational log database ready: {settings.log_database}",
        )
        return
    pipeline = PortfolioPipeline(settings, database, logger)
    if args.command == "import-medium-dates":
        pipeline.import_medium_dates(args.file)
        return
    if args.limit is not None and args.limit < 1:
        print("--limit must be a positive integer", file=sys.stderr)
        raise SystemExit(2)
    try:
        pipeline.sync(
            discover_only=args.discover_only,
            limit=args.limit,
            reprocess=args.reprocess,
            fail_fast=args.fail_fast,
        )
    except (PipelineError, ValueError, OSError) as exc:
        logger.error("sync_failed", str(exc))
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()

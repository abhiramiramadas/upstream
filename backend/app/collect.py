"""Run a collection from the command line.

    python -m app.collect                 # every enabled source
    python -m app.collect hackernews rss  # just these
"""
import logging
import sys
from sqlmodel import Session
from .database import create_db_and_tables, engine
from .pipeline import run_collection


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    create_db_and_tables()
    with Session(engine) as session:
        runs = run_collection(session, argv or None)
        failed = 0
        for run in runs:
            session.refresh(run)
            status = f"error: {run.error}" if run.error else f"{run.fetched} fetched, {run.new_items} new"
            print(f"{run.source:<11} {status}")
            failed += bool(run.error)
    return 1 if failed == len(runs) and runs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

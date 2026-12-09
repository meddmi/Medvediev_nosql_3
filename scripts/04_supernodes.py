"""Supernodes. Runs queries/part4_supernodes.cypher and prints each result as a table."""
from pathlib import Path

from report import section
from run_cypher import run_file

QUERY_FILE = Path(__file__).resolve().parent.parent / "queries" / "part4_supernodes.cypher"


def main() -> dict:
    section("Supernodes", "Looking at supernodes in the graph")
    return run_file(QUERY_FILE)


if __name__ == "__main__":
    main()

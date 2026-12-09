"""Load data. Runs queries/part2_load.cypher and prints each result as a table."""
from pathlib import Path

from report import section
from run_cypher import run_file

QUERY_FILE = Path(__file__).resolve().parent.parent / "queries" / "part2_load.cypher"


def main() -> dict:
    section("Load Data", "Loading data into Neo4j from CSV files")
    return run_file(QUERY_FILE)


if __name__ == "__main__":
    main()

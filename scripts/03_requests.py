"""Queries. Runs queries/part3_requests.cypher and prints each result as a table."""
from pathlib import Path

from report import section
from run_cypher import run_file

QUERY_FILE = Path(__file__).resolve().parent.parent / "queries" / "part3_requests.cypher"


def main() -> dict:
    section("Request Data", "Making requests of different difficulties to Neo4j")
    return run_file(QUERY_FILE)


if __name__ == "__main__":
    main()

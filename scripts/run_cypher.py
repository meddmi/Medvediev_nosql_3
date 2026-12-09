"""Run a .cypher file against Neo4j, statement by statement, printing results as tables.

Connection settings come from the environment, defaulting to docker-compose.yml:
NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, NEO4J_DATABASE.
"""
import os
import re
import time
from pathlib import Path

from neo4j import GraphDatabase

from report import show_profile, show_query, show_rows, show_summary

URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
USER = os.getenv("NEO4J_USER", "neo4j")
PASSWORD = os.getenv("NEO4J_PASSWORD", "password123")
DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")


_DECORATION = re.compile(r"^[\s=\-*#_~]*$")


def split_statements(text: str, with_meta: bool = False):
    """Split Cypher text on ';', ignoring comments and quoted strings.

    Quote-aware so that e.g. 'file:///x.csv' is not mistaken for a // comment.
    Metadata (with_meta=True returns [(title, description, statement)]):
      title       - from a `// @title ...` comment before the statement, else None
      description - the `//` comment line directly above the statement (no blank line
                    between), else "". Separator lines like `// ----` are ignored.
    """
    statements, buf = [], []
    title = None
    comment, comment_end = "", -1       # last plain comment line and where it ended
    started, desc, stmt_title = False, "", None
    i, n, quote = 0, len(text), None

    def flush():
        nonlocal started, desc, stmt_title
        stmt = "".join(buf).strip()
        buf.clear()
        if stmt:
            statements.append((stmt_title, desc, stmt))
        started, desc, stmt_title = False, "", None

    while i < n:
        ch = text[i]
        if not started and not quote and not ch.isspace() and ch != ";" \
                and not text.startswith(("//", "/*"), i):
            started = True
            # comment counts only if at most one newline separates it from the statement
            adjacent = comment_end >= 0 and text.count("\n", comment_end, i) <= 1
            desc = comment if adjacent else ""
            stmt_title, title, comment, comment_end = title, None, "", -1
        if quote:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                buf.append(text[i + 1])
                i += 1
            elif ch == quote:
                quote = None
        elif ch in ("'", '"', "`"):
            quote = ch
            buf.append(ch)
        elif text.startswith("//", i):
            end = text.find("\n", i)
            end = n if end == -1 else end
            body = text[i + 2:end].strip()
            m = re.match(r"@title\s+(.+)", body)
            if m:
                title = m.group(1).strip()
            elif not started and not _DECORATION.match(body):
                comment, comment_end = body, end
            i = end
            continue
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue
        elif ch == ";":
            flush()
        else:
            buf.append(ch)
        i += 1
    flush()
    return statements if with_meta else [stmt for _, _, stmt in statements]


def run_file(path, verbose: bool = True) -> dict:
    """Run every statement in `path`; return {statement: [row dicts]}.

    Give a statement a heading with a `// @title Query 2. ...` line right before it.
    """
    text = Path(path).read_text(encoding="utf-8")
    statements = split_statements(text, with_meta=True)
    results = {}
    with GraphDatabase.driver(URI, auth=(USER, PASSWORD)) as driver:
        driver.verify_connectivity()
        for n, (title, description, stmt) in enumerate(statements, 1):
            if verbose:
                show_query(n, title or f"Statement {n}/{len(statements)}", description)
            t0 = time.perf_counter()
            records, summary, _ = driver.execute_query(stmt, database_=DATABASE)
            elapsed = time.perf_counter() - t0
            rows = [r.data() for r in records]
            results[stmt] = rows
            if verbose:
                if rows:
                    show_rows(rows, elapsed)
                elif not (summary.plan and not summary.profile):  # EXPLAIN runs nothing, so no summary
                    c = summary.counters
                    show_summary({
                        "nodes +": c.nodes_created, "rels +": c.relationships_created,
                        "props set": c.properties_set, "constraints +": c.constraints_added,
                        "indexes +": c.indexes_added,
                    }, elapsed)
                if summary.profile:
                    show_profile(summary, profiled=True)
                elif summary.plan:
                    show_profile(summary, profiled=False)
    return results

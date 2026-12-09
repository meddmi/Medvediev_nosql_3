"""Rich-based console output: boxed query header, timing line, per-type coloured table."""
from rich import box
from rich.align import Align
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

console = Console()

MAX_ROWS = 10

TYPE_STYLES = {
    bool: "bold magenta",
    int: "aquamarine3",
    float: "dodger_blue1",
    str: "khaki1",
    list: "orange3",
    dict: "orange3",
}
NULL_STYLE = "dim italic"


def section(title: str, subtitle: str = "") -> None:
    """Print a section heading."""
    body = Text(title, style="bold")
    if subtitle:
        body.append("\n" + subtitle, style="grey62")
    console.print()
    console.print(Panel(body, box=box.ROUNDED, border_style="dodger_blue2", padding=(0, 1), expand=False))


def _style_for(value) -> str:
    if value is None:
        return NULL_STYLE
    for tp, style in TYPE_STYLES.items():
        if isinstance(value, tp):
            return style
    return "default"


def _cell(value) -> Text:
    if value is None:
        return Text("null", style=NULL_STYLE)
    if isinstance(value, float):
        text = f"{value:.4f}".rstrip("0").rstrip(".")
    else:
        text = str(value)
    return Text(text, style=_style_for(value))


def show_query(index: int, title: str, description: str = "") -> None:
    """Compact boxed header: '#n title' and, if the statement had a comment, a dim description line."""
    body = Text(f"#{index} {title}", style="bold")
    if description:
        body.append("\n" + description, style="grey62")
    console.print()
    console.print(Panel(body, box=box.ROUNDED, border_style="dodger_blue2", padding=(0, 1), expand=False))


def show_rows(rows: list[dict], elapsed: float, limit: int = MAX_ROWS) -> None:
    """Row count + timing line, then the table (first `limit` rows)."""
    n = len(rows)
    count = Text(f"{n} row{'s' if n != 1 else ''}, {elapsed:.2f}s", style="bold")
    if not rows:
        console.print(count, justify="center")
        return

    cols = list(rows[0].keys())
    table = Table(box=box.SQUARE, border_style="grey62", header_style="bold",
                  padding=(0, 1), show_edge=True, pad_edge=True)
    for c in cols:
        numeric = all(isinstance(r.get(c), (int, float)) and not isinstance(r.get(c), bool)
                      for r in rows[:limit])
        table.add_column(c, justify="right" if numeric else "left", overflow="fold")
    for r in rows[:limit]:
        table.add_row(*(_cell(r.get(c)) for c in cols))
    width = console.measure(table).maximum
    console.print(Align.center(count, width=width), width=width)
    console.print(table)
    if n > limit:
        console.print(Text(f"… {n - limit} more rows", style="aquamarine3"))


def show_summary(counters: dict, elapsed: float) -> None:
    """For statements that return no rows (DDL / LOAD CSV): show what changed."""
    parts = [f"{k} {v}" for k, v in counters.items() if v]
    msg = ", ".join(parts) if parts else "no changes"
    console.print(Text(f"OK, {elapsed:.2f}s", style="bold"), justify="center")
    console.print(Text(msg, style="grey62"), justify="center")


# ---------------------------------------------------------------------------
# PROFILE / EXPLAIN summary
# ---------------------------------------------------------------------------

QUERY_TYPES = {"r": "READ_ONLY", "rw": "READ_WRITE", "w": "WRITE_ONLY", "s": "SCHEMA_WRITE"}


def _sum_db_hits(node: dict) -> int:
    return node.get("dbHits", 0) + sum(_sum_db_hits(c) for c in node.get("children") or [])


def show_profile(summary, profiled: bool = True) -> None:
    """One-row table for a PROFILE / EXPLAIN: plan, statement type, planner, runtime, time, db hits, rows, memory."""
    plan = summary.profile if profiled else summary.plan
    args = plan.get("args") or {}

    data = {
        "Plan": "PROFILE" if profiled else "EXPLAIN",
        "Statement": QUERY_TYPES.get(summary.query_type, summary.query_type or ""),
        "Version": args.get("planner-version", ""),
        "Planner": args.get("planner", ""),
        "Runtime": args.get("runtime", ""),
    }
    if profiled:
        data["Time"] = (summary.result_available_after or 0) + (summary.result_consumed_after or 0)
        data["DbHits"] = _sum_db_hits(plan)
        data["Rows"] = plan.get("rows", 0)
        data["Memory (Bytes)"] = args.get("GlobalMemory", 0)

    table = Table(box=box.SQUARE, border_style="grey62", header_style="bold", padding=(0, 1))
    for col, value in data.items():
        table.add_column(col, justify="right" if isinstance(value, int) else "left", no_wrap=True)
    table.add_row(*(_cell(v) for v in data.values()))

    if console.measure(table, options=console.options.update(width=10_000)).maximum > console.width:
        # narrow terminal: switch to a vertical key / value layout
        table = Table(box=box.SQUARE, border_style="grey62", show_header=False, padding=(0, 1))
        table.add_column(style="bold")
        table.add_column(justify="right")
        for col, value in data.items():
            table.add_row(col, _cell(value))
    console.print(table)

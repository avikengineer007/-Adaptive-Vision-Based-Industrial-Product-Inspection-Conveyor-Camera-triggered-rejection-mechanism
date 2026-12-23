"""Rich terminal dashboard and shift report generator."""

import numpy as np
from rich.console import Console
from rich.table import Table
from storage import InspectionStorage


def print_shift_report(storage: InspectionStorage, limit: int = 100) -> dict:
    """Render a shift summary table from SQLite inspection records."""
    rows = storage.fetch_recent(limit=limit)
    total = len(rows)
    rejects = sum(1 for r in rows if r["verdict"] == "REJECT")
    passes = total - rejects
    latencies = [r["latency_ms"] for r in rows] or [0.0]
    p95_ms = float(np.percentile(latencies, 95))

    table = Table(title="Inspection Shift Report")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="magenta")
    table.add_row("Total Inspected", str(total))
    table.add_row("PASS", str(passes))
    table.add_row("REJECT", str(rejects))
    table.add_row("Reject Rate", f"{(rejects / total * 100.0) if total else 0.0:.1f}%")
    table.add_row("p95 Latency", f"{p95_ms:.2f} ms")

    Console().print(table)
    return {"total": total, "pass": passes, "reject": rejects, "p95_ms": p95_ms}

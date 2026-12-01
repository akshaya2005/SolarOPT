"""Tiny CSV + Markdown table writer shared by the eN_*.py experiment scripts.

No `tabulate` dependency (it isn't in requirements.txt) -- the Markdown
writer is a hand-rolled pipe table.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

RESULTS_DIR = Path(__file__).resolve().parent / "results"


def _to_markdown(df: pd.DataFrame) -> str:
    headers = [str(c) for c in df.columns]
    rows = [[str(v) for v in row] for row in df.itertuples(index=False, name=None)]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines) + "\n"


def write_table(df: pd.DataFrame, name: str, results_dir: Path = RESULTS_DIR) -> None:
    """Writes results_dir/{name}.csv and results_dir/{name}.md, and prints the table."""
    results_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(results_dir / f"{name}.csv", index=False)
    (results_dir / f"{name}.md").write_text(_to_markdown(df), encoding="utf-8")
    print(f"\n=== {name} ===")
    print(df.to_string(index=False))

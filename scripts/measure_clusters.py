"""Replay stored candidate days and print one line per day about large mixed clusters.

    python -m scripts.measure_clusters reports/_candidates/2026-12-*_candidates.csv

``unsupported`` counts articles in large clusters whose headline does not name the cluster's
issue (docs/plans/split-mixed-issues.md, success line). ``untitled`` counts issues whose title is
nowhere in the HTML report, and ``html_kb`` is the size of that page
(docs/plans/show-hidden-issues.md). Offline: nothing is written.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from scripts.evaluate_loan_news import load_rows, replay
from src.pipeline.issue_cluster import unsupported_in_large_clusters
from src.pipeline.report import render_html, visible_report_items


def measure(path: Path) -> dict[str, Any]:
    tagged, representatives = replay(load_rows(path), recorded=True)
    groups = defaultdict(list)
    for item in tagged:
        groups[item.article.cluster_id].append(item)
    unsupported, members = unsupported_in_large_clusters(list(groups.values()))
    largest = max(representatives, key=lambda rep: len(groups[rep.article.cluster_id]), default=None)
    day = path.name.split("_")[0]
    page = render_html(datetime.fromisoformat(day), representatives, [])
    return {
        "day": day,
        "kept": len(tagged),
        "issues": len(representatives),
        "visible": len(visible_report_items(representatives)),
        "untitled": sum(escape(rep.article.title.strip()) not in page for rep in representatives),
        "html_kb": len(page.encode("utf-8")) // 1024,
        "unsupported": unsupported,
        "in_large": members,
        "largest": len(groups[largest.article.cluster_id]) if largest else 0,
        "title": largest.article.title if largest else "",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidates", type=Path, nargs="+")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    columns = ("kept", "issues", "visible", "untitled", "html_kb", "unsupported", "in_large", "largest")
    print("day", *columns, "largest_title", sep="\t")
    total: dict[str, int] = defaultdict(int)
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for row in pool.map(measure, args.candidates):
            print(row["day"], *(row[c] for c in columns), row["title"][:60], sep="\t", flush=True)
            for column in columns:
                total[column] = max(total[column], row[column]) if column == "largest" else total[column] + row[column]
    ratio = total["unsupported"] / total["in_large"] if total["in_large"] else 0.0
    print("total", *(total[c] for c in columns), f"unsupported/in_large={ratio:.0%}", sep="\t")


if __name__ == "__main__":
    main()

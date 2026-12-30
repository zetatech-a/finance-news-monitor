"""저장된 후보로 날마다 Top 10을 다시 뽑아, 같은 소식과 일정·시상 안내를 거르기 전과 후를 나란히 보인다.
(보도 수 점수는 둘 다 지금 것이다.)

    python -m scripts.replay_top10 --days 14                     # 후보가 있는 최근 14일
    python -m scripts.replay_top10 --days 14 --end 2026-12-29
    python -m scripts.replay_top10 --days 14 --end 2026-12-29 --sweep   # 유사도 기준값마다 잡은 수와 잘못 뺀 수

네트워크를 쓰지 않고 `reports/`에 쓰지 않는다. 저장된 후보에는 게시 시각과 언론사가 없어 실제
보고서의 Top 10과 한두 자리가 다를 수 있다. 하루에 20~30초라 날마다 나눠 동시에 돌린다.
"""
from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from scripts.evaluate_loan_news import load_rows, replay
from src.pipeline.continuity import SAME_STORY_THRESHOLD, SameStory, issue_titles
from src.pipeline.report import _primary_sector, _select_top_items, visible_report_items
from src.pipeline.tagger import TaggedArticle

CANDIDATES = Path("reports/_candidates")
JUDGED = Path("tests/fixtures/top10_wasted.json")
RULE = 0.0  # 지금 규칙 전부(수와 기관까지)
STEPS = [RULE, *(round(0.18 + 0.03 * n, 2) for n in range(10))]


@dataclass(frozen=True)
class Place:
    """Top 10의 한 자리. ``like``는 먼저 뽑힌 것 가운데 가장 비슷한 자리와 유사도다."""

    title: str
    sector: str
    reports: int
    like: tuple[int, float]


@dataclass(frozen=True)
class Day:
    date: str
    before: list[Place]
    after: list[Place]
    swept: dict[float, tuple[int, int]]  # 기준값 -> (잡은 같은 소식 자리, 잘못 뺀 자리)
    judged: int


def _places(top: list[TaggedArticle], stories: SameStory) -> list[Place]:
    found = []
    for n, item in enumerate(top):
        like = max(((k + 1, stories.score(item, other)) for k, other in enumerate(top[:n])), key=lambda x: x[1], default=(0, 0.0))
        found.append(Place(item.article.title, _primary_sector(item), item.article.cluster_size or 1, like))
    return found


def sweep(items: list[TaggedArticle], stories: SameStory, judged: dict) -> dict[float, tuple[int, int]]:
    """판정해 둔 실제 Top 10에 규칙을 차례로 대 본다."""
    of = {title: item for item in items for title in issue_titles(item)}
    top = [of.get(title) for title in judged["titles"]]
    counts = {}
    for step in STEPS:
        kept: list[TaggedArticle] = []
        caught = wrong = 0
        for n, item in enumerate(top, 1):
            if item is None:
                continue
            if any(stories.score(item, other) >= step if step else stories.same(item, other) for other in kept):
                caught += str(n) in judged["same"]
                wrong += str(n) not in judged["same"]
            else:
                kept.append(item)
        counts[step] = caught, wrong
    return counts


def replay_day(path: Path, judged: dict[str, dict]) -> Day:
    date = path.name[:10]
    _, issues = replay(load_rows(path), recorded=True)
    visible = visible_report_items(issues)
    stories = SameStory(visible)
    known = judged.get(date)
    return Day(
        date,
        _places(_select_top_items(visible, once=False), stories),
        _places(_select_top_items(visible), stories),
        sweep(visible, stories, known) if known else {},
        len(known["same"]) if known else 0,
    )


def _show(day: Day) -> None:
    before, after = {p.title for p in day.before}, {p.title for p in day.after}
    print(f"\n{day.date}  바뀐 자리 {len(after - before)}")
    for name, places, other in (("전", day.before, after), ("후", day.after, before)):
        print(f" {name}")
        for n, p in enumerate(places, 1):
            mark = " " if p.title in other else "-" if name == "전" else "+"
            like = f"  ({p.like[0]}위와 {p.like[1]:.2f})" if p.like[1] >= 0.15 else ""
            print(f"  {mark}{n:>2} [{p.sector} {p.reports}건] {p.title}{like}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="저장된 후보로 Top 10을 다시 뽑아 전후를 보인다(읽기만 한다).")
    parser.add_argument("--days", type=int, default=14)
    parser.add_argument("--end", help="마지막 날 YYYY-MM-DD (기본: 후보가 있는 마지막 날)")
    parser.add_argument("--sweep", action="store_true", help="판정해 둔 날에서 유사도 기준값마다 잡은 수와 잘못 뺀 수")
    args = parser.parse_args(argv)
    paths = [p for p in sorted(CANDIDATES.glob("*_candidates.csv")) if not args.end or p.name[:10] <= args.end][-max(1, args.days):]
    judged = json.loads(JUDGED.read_text(encoding="utf-8"))["days"]
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        days = list(pool.map(partial(replay_day, judged=judged), paths))
    if args.sweep:
        known = [d for d in days if d.swept]
        print(f"판정해 둔 {len(known)}일의 같은 소식 {sum(d.judged for d in known)}자리 (지금 기준 {SAME_STORY_THRESHOLD}. ‘규칙’은 수와 기관까지 본 것)")
        for step in STEPS:
            print(f"  {f'{step:.2f}' if step else '규칙'}  잡음 {sum(d.swept[step][0] for d in known):>2}  잘못 뺌 {sum(d.swept[step][1] for d in known)}")
        return 0
    for day in days:
        _show(day)
    places = [p for d in days for p in d.after]
    print(f"\n{len(days)}일, 바뀐 자리 {sum(len({p.title for p in d.after} - {p.title for p in d.before}) for d in days)}, "
          f"대부 자리 전 {sum(p.sector == '대부' for d in days for p in d.before)} → 후 {sum(p.sector == '대부' for p in places)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""저장된 후보로 업권 자리의 같은 소식을 카드 하나로 모아, 날마다 카드 수의 전후와 카드마다 모인 제목을 보인다.

    python -m scripts.replay_stories --days 5
    python -m scripts.replay_stories --judged tune     # 판정해 둔 날로 되풀이 카드와 잘못 모은 것을 센다
    python -m scripts.replay_stories --judged check    # 규칙을 맞추는 데 쓰지 않은 날
    python -m scripts.replay_stories --judged loan     # 대부만 새로 판정한 12-01~16

앞의 카드는 묶기가 끝난 이슈 그대로다. 모으는 규칙은 `continuity.gather`에 있다.
되풀이 카드와 잘못 모은 것의 뜻은 docs/plans/one-card-per-story.md에 있다. 네트워크를 쓰지 않고 `reports/`에
쓰지 않는다. 후보는 90일 뒤 지워지므로 판정한 날도 그때까지만 셀 수 있다.
"""
from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from scripts.evaluate_loan_news import load_rows, replay
from src.pipeline.continuity import SameStory, gather
from src.pipeline.report import _primary_sector, top_report_items, visible_report_items

CANDIDATES = Path("reports/_candidates")
JUDGED = Path("tests/fixtures/same_story_cards.json")
UNSURE = "애매"
Cards = list[tuple[str, list[str]]]  # (카드 제목, 접힌 제목)


@dataclass(frozen=True)
class Day:
    date: str
    sectors: dict[str, Cards]


def replay_day(path: Path) -> Day:
    _, issues = replay(load_rows(path), recorded=True)
    shown = visible_report_items(issues)
    stories, top = SameStory(shown), top_report_items(issues)
    by_sector: dict[str, list] = {}
    for item in shown:
        by_sector.setdefault(_primary_sector(item), []).append(item)
    return Day(path.name[:10], {
        sector: [(card.article.title, [i.article.title for i in folded]) for card, folded in gather(items, stories, top)]
        for sector, items in by_sector.items()
    })


def _size(cards: Cards) -> int:
    return sum(1 + len(folded) for _, folded in cards)


def _show(day: Day) -> None:
    print(f"\n{day.date}  카드 {sum(map(_size, day.sectors.values()))} → {sum(map(len, day.sectors.values()))}")
    for sector, cards in day.sectors.items():
        print(f" {sector} {_size(cards)} → {len(cards)}")
        for title, folded in cards:
            if folded:
                print(f"  {title}")
                for other in folded:
                    print(f"    - {other}")


@dataclass
class Count:
    cards: int = 0  # 애매한 것을 뺀 카드
    repeats: int = 0
    unsure_cards: int = 0
    folded: int = 0  # 애매한 것을 뺀 접힌 제목
    wrong: int = 0
    unsure_folded: int = 0


def count(cards: Cards, story: dict[str, int | str]) -> Count:
    """카드로 남은 것 가운데 되풀이와, 접힌 제목 가운데 그 카드와 다른 소식을 센다."""
    found, seen = Count(), set()
    for title, folded in cards:
        mine = story[title]
        if mine == UNSURE:
            found.unsure_cards += 1
        else:
            found.cards += 1
            found.repeats += mine in seen
            seen.add(mine)
        for other in folded:
            if UNSURE in (mine, story[other]):
                found.unsure_folded += 1
            else:
                found.folded += 1
                found.wrong += story[other] != mine
    return found


def _line(name: str, counts: list[Count]) -> str:
    n = Count(*(sum(getattr(c, field) for c in counts) for field in Count.__dataclass_fields__))
    return (f"{name}: 되풀이 카드 {n.repeats}/{n.cards} ({n.repeats / max(1, n.cards):.0%}, 애매 {n.unsure_cards}), "
            f"잘못 모은 것 {n.wrong}/{n.folded} ({n.wrong / max(1, n.folded):.1%}, 애매 {n.unsure_folded})")


def judge(days: list[Day], cards: list[dict]) -> int:
    if not days:
        print("판정해 둔 날의 후보가 없어 셀 수 없습니다.")
        return 1
    story: dict[tuple[str, str], dict[str, int | str]] = {}
    for row in cards:
        story.setdefault((row["date"], row["sector"]), {})[row["title"]] = row["story"]
    before, after = {}, {}
    for day in days:
        for sector, found in day.sectors.items():
            known = story.get((day.date, sector))
            if known is None:
                continue
            alone = [(title, []) for card, folded in found for title in (card, *folded)]
            before.setdefault(sector, []).append(count(alone, known))
            after.setdefault(sector, []).append(count(found, known))
            for title, folded in found:
                for other in folded:
                    if known[title] != known[other] and UNSURE not in (known[title], known[other]):
                        print(f"  잘못 모음 {day.date} [{sector}] {other}  →  {title}")
    for name, sides in (("모으기 전", before), ("모은 뒤", after)):
        for sector, counts in sides.items():
            print(_line(f"{name} {sector}", counts))
        print(_line(f"{name} 합계", [c for counts in sides.values() for c in counts]))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="저장된 후보로 업권 자리의 같은 소식을 모아 전후를 보인다(읽기만 한다).")
    parser.add_argument("--days", type=int, default=5)
    parser.add_argument("--end", help="마지막 날 YYYY-MM-DD (기본: 후보가 있는 마지막 날)")
    parser.add_argument("--judged", choices=("tune", "check", "loan"), help="판정해 둔 날로 센다: 맞춘 날 / 쓰지 않은 날 / 대부만 판정한 날")
    args = parser.parse_args(argv)
    paths = sorted(CANDIDATES.glob("*_candidates.csv"))
    judged = json.loads(JUDGED.read_text(encoding="utf-8")) if args.judged else {}
    if judged:
        paths = [p for p in paths if p.name[:10] in judged[args.judged]]
    else:
        paths = [p for p in paths if not args.end or p.name[:10] <= args.end][-max(1, args.days):]
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        days = list(pool.map(replay_day, paths))
    if judged:
        return judge(days, judged["cards"])
    for day in days:
        _show(day)
    before = sum(_size(c) for d in days for c in d.sectors.values())
    print(f"\n{len(days)}일, 카드 {before} → {sum(len(c) for d in days for c in d.sectors.values())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

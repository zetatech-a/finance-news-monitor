"""저장된 후보로 이슈의 첫 업권을 다시 정해, 앞 규칙과 지금 규칙에서 업권이 바뀐 이슈를 날마다 보인다.

    python -m scripts.replay_sectors --days 14
    python -m scripts.replay_sectors --days 14 --end 2026-12-30 --judged   # 판정해 둔 이슈로 신호마다의 수와 전후 비율
    python -m scripts.replay_sectors --reports --days 5                    # 실제 보고서(reports/*.html)의 대부 카드에 같은 규칙
    python -m scripts.replay_sectors --silent --days 15 --end 2026-12-31   # 업권마다 제목에 업권의 말이 없는 이슈와 틀린 비율의 어림

앞 규칙은 본문에 대부업 낱말이 하나라도 있으면 '대부'로 두던 것이다(`tag_articles(by_subject=False)`).
네트워크를 쓰지 않고 `reports/`에 쓰지 않는다. 후보는 90일 뒤 지워지므로 판정 자료(2026-12-17~30)는 그때까지만 셀 수 있다.
"""
from __future__ import annotations

import argparse
import copy
import html
import json
import os
import re
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import yaml

from scripts.evaluate_loan_news import load_rows, make_article
from src.pipeline.issue_cluster import cluster_tagged_articles
from src.pipeline.quality import SECTOR_TITLE_WORDS, is_title_silent
from src.pipeline.report import _primary_sector, folded_report_items, visible_report_items
from src.pipeline.tagger import (
    _LISTED_MENTION,
    _LOAN_MENTION,
    _LOAN_SUBJECT_TITLE,
    _REGULATOR_TITLE,
    _ROUNDUP_TITLE,
    TaggedArticle,
    _mentions_loan_in_passing,
    _normalize_text,
    tag_articles,
)

REPORTS = Path("reports")
CANDIDATES = REPORTS / "_candidates"
JUDGED = Path("tests/fixtures/loan_sector_judged.json")
SILENT_JUDGED = Path("tests/fixtures/sector_silent_judged.json")
LOAN = "대부"
_CARD = re.compile(r"<article class='card'.*?data-sector='([^']*)'.*?data-hay='([^']*)'.*?data-title>([^<]*)</a>", re.S)


@dataclass(frozen=True)
class Issue:
    title: str
    text: str
    sector: str
    shown: bool


@dataclass(frozen=True)
class Day:
    date: str
    before: list[Issue]
    after: list[Issue]
    lost: int  # 묶기 전에는 있었는데 대표·관련 기사·접은 목록 어디에도 없는 기사


def _issues(tagged: list[TaggedArticle]) -> tuple[list[Issue], int]:
    links = {item.article.link for item in tagged}
    issues = cluster_tagged_articles(tagged)
    shown = visible_report_items(issues)
    everywhere = [*shown, *folded_report_items(issues)]
    kept = {item.article.link for item in everywhere} | {
        related.get("link") for item in everywhere for related in item.article.related_articles or []
    }
    on_card = {id(item) for item in shown}
    found = [Issue(i.article.title, i.article.description or "", _primary_sector(i), id(i) in on_card) for i in issues]
    return found, len(links - kept)


def _kept_articles(path: Path) -> list:
    articles = []
    for row in load_rows(path):
        if not int(row["keep"]):
            continue
        article = make_article(row)
        article.relevance_score = int(row["score"])
        article.relevance_prob = float(row["prob"]) if row.get("prob") not in (None, "") else None
        articles.append(article)
    return articles


def silent_day(path: Path) -> list[tuple[str, str, str, bool]]:
    """그날 카드로 나온 이슈마다 (날짜, 첫 업권, 대표 제목, 제목에 업권의 말이 없는가)."""
    taxonomy = yaml.safe_load(Path("queries.yml").read_text(encoding="utf-8"))
    issues = cluster_tagged_articles(tag_articles(_kept_articles(path), taxonomy["sectors"], taxonomy["topics"]))
    return [(path.name[:10], _primary_sector(i), i.article.title, is_title_silent(i)) for i in visible_report_items(issues)]


def show_silent(rows: list[tuple[str, str, str, bool]]) -> int:
    """제목에 업권의 말이 없는 이슈에서만 틀린 것을 찾아 업권 전체로 넓힌 어림이다. 제목이 업권을 부르는데 틀린 것은 세지 않는다."""
    about = {(r["date"], r["sector"], r["title"]): r["about"] for r in json.loads(SILENT_JUDGED.read_text(encoding="utf-8"))["issues"]}
    print("업권\t이슈\t말 없음\t비율\t판정(아님/애매/맞음)\t틀린 비율 어림 (애매도 틀렸다면)")
    for sector in SECTOR_TITLE_WORDS:
        cards = [r for r in rows if r[1] == sector]
        silent = [r for r in cards if r[3]]
        share = len(silent) / max(1, len(cards))
        seen = [about[r[:3]] for r in silent if r[:3] in about]
        wrong, unsure = seen.count("아님"), seen.count("애매")
        guess = f"{wrong / len(seen) * share:.1%} ({(wrong + unsure) / len(seen) * share:.1%})" if seen else "판정 없음"
        print(f"{sector}\t{len(cards)}\t{len(silent)}\t{share:.0%}\t{wrong}/{unsure}/{seen.count('맞음')}\t{guess}")
    return 0


def replay_day(path: Path) -> Day:
    articles = _kept_articles(path)
    taxonomy = yaml.safe_load(Path("queries.yml").read_text(encoding="utf-8"))
    after = tag_articles(articles, taxonomy["sectors"], taxonomy["topics"])
    # 두 규칙은 대부업 말이 있는 기사에서만 다르다. 나머지는 다시 태깅하지 않는다.
    before = [copy.deepcopy(item) for item in after]
    differ = [n for n, a in enumerate(articles) if LOAN in f"{a.title}{a.description}" or _LOAN_MENTION.search(f"{a.title} {a.description}".lower())]
    again = tag_articles([before[n].article for n in differ], taxonomy["sectors"], taxonomy["topics"], by_subject=False)
    for n, item in zip(differ, again):
        before[n] = item
    old, _ = _issues(before)
    new, lost = _issues(after)
    return Day(path.name[:10], old, new, lost)


def _show(day: Day) -> None:
    old = {i.title: i for i in day.before if i.shown}
    new = {i.title: i for i in day.after if i.shown}
    changed = [(old[t].sector, new[t].sector if t in new else "접은 목록이나 관련 기사", t) for t in old if t not in new or new[t].sector != old[t].sector]
    changed += [("카드 아님", new[t].sector, t) for t in new if t not in old]
    counts = [sum(i.sector == LOAN for i in side.values()) for side in (old, new)]
    print(f"\n{day.date}  이슈 {len(day.before)} → {len(day.after)}, 대부 카드 {counts[0]} → {counts[1]}, 사라진 기사 {day.lost}")
    for was, now, title in sorted(changed):
        print(f"  [{was} → {now}] {title}")


SIGNALS = (
    ("제목에 대부업 말 없음", lambda t, s: True),
    ("  + 나열 밖에 한 번 이하", lambda t, s: len(_LOAN_MENTION.findall(s)) - sum(len(_LOAN_MENTION.findall(m.group())) for m in _LISTED_MENTION.finditer(s)) <= 1),
    ("  + 일정·모음 제목", lambda t, s: bool(_ROUNDUP_TITLE.search(t))),
    ("  + 감독기관 제목", lambda t, s: bool(_REGULATOR_TITLE.search(t))),
)


def judge(days: list[Day]) -> int:
    """판정해 둔 이슈로 센다. 진짜를 뺀 비율과 남은 틀림의 비율이 계획의 기준이다."""
    about = {(r["date"], r["title"]): r["about"] for r in json.loads(JUDGED.read_text(encoding="utf-8"))["issues"]}
    before = {(d.date, i.title): i for d in days for i in d.before if i.shown}
    after = {(d.date, i.title): i.sector for d in days for i in d.after}
    known = {k: v for k, v in about.items() if k in before}
    if not known:
        print("판정해 둔 날의 후보가 없어 셀 수 없습니다.")
        return 1
    loan = [k for k in known if before[k].sector == LOAN]
    print(f"\n판정해 둔 이슈 {len(known)}건 (앞 규칙의 대부 {len(loan)}건, 에이전트 판정)")
    print("신호                          틀린 대부  진짜 대부  애매")
    for name, signal in SIGNALS:
        hit = [known[k] for k in loan if not _LOAN_SUBJECT_TITLE.search(_normalize_text(k[1])) and signal(_normalize_text(k[1]), _normalize_text(before[k].text))]
        print(f"{name:26}\t{hit.count('아님'):>4}\t{hit.count(LOAN):>4}\t{hit.count('애매'):>4}")
    for name, sector in (("앞 규칙", {k: before[k].sector for k in known}), ("지금 규칙", {k: after.get(k, "") for k in known})):
        placed = [known[k] for k in known if sector[k] == LOAN]
        out = [known[k] for k in known if sector[k] != LOAN]
        real = [k for k in known if known[k] == LOAN]
        missed = [k for k in real if sector[k] != LOAN]
        print(f"{name}: 대부 {len(placed)}건 가운데 틀림 {placed.count('아님')} ({placed.count('아님') / max(1, len(placed)):.0%}), "
              f"진짜 대부 {len(real)}건 가운데 대부가 아닌 것 {len(missed)} ({len(missed) / max(1, len(real)):.0%}), "
              f"대부가 아닌 이슈 {len(out)}건 가운데 진짜 {out.count(LOAN)} ({out.count(LOAN) / max(1, len(out)):.0%})")
    for k in known:
        if (after.get(k) == LOAN) != (known[k] == LOAN) and known[k] != "애매":
            print(f"  {'틀린 채 남음' if known[k] == '아님' else '진짜인데 빠짐'}: {k[0]} {k[1]}")
    return 0


def read_reports(paths: list[Path]) -> int:
    """보고서의 업권은 추출 요약으로 다시 태깅한 값이라 후보의 재현과 다를 수 있다. 카드의 글로 같은 규칙을 댄다."""
    for path in paths:
        cards = [(html.unescape(s), html.unescape(t), html.unescape(h)) for s, h, t in dict.fromkeys(_CARD.findall(path.read_text(encoding="utf-8")))]
        loan = [(t, _mentions_loan_in_passing(_normalize_text(t), _normalize_text(h.replace(t, " ")))) for s, t, h in cards if s == LOAN]
        print(f"\n{path.stem}  카드 {len(cards)}, 대부 {len(loan)}, 그 가운데 스친 언급 {sum(p for _, p in loan)}")
        for title, passing in loan:
            print(f"  {'-' if passing else ' '} {title}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="저장된 후보로 첫 업권을 다시 정해 전후를 보인다(읽기만 한다).")
    parser.add_argument("--days", type=int, default=14)
    parser.add_argument("--end", help="마지막 날 YYYY-MM-DD (기본: 후보가 있는 마지막 날)")
    parser.add_argument("--judged", action="store_true", help="판정해 둔 이슈로 신호마다의 수와 전후 비율")
    parser.add_argument("--reports", action="store_true", help="후보 대신 실제 보고서 HTML의 대부 카드를 본다")
    parser.add_argument("--silent", action="store_true", help="업권마다 제목에 업권의 말이 없는 이슈와, 판정한 표본으로 어림한 틀린 비율")
    args = parser.parse_args(argv)

    def last(paths) -> list[Path]:
        return [p for p in sorted(paths) if not args.end or p.name[:10] <= args.end][-max(1, args.days):]
    if args.reports:
        return read_reports(last(p for p in REPORTS.glob("20*.html")))
    paths = last(CANDIDATES.glob("*_candidates.csv"))
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        if args.silent:
            return show_silent([row for day in pool.map(silent_day, paths) for row in day])
        days = list(pool.map(replay_day, paths))
    if args.judged:
        return judge(days)
    for day in days:
        _show(day)
    print(f"\n{len(days)}일, 이슈 {sum(len(d.before) for d in days)} → {sum(len(d.after) for d in days)}, 사라진 기사 {sum(d.lost for d in days)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

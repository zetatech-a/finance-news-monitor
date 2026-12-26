"""Snippet mentions must not merge unrelated news; one real event must stay together."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from scripts.evaluate_loan_news import make_article, replay
from src.pipeline.issue_cluster import (
    _issue_fingerprint,
    _split_by_headline,
    _title_bigrams,
    cluster_tagged_articles,
    unsupported_in_large_clusters,
)
from src.pipeline.tagger import TaggedArticle

GROUPS = json.loads((Path(__file__).parent / "fixtures/issue_clusters_mixed.json").read_text(encoding="utf-8"))

SPLIT = json.loads((Path(__file__).parent / "fixtures/issue_clusters_split.json").read_text(encoding="utf-8"))


def _item(title: str, summary: str = "") -> TaggedArticle:
    return TaggedArticle(make_article({"title": title, "summary": summary, "url": title}), ["거시·시장"], [], [])


# Long unrelated tails: the shared 한은 기준금리 is a small part of each headline.
WORDS = [
    "".join(chr(0xAC00 + (n * 7919 + k * 631) % 11172) for k in range(40)) for n in range(20)
]


def test_unrelated_articles_sharing_only_a_snippet_mention_stay_apart() -> None:
    tagged, representatives = replay(GROUPS["mixed_by_snippet"], recorded=True)
    assert len(tagged) == 8
    assert len(representatives) == 8


@pytest.mark.parametrize("name", ["rate_decision", "malware_detection", "stablecoin_partnership"])
def test_one_event_keeps_at_least_80_percent_in_one_cluster(name: str) -> None:
    # The weight of a word depends on the whole day, so the event is replayed among other news.
    others = [
        {"title": title, "summary": "", "url": f"other-{n}", "prob": "", "score": "10", "keep": "1"}
        for n, title in enumerate(SPLIT["rate_day_background"])
    ]
    tagged, _ = replay([*GROUPS[name], *others], recorded=True)
    event = [item.article.cluster_id for item in tagged if not item.article.link.startswith("other-")]
    assert len(event) == len(GROUPS[name])
    assert max(Counter(event).values()) / len(event) >= 0.8


def _split(titles: list[str]) -> list[list[str]]:
    bigrams = [_title_bigrams(title) for title in titles]
    counts = Counter(gram for grams in bigrams for gram in grams)
    return [[titles[n] for n in part] for part in _split_by_headline(list(range(len(titles))), bigrams, counts)]


def test_different_stories_without_a_fingerprint_are_split() -> None:
    stories = SPLIT["mixed_without_fingerprint"]
    titles = [title for story in stories.values() for title in story]
    assert len(titles) == 27
    parts = _split(titles)
    assert sorted(title for part in parts for title in part) == sorted(titles)
    for part in parts:
        assert sum(any(title in story for title in part) for story in stories.values()) == 1
    assert max(map(len, parts)) >= 0.8 * len(stories["kakaopay_coinbase"])


def test_rate_decision_and_its_effect_on_loans_are_separate_issues() -> None:
    decision = [f"한은, 기준금리 3.25%로 인상…{tail}" for tail in (
        "올해 세 번째", "내년 성장률 4.1%", "물가 상방 압력", "만장일치 아냐", "추가 인상 시사", "긴축 유지", "세 차례 연속",
        "물가 전망 상향", "금통위 결정", "0.25%p 올려", "성장세 반영", "집값 상승 반영", "3년 만에 최고", "예상대로", "시장 예상 부합",
    )]
    loans = [f"가계대출 이자 부담 커진다…은행 주담대 금리 {tail}" for tail in (
        "7% 눈앞", "또 오르나", "줄인상", "상단 6%대", "차주 비상",
    )]
    items = [_item(title, "한은 기준금리") for title in decision + loans]
    for item in items:
        item.article.description = "한국은행 금통위 기준금리 인상 은행 가계대출 주담대 금리"
    cluster_tagged_articles(items)
    of = {item.article.title: item.article.cluster_id for item in items}
    assert not {of[title] for title in decision} & {of[title] for title in loans}
    parts = _split(decision + loans)
    assert not any(set(part) & set(decision) and set(part) & set(loans) for part in parts)


def test_only_clusters_of_twenty_or_more_are_split() -> None:
    def largest(count: int) -> int:
        items = [_item(f"한은 기준금리 {word}") for word in WORDS[:count]]
        cluster_tagged_articles(items)
        return max(Counter(item.article.cluster_id for item in items).values())

    assert largest(19) == 19  # one fingerprint, unrelated headlines: left as it was
    assert largest(20) < 20


@pytest.mark.parametrize(
    ("title", "summary", "expected"),
    [
        ("한은, 기준금리 3.25%로 인상", "", "macro:bok_base_rate"),
        ("금값 하락", "한은이 기준금리를 올린 뒤", None),
        ("원 달러 환율 상승 마감", "한은 기준금리 인상 여파", "macro:fx_usdkrw"),
        ("코스닥 약세", "두나무 상장 기대", None),
        ("증권사 실적 점검", "유동성 규제 확대", None),
        # The headline names the programme; the snippet may still supply the buyers.
        ("새도약기금 채권 72% 매입", "대부업권은 16%", "finance:delinquent_debt_purchase"),
    ],
)
def test_market_fingerprints_come_from_the_headline(title: str, summary: str, expected: str | None) -> None:
    assert _issue_fingerprint(_item(title, summary)) == expected


def test_unsupported_count_uses_headlines_of_large_single_issue_clusters() -> None:
    named = [_item(f"한은 기준금리 인상 {n}") for n in range(12)]
    passing = [_item(f"금값 소식 {n}", "한은 기준금리") for n in range(8)]
    assert unsupported_in_large_clusters([named + passing]) == (8, 20)
    assert unsupported_in_large_clusters([named]) == (0, 0)  # under 20 articles
    assert unsupported_in_large_clusters([[_item(f"다른 소식 {n}") for n in range(25)]]) == (0, 0)

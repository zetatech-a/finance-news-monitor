"""Snippet mentions must not merge unrelated news; one real event must stay together."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from scripts.evaluate_loan_news import make_article, replay
from src.pipeline.issue_cluster import _issue_fingerprint, unsupported_in_large_clusters
from src.pipeline.tagger import TaggedArticle

GROUPS = json.loads((Path(__file__).parent / "fixtures/issue_clusters_mixed.json").read_text(encoding="utf-8"))


def _item(title: str, summary: str = "") -> TaggedArticle:
    return TaggedArticle(make_article({"title": title, "summary": summary, "url": title}), ["거시·시장"], [], [])


def test_unrelated_articles_sharing_only_a_snippet_mention_stay_apart() -> None:
    tagged, representatives = replay(GROUPS["mixed_by_snippet"], recorded=True)
    assert len(tagged) == 8
    assert len(representatives) == 8


@pytest.mark.parametrize("name", ["rate_decision", "malware_detection", "stablecoin_partnership"])
def test_one_event_keeps_at_least_80_percent_in_one_cluster(name: str) -> None:
    tagged, _ = replay(GROUPS[name], recorded=True)
    largest = max(Counter(item.article.cluster_id for item in tagged).values())
    assert largest / len(tagged) >= 0.8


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

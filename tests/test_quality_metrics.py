from __future__ import annotations

import json
from datetime import datetime, timedelta

from src import run_daily
from src.pipeline import quality
from src.pipeline.normalize import Article
from src.pipeline.quality import build_quality_metrics, write_quality_metrics
from src.pipeline.report import render_html, top_report_items, visible_report_items
from src.pipeline.tagger import TaggedArticle


def _tagged(
    idx: int,
    *,
    title: str | None = None,
    sectors: list[str] | None = None,
    topics: list[str] | None = None,
    score: int | float | None = None,
    prob: float | None = None,
    cluster_size: int | None = None,
    minutes: int = 0,
    publisher: str | None = None,
    publisher_field: str = "press",
) -> TaggedArticle:
    article = Article(
        title=title or f"item {idx}",
        description=f"description {idx}",
        link=f"https://example.com/{idx}",
        originallink=None,
        naver_link=None,
        pub_date=datetime(2026, 5, 27, 9, 0) + timedelta(minutes=minutes),
        query="quality",
        relevance_score=score,
        relevance_prob=prob,
        cluster_size=cluster_size,
    )
    if publisher is not None:
        setattr(article, publisher_field, publisher)
    return TaggedArticle(
        article=article,
        sectors=sectors or [],
        topics=topics or [],
        matched_keywords=[],
    )


def test_build_quality_metrics_counts_taxonomy_clusters_publishers_and_top_items():
    tagged_before_cluster = [_tagged(i) for i in range(4)]
    final_items = [
        _tagged(
            1,
            title="bank policy article",
            sectors=["bank"],
            topics=["rates", "policy"],
            score=8,
            prob=0.91,
            cluster_size=1,
            minutes=10,
            publisher="Daily A",
        ),
        _tagged(
            2,
            title="loan no topic",
            sectors=["loan"],
            topics=[],
            score=5,
            cluster_size=60,
            minutes=20,
        ),
        _tagged(
            3,
            title="misc no topic",
            sectors=[],
            topics=[],
            prob=0.4,
            cluster_size=80,
            minutes=30,
            publisher="Daily B",
            publisher_field="publisher",
        ),
    ]

    metrics = build_quality_metrics(
        report_date="2026-05-27",
        generated_at=datetime(2026, 5, 27, 1, 2, 3),
        counts={
            "raw_items": 9,
            "normalized_articles": 8,
            "deduped_articles": 7,
            "rule_filtered_articles": 6,
            "relevance_filtered_articles": 5,
            "tagged_before_cluster": 4,
            "final_tagged_representatives": 3,
            "displayed_articles": 3,
        },
        tagged_before_cluster=tagged_before_cluster,
        tagged_final=final_items,
        top_items=final_items[:2],
        mega_cluster_threshold=50,
    )

    assert metrics["date"] == "2026-05-27"
    assert metrics["generated_at"] == "2026-05-27T01:02:03"
    assert metrics["counts"] == {
        "raw_items": 9,
        "normalized_articles": 8,
        "deduped_articles": 7,
        "rule_filtered_articles": 6,
        "relevance_filtered_articles": 5,
        "tagged_before_cluster": 4,
        "final_tagged_representatives": 3,
        "displayed_articles": 3,
    }

    taxonomy = metrics["taxonomy"]
    assert taxonomy["sector_counts"] == {"bank": 1, "loan": 1, "\uae30\ud0c0": 1}
    assert taxonomy["topic_counts"] == {"policy": 1, "rates": 1}
    assert taxonomy["no_topic_count"] == 2
    assert taxonomy["no_topic_ratio"] == 0.6667
    assert [item["title"] for item in taxonomy["no_topic_samples"]] == [
        "misc no topic",
        "loan no topic",
    ]

    clusters = metrics["clusters"]
    assert clusters["cluster_count"] == 3
    assert clusters["cluster_size_p50"] == 60
    assert clusters["cluster_size_p95"] == 80
    assert clusters["cluster_size_max"] == 80
    assert clusters["mega_cluster_count"] == 2
    assert [item["title"] for item in clusters["mega_cluster_samples"]] == [
        "misc no topic",
        "loan no topic",
    ]

    assert metrics["publishers"] == {
        "publisher_counts": {"Daily A": 1, "Daily B": 1},
        "missing_publisher_count": 1,
    }
    assert metrics["top10"]["count"] == 2
    assert metrics["top10"]["sector_counts"] == {"bank": 1, "loan": 1}
    assert metrics["top10"]["topic_counts"] == {"policy": 1, "rates": 1}
    assert metrics["top10"]["no_topic_count"] == 1
    assert [item["title"] for item in metrics["top10"]["items"]] == [
        "bank policy article",
        "loan no topic",
    ]


def test_build_quality_metrics_empty_inputs_produce_zeroed_sections():
    metrics = build_quality_metrics(
        report_date="2026-05-27",
        generated_at=None,
        counts={},
        tagged_before_cluster=[],
        tagged_final=[],
    )

    assert metrics["generated_at"] is None
    assert metrics["counts"] == {
        "raw_items": 0,
        "normalized_articles": 0,
        "deduped_articles": 0,
        "rule_filtered_articles": 0,
        "relevance_filtered_articles": 0,
        "tagged_before_cluster": 0,
        "final_tagged_representatives": 0,
        "displayed_articles": 0,
    }
    assert metrics["taxonomy"] == {
        "sector_counts": {},
        "title_silent_counts": dict.fromkeys(sorted(quality.SECTOR_TITLE_WORDS), 0),
        "topic_counts": {},
        "no_topic_count": 0,
        "no_topic_ratio": 0.0,
        "no_topic_samples": [],
    }
    assert metrics["clusters"] == {
        "cluster_count": 0,
        "cluster_size_p50": 0,
        "cluster_size_p95": 0,
        "cluster_size_max": 0,
        "mega_cluster_threshold": 50,
        "mega_cluster_count": 0,
        "mega_cluster_samples": [],
        "large_cluster_support": None,
        "related_folded_on_cards": 0,
        "related_without_card": 0,
    }
    assert metrics["top10"] == {
        "count": 0,
        "sector_counts": {},
        "topic_counts": {},
        "no_topic_count": 0,
        "same_story_pairs": 0,
        "notice_count": 0,
        "items": [],
    }
    assert metrics["publishers"] == {
        "publisher_counts": {},
        "missing_publisher_count": 0,
    }


def test_write_quality_metrics_writes_utf8_json_without_ascii_escaping(tmp_path):
    publisher = "\uc5b8\ub860\uc0ac"
    metrics = {
        "date": "2026-05-27",
        "publishers": {"publisher_counts": {publisher: 1}},
    }

    path = write_quality_metrics(
        metrics,
        tmp_path / "reports" / "_metrics" / "quality.json",
    )

    raw = path.read_bytes()
    assert b"\\uc5b8" not in raw
    payload = json.loads(raw.decode("utf-8"))
    assert payload["publishers"]["publisher_counts"][publisher] == 1


def test_report_helpers_populate_quality_top10_and_visible_count():
    visible_bank = _tagged(
        1,
        title="visible bank",
        sectors=["은행"],
        topics=["정책"],
        score=8,
        minutes=3,
    )
    visible_misc = _tagged(
        2,
        title="visible high confidence misc",
        sectors=[],
        topics=[],
        prob=0.85,
        minutes=2,
    )
    hidden_misc = _tagged(
        3,
        title="hidden low confidence misc",
        sectors=[],
        topics=["잡음"],
        prob=0.2,
        minutes=1,
    )
    tagged = [hidden_misc, visible_misc, visible_bank]

    visible_items = visible_report_items(tagged)
    top_items = top_report_items(tagged, limit=10)

    metrics = build_quality_metrics(
        report_date="2026-05-27",
        generated_at=datetime(2026, 5, 27, 1, 2, 3),
        counts={
            "final_tagged_representatives": len(tagged),
            "displayed_articles": len(visible_items),
        },
        tagged_before_cluster=tagged,
        tagged_final=tagged,
        top_items=top_items,
    )

    assert [item.article.title for item in visible_items] == [
        "visible bank",
        "visible high confidence misc",
    ]
    assert metrics["counts"]["final_tagged_representatives"] == 3
    assert metrics["counts"]["displayed_articles"] == 2
    assert metrics["top10"]["count"] == 2
    assert "hidden low confidence misc" not in [
        item["title"] for item in metrics["top10"]["items"]
    ]


def test_report_helpers_empty_inputs_and_schema_stay_stable():
    metrics = build_quality_metrics(
        report_date="2026-05-27",
        generated_at=None,
        counts={"displayed_articles": len(visible_report_items([]))},
        tagged_before_cluster=[],
        tagged_final=[],
        top_items=top_report_items([]),
    )

    assert visible_report_items([]) == []
    assert top_report_items([]) == []
    assert set(metrics.keys()) == {
        "date",
        "generated_at",
        "counts",
        "taxonomy",
        "clusters",
        "top10",
        "publishers",
        "press_names",
    }
    assert set(metrics["top10"].keys()) == {
        "count",
        "sector_counts",
        "topic_counts",
        "no_topic_count",
        "same_story_pairs",
        "notice_count",
        "items",
    }


def test_report_helpers_are_deterministic_and_match_html_visibility():
    tagged = [
        _tagged(1, title="low misc hidden", sectors=[], prob=0.1, minutes=1),
        _tagged(2, title="bank visible older", sectors=["은행"], score=7, minutes=2),
        _tagged(3, title="bank visible newer", sectors=["은행"], score=9, minutes=3),
        _tagged(4, title="misc visible", sectors=[], prob=0.9, minutes=4),
    ]

    first_visible = visible_report_items(tagged)
    second_visible = visible_report_items(tagged)
    first_top = top_report_items(tagged, limit=3)
    second_top = top_report_items(tagged, limit=3)
    html = render_html(datetime(2026, 5, 27), tagged, [])

    assert [item.article.title for item in first_visible] == [
        item.article.title for item in second_visible
    ]
    assert [item.article.title for item in first_top] == [
        item.article.title for item in second_top
    ]
    assert html.count("<article class='card' data-card") == len(first_visible) + len(
        first_top
    )
    cards, folded = html.split("<details class='folded'")
    assert "low misc hidden" not in cards  # 카드가 아니라 접은 목록에만 있다
    assert "low misc hidden" in folded


def test_top10_counts_the_same_story_and_notices_and_survives_a_failure(monkeypatch):
    one = _tagged(1, title="금감원, 저축은행 3곳 정리 계획 발표")
    again = _tagged(2, title="금감원 저축은행 3곳 정리 계획 발표")
    notice = _tagged(3, title="[사고] 2026 금융증권대상 시상식 개최")
    items = [one, again, notice]

    def top10() -> dict:
        return build_quality_metrics(
            report_date="2026-12-30", generated_at=None, counts={}, tagged_before_cluster=items,
            tagged_final=items, top_items=items,
        )["top10"]

    assert (top10()["same_story_pairs"], top10()["notice_count"]) == (1, 1)
    monkeypatch.setattr(quality, "SameStory", lambda items: 1 / 0)
    broken = top10()
    assert broken["count"] == 3 and broken["same_story_pairs"] is None and broken["notice_count"] is None


def _daily(items: list[TaggedArticle]) -> dict:
    return build_quality_metrics(report_date="2026-12-31", generated_at=None, counts={}, tagged_before_cluster=items, tagged_final=items)


def test_issues_whose_titles_never_name_the_sector_are_counted_per_sector(monkeypatch):
    related = _tagged(3, title="연말 인사 마무리", sectors=["은행"])
    related.article.related_articles = [{"title": "하나은행 연말 인사", "link": "https://example.com/r"}]
    items = [
        _tagged(1, title="공공기관 174곳 이전", sectors=["은행"]),
        _tagged(2, title="시중은행 예금금리 인상", sectors=["은행"]),
        related,
        _tagged(4, title="다음 주 경제지표", sectors=["거시·시장"]),
    ]
    counts = _daily(items)["taxonomy"]["title_silent_counts"]
    assert counts["은행"] == 1 and counts["여전"] == 0 and "거시·시장" not in counts

    monkeypatch.setattr(quality, "issue_titles", lambda item: 1 / 0)
    broken = _daily(items)
    assert broken["taxonomy"]["title_silent_counts"] is None and broken["taxonomy"]["sector_counts"]["은행"] == 3


def test_related_articles_a_reader_does_not_see_are_counted_by_cause(monkeypatch):
    card, hidden = _tagged(1, sectors=["은행"]), _tagged(2, sectors=["기타"], score=0)
    card.article.related_articles = [{"title": f"r{n}", "link": f"https://example.com/r{n}"} for n in range(8)]
    hidden.article.related_articles = [{"title": "h", "link": "https://example.com/h"}] * 2
    clusters = _daily([card, hidden])["clusters"]
    assert (clusters["related_folded_on_cards"], clusters["related_without_card"]) == (3, 2)

    monkeypatch.setattr(quality, "visible_report_items", lambda items: 1 / 0)
    broken = _daily([card, hidden])["clusters"]
    assert broken["related_folded_on_cards"] is None and broken["cluster_count"] == 2


def _large_cluster(named: int, unnamed: int) -> list[TaggedArticle]:
    items = [_tagged(n, title=f"코스피 급락 마감 {n}") for n in range(named)]
    items += [_tagged(1000 + n, title=f"신제품 출시 {n}") for n in range(unnamed)]
    for item in items:
        item.article.cluster_id = "one"
    return items


def test_large_cluster_support_warns_above_the_daily_limit_and_never_raises(monkeypatch, caplog):
    monkeypatch.setattr(quality, "unsupported_in_large_clusters", lambda groups: (len(groups[0]) - 60, len(groups[0])))
    assert quality.cluster_support(_large_cluster(60, 50)) == {"unsupported": 50, "in_large": 110}
    assert not caplog.records
    assert quality.cluster_support(_large_cluster(60, 51)) == {"unsupported": 51, "in_large": 111}
    assert "51 of 111" in caplog.text
    monkeypatch.setattr(quality, "unsupported_in_large_clusters", lambda groups: 1 / 0)
    assert quality.cluster_support(_large_cluster(1, 1)) is None


def test_a_failed_measurement_does_not_stop_the_run(monkeypatch, tmp_path):
    monkeypatch.setattr(run_daily, "REPORT_DIR", tmp_path)
    monkeypatch.setattr(run_daily, "build_quality_metrics", lambda **_: 1 / 0)
    run_daily.write_quality(datetime(2026, 12, 31), {}, [], [], [], None)
    assert not list(tmp_path.rglob("*.json"))

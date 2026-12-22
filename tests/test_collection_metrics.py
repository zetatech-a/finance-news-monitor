from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta

import pytest

from src import run_daily
from src.config import KST, AppConfig, NaverConfig
from src.fetchers import naver

START = datetime(2026, 5, 13, 0, 0, tzinfo=KST)
END = datetime(2026, 5, 14, 0, 0, tzinfo=KST)
CONFIG = NaverConfig(client_id="client-id", client_secret="super-secret")


class FakeResponse:
    status_code = 200

    def __init__(self, items: list[dict]):
        self._items = items

    def json(self) -> dict:
        return {"items": self._items}

    def raise_for_status(self) -> None:
        return None


class FakeSession:
    """검색어별 페이지 목록을 start 파라미터로 돌려주는 가짜 네이버 API."""

    def __init__(self, pages: dict[str, list[list[dict]]]):
        self.pages = pages
        self.starts: list[int] = []

    def get(self, url, *, headers, params, timeout):
        self.starts.append(params["start"])
        index = (params["start"] - 1) // params["display"]
        pages = self.pages[params["query"]]
        return FakeResponse(pages[index] if index < len(pages) else [])


def _item(pub_date: datetime | str) -> dict:
    text = pub_date if isinstance(pub_date, str) else pub_date.isoformat()
    return {
        "title": "기사 제목",
        "description": "기사 설명",
        "link": "https://news.example/a",
        "originallink": "https://press.example/a",
        "pubDate": text,
    }


def _inside(hours: int) -> dict:
    return _item(START + timedelta(hours=hours))


def _fetch(monkeypatch, pages, *, display=2, max_pages=2):
    session = FakeSession(pages)
    monkeypatch.setattr(naver.requests, "Session", lambda: session)
    stats: list[naver.QueryFetchStats] = []
    items = naver.fetch_news(
        CONFIG, list(pages), START, END, display=display, max_pages=max_pages, query_stats=stats
    )
    return items, stats, session


def test_page_cap_inside_window_is_saturated(monkeypatch):
    pages = {"대출": [[_inside(23), _inside(22)], [_inside(21), _inside(20)], [_inside(19)]]}
    items, stats, _ = _fetch(monkeypatch, pages)
    assert len(items) == 4
    assert stats == [naver.QueryFetchStats("대출", 2, 4, 0, True)]


def test_api_start_limit_inside_window_is_saturated(monkeypatch):
    pages = {"대출": [[_inside(23)] * 100 for _ in range(12)]}
    _, stats, session = _fetch(monkeypatch, pages, display=100, max_pages=20)
    assert session.starts == [1 + 100 * page for page in range(10)]
    assert stats[0].pages_fetched == 10
    assert stats[0].saturated is True


@pytest.mark.parametrize(
    "pages",
    [
        # 마지막 허용 페이지에서 수집 창 시작을 지났다
        [[_inside(23), _inside(22)], [_inside(1), _item(START - timedelta(minutes=1))]],
        # 마지막 허용 페이지가 덜 찼다 (검색 결과 끝)
        [[_inside(23), _inside(22)], [_inside(21)]],
    ],
)
def test_window_fully_read_is_not_saturated(monkeypatch, pages):
    items, stats, _ = _fetch(monkeypatch, {"대출": pages})
    assert len(items) == 3
    assert stats == [naver.QueryFetchStats("대출", 2, 3, 0, False)]


def test_empty_response_is_counted_per_query(monkeypatch):
    items, stats, _ = _fetch(monkeypatch, {"없는말": [], "대출": [[_inside(3)]]})
    assert len(items) == 1
    assert stats == [
        naver.QueryFetchStats("없는말", 1, 0, 0, False),
        naver.QueryFetchStats("대출", 1, 1, 0, False),
    ]


def test_pub_date_parse_failures_are_counted(monkeypatch):
    items, stats, _ = _fetch(monkeypatch, {"대출": [[_item("날짜 아님")], []]})
    assert items == []
    assert stats == [naver.QueryFetchStats("대출", 1, 0, 1, False)]


def test_collect_articles_writes_queries_and_numbers_only(monkeypatch, tmp_path):
    pages = {"대출": [[_inside(23)] * 100] * 5, "없는말": []}
    monkeypatch.setattr(naver.requests, "Session", lambda: FakeSession(pages))
    monkeypatch.setattr(run_daily, "REPORT_DIR", tmp_path)
    monkeypatch.setattr(run_daily, "load_queries", lambda: ({}, {}, list(pages)))
    monkeypatch.setattr(run_daily, "build_fetch_query_list", lambda fetch, sectors: fetch)
    monkeypatch.setattr(run_daily, "load_config", lambda: AppConfig(naver=CONFIG))

    _, _, _, counts = run_daily.collect_articles(argparse.Namespace(max_pages=5), START, END)

    assert counts["raw_items"] == 500
    text = (tmp_path / "_metrics" / "2026-05-14_collection_metrics.json").read_text("utf-8")
    metrics = json.loads(text)
    assert metrics["saturated_query_count"] == 1
    assert metrics["queries"][0] == {
        "query": "대출",
        "pages_fetched": 5,
        "items_in_window": 500,
        "pub_date_parse_failures": 0,
        "saturated": True,
    }
    assert "http" not in text and "기사" not in text


def test_metrics_write_failure_does_not_stop_the_run(monkeypatch, tmp_path):
    blocker = tmp_path / "reports"
    blocker.write_text("not a directory", encoding="utf-8")
    monkeypatch.setattr(run_daily, "REPORT_DIR", blocker)
    run_daily.write_collection_metrics(START, END, 5, [naver.QueryFetchStats("대출")])


def test_dry_run_writes_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(run_daily, "REPORT_DIR", tmp_path)
    monkeypatch.setattr(sys, "argv", ["run_daily", "--dry_run"])
    run_daily.main()
    assert list(tmp_path.rglob("*")) == []

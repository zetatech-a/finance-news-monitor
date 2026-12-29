"""어제에 이어진 소식 표시 (계획 show-hidden-issues U3). 표시만 붙고 이슈와 순서는 그대로다."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

import pytest

from src import run_daily
from src.config import KST
from src.pipeline import continuity
from src.pipeline.continuity import mark_continued, report_titles, same_news
from src.pipeline.normalize import Article
from src.pipeline.report import render_html, top_report_items, visible_report_items
from src.pipeline.tagger import TaggedArticle

TODAY = datetime(2026, 12, 29, 9, 0, tzinfo=KST)
BEFORE = "저소득 자영업자 빚 155조 '역대 최대'…연체율 11년 만에 최고"
AFTER = "저소득 자영업자 빚 역대 최대.. 연체율 약 11년 만에 최고"


def issue(title: str, n: int = 1, sector: str = "은행") -> TaggedArticle:
    article = Article(
        title=title, description="설명", link=f"https://a.example/{n}", originallink=None,
        naver_link=None, pub_date=TODAY - timedelta(minutes=n), query="대출",
    )
    article.relevance_score = 5
    return TaggedArticle(article, [sector], ["연체·부실"], [])


def yesterday(folder, *issues: TaggedArticle) -> None:
    folder.mkdir(exist_ok=True)
    (folder / "2026-12-28.html").write_text(render_html(TODAY - timedelta(days=1), list(issues), []), encoding="utf-8")


def test_titles_come_from_cards_and_the_folded_list_only():
    html = render_html(TODAY, [issue("은행 & 보험 <속보> 점검"), issue("업권 없는 소식", 2, "기타")], [("키워드", 3)])
    assert report_titles(html) == ["은행 & 보험 <속보> 점검", "업권 없는 소식"]


def test_a_marked_page_gives_back_its_own_titles_only():
    items = [issue(AFTER), issue("업권 없는 소식", 2, "기타")]
    for item in items:
        item.article.previous_title = "어제 제목"
    assert report_titles(render_html(TODAY, items, [])) == [AFTER, "업권 없는 소식"]


def test_the_same_news_is_matched_and_other_news_is_not():
    found = same_news([AFTER, "우리은행, 주담대 금리 인하", ""], [BEFORE, "빗썸, 휴면 자산 찾기 캠페인", ""])
    assert {title: match for title, (match, _) in found.items()} == {AFTER: BEFORE}


@pytest.mark.parametrize("sector", ["은행", "기타"])
def test_the_mark_and_the_earlier_title_are_shown(tmp_path, sector):
    yesterday(tmp_path, issue(BEFORE, sector=sector))
    items = [issue(AFTER, sector=sector), issue("우리은행, 주담대 금리 인하", 2, sector)]
    assert mark_continued(items, TODAY, tmp_path) == 1
    html = render_html(TODAY, items, [])
    assert "어제에 이어" in html and "어제: 저소득 자영업자 빚 155조" in html and 'id="newOnly"' in html
    assert [bool(i.article.previous_title) for i in items] == [True, False]


def test_only_marks_are_added(tmp_path):
    yesterday(tmp_path, issue(BEFORE))
    items = [issue(AFTER, 5), issue("우리은행, 주담대 금리 인하", 2), issue("업권 없는 소식", 3, "기타")]
    before = [id(i) for i in visible_report_items(items)], [id(i) for i in top_report_items(items)]
    mark_continued(items, TODAY, tmp_path)
    assert ([id(i) for i in visible_report_items(items)], [id(i) for i in top_report_items(items)]) == before


def test_without_a_report_of_the_day_before_nothing_is_marked(tmp_path):
    (tmp_path / "2026-12-27.html").write_text(render_html(TODAY, [issue(BEFORE)], []), encoding="utf-8")
    items = [issue(AFTER)]
    assert mark_continued(items, TODAY, tmp_path) == 0
    html = render_html(TODAY, items, [])
    assert "어제에 이어" not in html and 'id="newOnly"' not in html


@pytest.mark.parametrize("damage", ["binary", "parser"])
def test_a_failure_leaves_the_report_without_marks(tmp_path, monkeypatch, caplog, damage):
    if damage == "binary":
        (tmp_path / "2026-12-28.html").write_bytes(b"\xff\xfe\x00\x81")
    else:
        yesterday(tmp_path, issue(BEFORE))

        def boom(_):
            raise RuntimeError("제목 원문")

        monkeypatch.setattr(continuity, "report_titles", boom)
    monkeypatch.setattr(run_daily, "REPORT_DIR", tmp_path)
    with caplog.at_level(logging.WARNING):
        run_daily.write_outputs(TODAY, [issue(AFTER)], tmp_path / "c.csv")
    written = (tmp_path / "2026-12-29.html").read_text(encoding="utf-8")
    assert "연체율 약 11년" in written and "어제에 이어" not in written
    assert "Continuity marks skipped" in caplog.text and "제목 원문" not in caplog.text


def test_the_daily_run_marks_what_yesterday_showed(tmp_path, monkeypatch):
    yesterday(tmp_path, issue(BEFORE))
    monkeypatch.setattr(run_daily, "REPORT_DIR", tmp_path)
    run_daily.write_outputs(TODAY, [issue(AFTER)], tmp_path / "c.csv")
    assert "어제에 이어" in (tmp_path / "2026-12-29.html").read_text(encoding="utf-8")

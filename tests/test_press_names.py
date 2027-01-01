"""도메인 -> 언론사 이름: 표, 보고서에 나오는 자리, 매일 세는 값."""
from __future__ import annotations

import re
from datetime import datetime

import pytest

from src.config import KST
from src.pipeline import press_names, quality
from src.pipeline.continuity import report_titles
from src.pipeline.normalize import Article
from src.pipeline.press_names import NAMES, name_of, press_text, source_domain
from src.pipeline.quality import build_quality_metrics
from src.pipeline.report import render_html, render_markdown, top_report_items, visible_report_items
from src.pipeline.source_quality import classify_source_quality, publisher_name
from src.pipeline.tagger import TaggedArticle

BASE = datetime(2027, 1, 1, 9, 0, tzinfo=KST)


@pytest.fixture(autouse=True)
def table(monkeypatch):
    """표가 늘어도 시험이 흔들리지 않게 지어낸 표를 쓴다."""
    monkeypatch.setattr(press_names, "NAMES", {"paper.example": "가나일보", "news.tv.example": "다라뉴스", "tv.example": "다라티비"})


def _issue(n: int, original: str | None, *, sector: str | None = "대부", link: str | None = None) -> TaggedArticle:
    article = Article(
        title=f"대부업 소식 {n}", description="설명입니다. 본문 미리보기로 나오는 충분히 긴 문장입니다.",
        link=link or f"https://n.news.naver.com/mnews/article/001/{n}", originallink=original,
        naver_link=f"https://n.news.naver.com/mnews/article/001/{n}", pub_date=BASE, query="대부업",
    )
    article.relevance_score = 9.0
    return TaggedArticle(article, [sector] if sector else [], ["연체·부실"], [])


def _card(page: str) -> str:
    return re.search(r"<article class='card'.*?</article>", page, re.S)[0]


def test_the_table_is_checked_and_well_formed():
    lines = [l for l in press_names.TABLE.read_text("utf-8").splitlines() if not l.startswith("#")]
    rows = [line.split("\t") for line in lines]
    assert all(len(row) == 3 and all(cell.strip() == cell and cell for cell in row) for row in rows)  # 확인한 자리가 없으면 넣지 않는다
    domains = [row[0] for row in rows]
    assert domains == sorted(set(domains)) and not any(d.startswith(("www.", "m.")) for d in domains)
    assert len(NAMES) == len(rows) and not any(re.search(r"[<>&]|\.(?:com|kr|net)$", name) for name in NAMES.values())


@pytest.mark.parametrize(
    ("domain", "name"),
    [
        ("paper.example", "가나일보"), ("www.paper.example", "가나일보"), ("m.paper.example", "가나일보"),
        ("news.paper.example", "가나일보"), ("view.paper.example", "가나일보"), ("WWW.Paper.Example", "가나일보"),
        ("news.tv.example", "다라뉴스"), ("tv.example", "다라티비"),
        ("biz.paper.example", ""), ("sub.news.paper.example", ""), ("notpaper.example", ""), ("", ""),
    ],
)
def test_only_the_agreed_prefixes_inherit_a_name(domain, name):
    assert name_of(domain) == name


def test_mbn_under_the_maeil_domain_is_not_maeil(monkeypatch):
    monkeypatch.setattr(press_names, "NAMES", {"mk.co.kr": "매일경제"})
    assert name_of("www.mk.co.kr") == "매일경제" and name_of("mbn.mk.co.kr") == ""


def test_a_name_stays_and_an_unknown_domain_is_shown():
    assert press_text("가나일보") == "가나일보" and press_text("other.example") == "other.example" and press_text("") == ""
    assert source_domain(_issue(1, None).article) == ""
    assert source_domain(_issue(1, "https://[broken", link="https://www.other.example/1").article) == "other.example"


def test_cards_related_folded_and_markdown_show_the_same_name():
    card, folded = _issue(1, "https://www.paper.example/1"), _issue(2, "https://m.paper.example/2", sector=None)
    card.article.cluster_size = 4
    card.article.related_articles = [
        {"title": "관련 하나", "link": "https://a.example/1", "press": "news.tv.example"},
        {"title": "관련 둘", "link": "https://a.example/2", "press": "other.example"},
        {"title": "관련 셋", "link": "https://a.example/3", "press": ""},
    ]
    folded.article.relevance_score = 0.1
    page = render_html(BASE, [card, folded], [])
    assert "<span class='meta-row__press'>가나일보</span>" in _card(page)
    assert "관련 하나</a> <span class='count'>다라뉴스</span>" in page and "관련 둘</a> <span class='count'>other.example</span>" in page
    assert "관련 셋</a></li>" in page
    row = re.search(r"<li data-folded-row.*?</li>", page, re.S)[0]
    assert "<span class='count'>가나일보</span>" in row
    for part in (_card(page), row):
        hay = re.search(r"data-hay='([^']*)'", part)[1]
        assert "가나일보" in hay and "paper.example" in hay  # 이름과 도메인으로 모두 찾는다
    assert ">) · 가나일보 — **" in render_markdown(BASE, [card], [])


def test_unknown_domains_and_naver_only_links():
    unknown, naver = _issue(1, "https://www.other.example/1"), _issue(2, None)
    assert "<span class='meta-row__press'>other.example</span>" in render_html(BASE, [unknown], [])
    assert "meta-row__press" not in _card(render_html(BASE, [naver], [])) and " · " not in render_markdown(BASE, [naver], []).split("##")[1]


def test_names_change_neither_titles_nor_scores(monkeypatch):
    items = [_issue(n, f"https://www.paper.example/{n}", sector="대부" if n % 2 else None) for n in range(1, 9)]
    before = [(publisher_name(i), classify_source_quality(i), i.article.press if hasattr(i.article, "press") else None) for i in items]
    named, order = render_html(BASE, items, []), [id(i) for i in top_report_items(items)]
    monkeypatch.setattr(press_names, "NAMES", {})
    plain = render_html(BASE, items, [])
    assert "가나일보" in named and "가나일보" not in plain
    assert report_titles(named) == report_titles(plain) and not any("가나일보" in t for t in report_titles(named))
    assert order == [id(i) for i in top_report_items(items)]
    assert before == [(publisher_name(i), classify_source_quality(i), i.article.press if hasattr(i.article, "press") else None) for i in items]
    assert before[0][0] == "paper.example"


def _measure(items):
    return build_quality_metrics(report_date="2027-01-01", generated_at=None, counts={}, tagged_before_cluster=items, tagged_final=items)


def test_daily_counts_say_what_was_shown_and_what_to_add_next(monkeypatch, caplog):
    items = [
        _issue(1, "https://www.paper.example/1"), _issue(2, "https://b.example/2"), _issue(3, None),
        *[_issue(10 + n, f"https://d{n}.example/") for n in range(11)], _issue(4, "https://b.example/4"),
        _issue(5, "https://paper.example/5", sector=None),
    ]
    items[-1].article.relevance_score = 0.1
    assert len(visible_report_items(items)) == len(items) - 1
    found = _measure(items)
    assert found["press_names"]["cards"] == {"named": 1, "domain_only": 13, "empty": 1}
    assert found["press_names"]["folded"] == {"named": 1, "domain_only": 0, "empty": 0}
    unknown = found["press_names"]["unknown_domains"]
    assert unknown[0] == {"domain": "b.example", "issues": 2} and len(unknown) == 10
    assert found["publishers"]["missing_publisher_count"] == len(items)  # 뜻이 그대로다
    monkeypatch.setattr(quality, "source_domain", lambda _: 1 / 0)
    assert _measure(items)["press_names"] is None and "Press names were not measured" in caplog.text

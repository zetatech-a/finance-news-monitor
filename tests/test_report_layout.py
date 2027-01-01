"""상단 툴바 레이아웃 / 전체 폭 shell / 반응형 카드 그리드 회귀 테스트.

문자열 전체 snapshot이 아니라 **구조 계약**(하나의 컨트롤, 안정적 selector, 열 수
breakpoint, 카드 요소 순서)을 검증한다.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import pytest

from src.config import KST
from src.pipeline import report as report_module
from src.pipeline.continuity import report_titles
from src.pipeline.normalize import Article
from src.pipeline.report import render_html, render_markdown, top_report_items
from src.pipeline.tagger import TaggedArticle

BASE = datetime(2026, 8, 5, 9, 0, tzinfo=KST)


def _tagged(idx: int, *, sector: str = "대부", topics: list[str] | None = None) -> TaggedArticle:
    article = Article(
        title=f"기사 {idx} <b>제목</b> & 특수문자",
        description="네이버 스니펫 원본 설명입니다. 미리보기 문단으로 표시됩니다.",
        link=f"https://news.example.com/{idx}",
        originallink=f"https://press.example.com/{idx}",
        naver_link=f"https://n.news.naver.com/{idx}",
        pub_date=BASE,
        query="대부업",
    )
    article.relevance_score = 9.0
    return TaggedArticle(article, [sector], topics if topics is not None else ["연체·부실"], [])


@pytest.fixture(scope="module")
def html() -> str:
    items = [
        _tagged(1, sector="대부"),
        _tagged(2, sector="은행", topics=["정책·제도개선"]),
        _tagged(3, sector="저축은행", topics=[]),
    ]
    return render_html(BASE, items, [("연체", 5)])


@pytest.fixture(scope="module")
def css() -> str:
    return (Path(report_module.__file__).resolve().parent / "templates" / "report.css").read_text(
        encoding="utf-8"
    )


@pytest.fixture(scope="module")
def js() -> str:
    return (Path(report_module.__file__).resolve().parent / "templates" / "report.js").read_text(
        encoding="utf-8"
    )


# --- DOM 구조 ------------------------------------------------------------------


def test_left_sidebar_and_mobile_sheet_are_gone(html: str, css: str, js: str):
    """사이드바는 CSS로 숨기는 게 아니라 마크업에서 제거한다."""
    for token in ("filterSidebar", "class=\"sidebar\"", "sheet-backdrop", "mobile-mini", "filter-shell"):
        assert token not in html, token
    # 남은 CSS/JS도 사이드바 구조를 참조하지 않는다.
    for token in (".sidebar", ".filter-shell", ".sheet-backdrop", ".mobile-mini"):
        assert token not in css, token
    for token in ("filterSidebar", "mobileFilterBtn", "mobileSearchBtn", "mobileTopBtn"):
        assert token not in js, token


def test_top_header_and_control_rows_exist(html: str):
    assert "<header class=\"report-header\">" in html
    assert "report-header__identity" in html
    assert "report-header__actions" in html
    assert "report-controls__primary" in html
    assert "report-controls__filters" in html
    assert "<main class=\"report-content\">" in html


def test_each_control_is_rendered_exactly_once(html: str):
    for control_id in ("searchInput", "sortSel", "topOnly", "favOnly", "themeBtn"):
        assert html.count(f'id="{control_id}"') == 1, control_id


def test_document_has_no_duplicate_ids(html: str):
    ids = re.findall(r'\sid="([^"]+)"', html) + re.findall(r"\sid='([^']+)'", html)
    assert len(ids) == len(set(ids)), [i for i in ids if ids.count(i) > 1]


def test_sector_and_topic_filters_live_in_labelled_filter_groups(html: str):
    # 인라인 CSS에도 같은 클래스명이 나오므로 마크업 쪽 속성 형태로 자른다.
    filters_block = html.split('<div class="report-controls__filters">')[1].split("</section>")[0]
    assert "data-sector-pill" in filters_block
    assert "data-topic-pill" in filters_block
    assert filters_block.count('class="filter-group"') == 2
    assert 'aria-labelledby="sectorFilterLabel"' in filters_block
    assert 'aria-labelledby="topicFilterLabel"' in filters_block


def test_status_readouts_are_present_for_results_and_saved(html: str):
    assert 'id="resultCount"' in html and 'aria-live="polite"' in html
    assert 'id="savedCount"' in html


# --- JavaScript 계약 ------------------------------------------------------------


def test_js_uses_stable_selectors_not_dom_position(js: str):
    """레이아웃이 바뀌어도 깨지지 않도록 id/data attribute만 쓴다."""
    assert "nth-child" not in js
    assert "parentElement.parentElement" not in js
    for hook in (
        "getElementById(\"searchInput\")",
        "getElementById(\"sortSel\")",
        "getElementById(\"topOnly\")",
        "getElementById(\"favOnly\")",
        "getElementById(\"themeBtn\")",
        "[data-sector-pill]",
        "[data-topic-pill]",
        "[data-card]",
        "[data-group]",
        "[data-clip]",
        "[data-load-more]",
    ):
        assert hook in js, hook


def test_pill_selection_state_is_not_colour_only(html: str, js: str, css: str):
    # chip은 이름(업권/주제명)이 고정되므로 aria-pressed로 선택 상태를 알리는 게 맞다.
    assert "aria-pressed='false'" in html and "aria-pressed='true'" in html
    assert 'setAttribute("aria-pressed"' in js
    # 선택된 chip에는 체크 표시가 함께 붙는다.
    assert ".pill.active::before" in css


# --- 그리드 --------------------------------------------------------------------


def test_top_and_sector_sections_share_the_grid_component(html: str):
    top_section = html.split("<section data-group id=\"sec-TOP\">")[1].split("</section>")[0]
    assert "<div class=\"grid\">" in top_section
    sector_section = html.split("<section data-group id='sec-대부'>")[1].split("</section>")[0]
    assert "<div class='grid'>" in sector_section
    # Top 섹션만 위계를 한 단계 높인다(카드 컴포넌트는 동일).
    assert "section-head section-head--top" in top_section


def _grid_columns_at(css: str, min_width: int | None) -> str:
    """지정한 breakpoint 블록 안의 .grid 열 정의."""
    if min_width is None:
        block = css.split("@media")[0]
    else:
        block = css.split(f"@media (min-width:{min_width}px){{")[1].split("\n}")[0]
    match = re.search(r"\.grid\{[^}]*grid-template-columns:([^;]+);", block)
    assert match, f"no .grid columns at {min_width}"
    return match.group(1).strip()


def test_grid_defines_five_four_three_two_one_columns(css: str):
    assert "minmax(0, 1fr)" in _grid_columns_at(css, None)  # 기본 1열
    assert _grid_columns_at(css, 640) == "repeat(2, minmax(0, 1fr))"
    assert _grid_columns_at(css, 960) == "repeat(3, minmax(0, 1fr))"
    assert _grid_columns_at(css, 1280) == "repeat(4, minmax(0, 1fr))"
    assert _grid_columns_at(css, 1600) == "repeat(5, minmax(0, 1fr))"


def test_shell_uses_full_width_with_a_readable_cap(css: str):
    shell = css.split(".report-shell{")[1].split("}")[0]
    match = re.search(r"width:min\(calc\(100% - (\d+)px\), (\d+)px\)", shell)
    assert match, shell
    gutter, cap = int(match.group(1)), int(match.group(2))
    assert gutter >= 24  # 좌우 최소 여백
    assert 1600 <= cap <= 2000  # 넓은 화면에서도 한 줄이 과도하게 길어지지 않는다


def test_no_fixed_pixel_widths_that_could_overflow_the_viewport(css: str):
    """그리드·카드·컨트롤 폭은 고정 px를 쓰지 않는다(모바일 가로 스크롤 방지)."""
    for selector in (".grid{", ".card{", ".report-content{", ".report-controls{"):
        rule = css.split(selector)[1].split("}")[0]
        assert not re.search(r"(?<!min-)(?<!max-)width:\s*\d+px", rule), selector
    assert "overflow-x:hidden" in css.split("body{")[1].split("}")[0]


# --- 카드 ----------------------------------------------------------------------


def _first_card(html: str) -> str:
    return "<article class='card'" + html.split("<article class='card'")[1].split("</article>")[0]


def test_card_keeps_the_information_hierarchy_order(html: str):
    card = _first_card(html)
    order = [
        card.index("class='title'"),
        card.index("meta-row--primary"),
        card.index("meta-row--topics"),
        card.index("summary-panel"),
        card.index("card__actions"),
    ]
    assert order == sorted(order), card


def test_card_actions_use_the_bottom_alignment_class(html: str, css: str):
    assert "class='actions card__actions'" in html
    assert "margin-top:auto" in css.split(".card__actions{")[1].split("}")[0]
    assert "flex-direction:column" in css.split(".card{")[1].split("}")[0]


def test_card_title_is_clamped_only_where_a_tooltip_can_reveal_it(html: str, css: str):
    """터치 기기(hover 없음)에서는 제목을 자르지 않는다.

    잘린 제목을 되살리는 수단이 링크의 `title` 툴팁뿐인데, 터치 브라우저는 hover
    툴팁을 띄우지 않는다. clamp를 hover 환경으로 제한하지 않으면 모바일 사용자는
    기사를 열지 않고는 나머지 제목을 볼 수 없다.
    """
    base_rule = css.split(".title a{")[1].split("}")[0]
    assert "line-clamp" not in base_rule, base_rule
    assert "overflow-wrap:anywhere" in base_rule

    hover_block = css.split("@media (hover: hover){")[1].split("\n}")[0]
    assert "-webkit-line-clamp:3" in hover_block.split(".title a{")[1].split("}")[0]

    # clamp가 걸리는 환경에서는 전체 제목을 title 속성으로 확인할 수 있어야 한다.
    card = _first_card(html)
    assert re.search(r"<a href='[^']*'[^>]*title='[^']*기사 1[^']*'[^>]*data-title>", card), card


def test_badges_have_distinct_visual_weights(html: str, css: str):
    card = _first_card(html)
    assert "badge badge--sector" in card
    assert "badge badge--topic" in card
    for modifier in ("--sector", "--top", "--soft", "--topic"):
        assert f".badge{modifier}{{" in css.replace(" ", ""), modifier


def test_soft_badges_keep_readable_contrast(css: str):
    """11px 배지 텍스트는 muted(연회색 배경에서 4.5:1 미만)를 쓰지 않는다."""
    soft_rule = css.split(".badge--soft{")[1].split("}")[0]
    assert "var(--text-secondary)" in soft_rule
    assert "var(--text-muted)" not in soft_rule
    # 관련도 단계는 opacity로 흐리게 만들지 않는다 — 텍스트·테두리 대비가 함께 떨어진다.
    for level in ("r-high", "r-med", "r-low"):
        rule = css.split(f".badge.{level}{{")[1].split("}")[0]
        assert "opacity" not in rule, level
        assert "font-weight" in rule, level


def test_article_text_stays_html_escaped(html: str):
    assert "기사 1 &lt;b&gt;제목&lt;/b&gt; &amp; 특수문자" in html
    assert "기사 1 <b>제목</b>" not in html


def test_toggle_buttons_keep_stable_accessible_names(html: str, js: str):
    """`aria-pressed` 토글은 이름을 고정하고 상태만 속성으로 알린다.

    이름까지 다음 동작으로 바꾸면 스크린리더가 "저장 해제, pressed"처럼 상태를
    거꾸로 읽는다. 반대로 이름이 동작을 설명하는 버튼(다크 모드)에는 aria-pressed를
    붙이지 않는다.
    """
    card = _first_card(html)
    assert "<button class='clip' type='button'" in card
    assert "aria-label='기사 저장'" in card and "aria-pressed='false'" in card

    # 설명 주석에는 속성명이 나올 수 있으므로 실제 호출 형태로 검사한다.
    fav_fn = js.split("function paintFavButton(btn, on){")[1].split("\n  }")[0]
    assert 'setAttribute("aria-pressed"' in fav_fn
    assert 'setAttribute("aria-label"' not in fav_fn, fav_fn  # 이름은 렌더 시점에 고정된다

    # 다크 모드 버튼은 라벨이 '다음 동작'이므로 상태 속성을 두지 않는다.
    theme_btn_tag = html.split('id="themeBtn"')[1].split(">")[0]
    assert "aria-pressed" not in theme_btn_tag, theme_btn_tag
    theme_fn = js.split("function applyThemeLabel(theme){")[1].split("\n  }")[0]
    assert 'setAttribute("aria-pressed"' not in theme_fn, theme_fn
    assert 'setAttribute("aria-label"' in theme_fn


# --- 색상 토큰 / 다크 모드 -------------------------------------------------------


SEMANTIC_TOKENS = (
    "--page-bg",
    "--surface",
    "--surface-subtle",
    "--text-primary",
    "--text-secondary",
    "--text-muted",
    "--border",
    "--border-strong",
    "--accent",
    "--accent-hover",
    "--accent-soft",
)


def test_semantic_tokens_are_defined_for_light_and_dark(css: str):
    light = css.split(":root{")[1].split("\n}")[0]
    dark = css.split('html[data-theme="dark"]{')[1].split("\n}")[0]
    for token in SEMANTIC_TOKENS:
        assert f"{token}:" in light, token
        assert f"{token}:" in dark, token


def test_dark_mode_separates_page_surface_and_border(css: str):
    dark = css.split('html[data-theme="dark"]{')[1].split("\n}")[0]
    values = dict(re.findall(r"(--[a-z-]+):\s*(#[0-9a-f]{6});", dark))
    assert values["--page-bg"] != values["--surface"]
    assert values["--surface"] != values["--surface-subtle"]
    assert values["--border"] != values["--surface"]


def test_focus_visible_style_exists_and_is_theme_independent(css: str):
    focus_rule = css.split(":focus-visible{")[1].split("}")[0]
    assert "outline:" in focus_rule
    # outline 색은 테마별 토큰이라 라이트/다크 모두에서 보인다.
    assert "var(--focus-ring)" in focus_rule
    assert "--focus-ring:" in css.split(":root{")[1].split("\n}")[0]


def test_reduced_motion_is_respected(css: str):
    assert "@media (prefers-reduced-motion: reduce)" in css


# --- 마크다운 / 이메일 -----------------------------------------------------------


def test_markdown_never_leaks_web_layout_classes():
    md = render_markdown(BASE, [_tagged(1)], [("연체", 3)])
    for token in ("report-shell", "report-header", "grid", "card__actions", "summary-panel", "<div"):
        assert token not in md, token
    assert md.startswith("# 금융권 일일 언론동향")


def test_markdown_fallback_html_page_is_untouched_by_the_web_layout(tmp_path: Path):
    """이메일/마크다운 fallback 페이지는 light.css의 단순 레이아웃을 그대로 쓴다."""
    from src.pipeline.report import write_report

    paths = write_report(BASE, "# 제목\n\n- 항목", tmp_path)
    page = paths["html"].read_text(encoding="utf-8")
    for token in ("report-shell", "report-controls", ".grid{", "data-card"):
        assert token not in page, token
    assert "<div class='wrap'>" in page


def test_every_article_of_a_large_cluster_can_be_opened():
    item = _tagged(1)
    item.article.cluster_size = 80
    item.article.related_articles = [
        {"title": f"관련 {n}", "link": f"https://rel.example.com/{n}", "press": "언론사"} for n in range(77)
    ] + [
        {"title": "같은 링크 다른 제목", "link": "https://rel.example.com/3", "press": "언론사"},
        {"title": "링크 없는 기사", "link": "", "press": ""},
    ]
    page = render_html(BASE, [item], [])
    card = page.split("<article class='card'")[1].split("</article>")[0]

    links = re.findall(r"href='(https://rel\.example\.com/\d+)'", card)
    assert len(links) == len(set(links)) == 77
    opened, folded = card.split("<details class='related-more'>")
    assert opened.count("https://rel.example.com/") == 5
    assert "<summary>나머지 73건</summary>" in folded
    assert "링크 없는 기사" in folded and "같은 링크 다른 제목" not in card
    assert "rel.example.com" not in render_markdown(BASE, [item], [])


def test_five_related_articles_need_no_fold():
    item = _tagged(1)
    item.article.cluster_size = 6
    item.article.related_articles = [
        {"title": f"관련 {n}", "link": f"https://rel.example.com/{n}", "press": ""} for n in range(5)
    ]
    assert "<details class='related-more'>" not in render_html(BASE, [item], [])


# --- 업권을 정하지 못한 이슈의 접은 목록 (docs/plans/show-hidden-issues.md U1) ---


def _unsorted(idx: int, size: int = 1) -> TaggedArticle:
    item = _tagged(idx, sector="기타", topics=[])
    item.article.relevance_score = 1
    item.article.cluster_size = size
    return item


def _titles(items: list[TaggedArticle]) -> list[str]:
    return [item.article.title for item in items]


def test_cards_and_folded_list_together_hold_every_issue():
    items = [_tagged(1, sector="은행"), *(_unsorted(i) for i in range(100, 200))]
    items += [_tagged(i, sector="기타") for i in range(200, 215)]  # 고신뢰 기타도 10건만 카드가 된다
    page = render_html(BASE, items, [])
    cards, folded = page.split("<details class='folded'")
    top_and_sector_cards = cards.split('id="sec-TOP"')[1].split("<section data-group id='sec-", 1)[1]
    assert top_and_sector_cards.count("<article class='card'") == 11
    assert folded.count("<li data-folded-row") == 105
    assert "업권을 정하지 못한 이슈 <span id='foldedCount'>105</span>건" in folded
    assert all(f"기사 {i} &lt;b&gt;제목&lt;/b&gt; &amp; 특수문자" in folded for i in range(100, 200))
    assert "<b>제목" not in page
    assert "<details class='folded' open" not in page


def test_folded_list_is_ordered_by_article_count():
    items = [_unsorted(1), _unsorted(2, size=3), _unsorted(3, size=41)]
    assert _titles(report_module.folded_report_items(items)) == _titles([items[2], items[1], items[0]])
    page = render_html(BASE, items, [])
    assert "기사 41건" in page and "기사 1건" not in page


def test_folded_list_changes_nothing_else():
    shown = [_tagged(1), _tagged(2, sector="은행")]
    hidden = [_unsorted(9)]
    assert "id='foldedIssues'" not in render_html(BASE, shown, [])
    with_hidden = render_html(BASE, shown + hidden, [])
    start = with_hidden.index("<details class='folded'")
    end = with_hidden.index("</details>", start) + len("</details>")
    assert with_hidden[:start] + with_hidden[end:] == render_html(BASE, shown, [])
    assert render_markdown(BASE, shown + hidden, []) == render_markdown(BASE, shown, [])
    assert _titles(report_module.visible_report_items(shown + hidden)) == _titles(shown)


# --- 첫 화면의 열 줄 -------------------------------------------------------------


def test_ten_lines_come_before_search_and_lead_to_their_cards():
    items = [_tagged(n, sector=s) for n, s in enumerate(["대부", "은행", "저축은행", "보험"], 1)]
    items[1].article.cluster_size = 12
    items[2].article.previous_title = "어제 기사"
    page = render_html(BASE, items, [])
    lines = re.findall(r"<li data-top-line>.*?</li>", page)
    top = top_report_items(items)

    assert len(lines) == len(top) == 4
    assert page.index("class='top-lines'") < page.index('class="report-controls"')
    for rank, (line, item) in enumerate(zip(lines, top), 1):
        assert f"href='#top-{rank}'" in line and f">{item.sectors[0]}<" in line
        assert "&lt;b&gt;제목&lt;/b&gt; &amp;" in line and "<b>" not in line
        card = page.split(f"id='top-{rank}'")[1].split("</article>")[0]
        assert f"기사 {item.article.title.split()[1]} " in card
        assert ("12건 보도" in line) == (item is items[1])
        assert ("어제에 이어" in line) == (item is items[2])


def test_a_day_without_issues_has_no_lines():
    assert "class='top-lines'" not in render_html(BASE, [], [])


# --- 대부업을 언급한 기사 (docs/plans/sector-by-subject.md U2) ---


def _mention(idx: int, sector: str, *, size: int = 1) -> TaggedArticle:
    item = _unsorted(idx, size) if sector == "기타" else _tagged(idx, sector=sector)
    item.article.cluster_size = size
    item.article.mentions_lending = True
    return item


def test_mentions_close_the_lending_section_and_lead_to_cards_or_originals():
    lending = _mention(1, "대부")
    items = [lending, _mention(2, "은행", size=7), _mention(3, "기타"), _tagged(4, sector="보험")]
    page = render_html(BASE, items, [])
    section = page.split("id='sec-대부'")[1].split("</section>")[0]
    listed = section.split("id='lendingMentions'")[1]
    bank, unsorted = re.findall(r"<li>.*?</li>", listed)

    assert "본문에서 대부업을 언급한 기사 2건" in listed and " open" not in listed.split(">")[0]
    assert "href='#mention-1' data-to-card" in bank and ">은행<" in bank and "https://n.news.naver.com/2" in bank
    assert "#mention" not in unsorted and "업권 미정" in unsorted and "https://n.news.naver.com/3" in unsorted
    assert "&lt;b&gt;제목&lt;/b&gt;" in bank and "<b>" not in listed
    assert page.count("id='mention-1'") == 1
    assert page.split("id='mention-1'")[1].split("</article>")[0].count("기사 2 ")
    ids = re.findall(r"\bid=['\"]([^'\"]+)['\"]", page)
    assert len(ids) == len(set(ids))


def test_mentions_are_shown_also_on_a_day_without_lending_cards():
    page = render_html(BASE, [_mention(2, "은행")], [])
    assert "id='sec-대부'" not in page and page.count("id='lendingMentions'") == 1


def test_a_day_without_mentions_has_no_list_and_mail_text_never_has_one():
    assert "id='lendingMentions'" not in render_html(BASE, [_tagged(1), _tagged(2, sector="은행")], [])
    assert render_markdown(BASE, [_mention(2, "은행")], []) == render_markdown(BASE, [_tagged(2, sector="은행")], [])


# --- 비슷한 소식 -----------------------------------------------------------------


def _alike(count: int) -> list[TaggedArticle]:
    items = [_tagged(n, sector="대부" if n % 2 else "은행") for n in range(1, count + 1)]
    for n, item in enumerate(items, 1):
        item.article.title = f"파주경찰서, 연 3만6500% 이자 받은 불법 사금융 일당 검거 {'가나다라마바사아'[n - 1]}"
    return items


def _similar_blocks(page: str) -> list[str]:
    return re.findall(r"<details class='similar'>.*?</details>", page, re.S)


def test_similar_issues_link_to_cards_of_any_sector():
    page = render_html(BASE, _alike(8), [])
    blocks = _similar_blocks(page)
    assert len(blocks) == 16 and all(b.count("<li>") == 5 for b in blocks)  # 업권 카드 8장과 Top 사본 8장
    assert "비슷한 소식 5건" in blocks[0] and any("<span class='count'>은행" in b and "<span class='count'>대부" in b for b in blocks)
    assert not any("같은 소식" in b for b in blocks) and "다른 사건일 수 있습니다" in blocks[0]
    ids = re.findall(r"<article class='card' data-card id='([^']+)'", page)
    assert len(ids) == len(set(ids)) and set(re.findall(r"href='#(card-\d+)'", page)) <= set(ids)


def test_similar_issues_move_and_hide_no_card_and_may_fail(monkeypatch, caplog):
    items = [*_alike(4), _tagged(9, sector="보험")]
    cards = lambda page: re.findall(r"data-sector='([^']+)' data-top=(\d).*?data-title>([^<]+)<", page, re.S)  # noqa: E731
    linked = render_html(BASE, items, [])
    monkeypatch.setattr(report_module, "similar", lambda *_: 1 / 0)
    plain = render_html(BASE, items, [])
    assert _similar_blocks(linked) and not _similar_blocks(plain)
    assert cards(linked) == cards(plain) and "Similar issues skipped: ZeroDivisionError" in caplog.text


def test_similar_titles_are_not_read_as_titles_of_the_day():
    items = _alike(3)
    assert sorted(report_titles(render_html(BASE, items, []))) == sorted(i.article.title for i in items)

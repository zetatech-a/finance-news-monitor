"""어제에 이어진 소식 표시 (계획 show-hidden-issues U3). 표시만 붙고 이슈와 순서는 그대로다."""
from __future__ import annotations

import json
import logging
import socket
from datetime import datetime, timedelta

import pytest

from scripts import replay_stories
from src import run_daily
from src.config import KST
from src.pipeline import continuity
from src.pipeline.continuity import SameStory, gather, mark_continued, report_titles, same_news, similar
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


def cards(*titles: str, sizes: tuple[int, ...] = ()) -> list[tuple[str, list[str]]]:
    """같은 업권의 이슈를 모은 결과를 (카드 제목, 접힌 제목)으로. 무게가 그날 전체에서 나오므로 딴 소식을 섞는다."""
    items = [issue(title, n) for n, title in enumerate(titles, 1)]
    for item, size in zip(items, sizes):
        item.article.cluster_size = size
    other = [issue(t, 90 + n) for n, t in enumerate(("코스피 3% 급락 마감", "삼성생명 신상품 출시", "비트코인 반등에 거래량 증가", "환율 1500원 돌파"))]
    return [(c.article.title, [i.article.title for i in folded]) for c, folded in gather(items, SameStory([*items, *other]))]


def test_cards_of_one_story_become_one_and_none_is_lost():
    survey = ["대부업 대출잔액 13조9000억원…이용자·연체율 동반 증가", "대부업 대출잔액 14조 육박… 이용자 70% \"생활비 필요해서\"", "대부업 대출잔액 6%↑…이용자도 2만7천명 늘었다"]
    found = cards(*survey, "광주은행, 젊은 임원 8명 발탁", sizes=(2, 9, 1, 1))
    assert found[0][0] == survey[1] and set(found[0][1]) == {survey[0], survey[2]}  # 보도가 가장 많은 것이 카드
    assert found[1] == ("광주은행, 젊은 임원 8명 발탁", [])


@pytest.mark.parametrize("one, other", [
    ("[금융권 소식] KB국민은행ㆍ신한은행ㆍ새마을금고(12.21)", "[금융계 동향] 신한은행·새마을금고·KB국민은행"),
    ("[2026 금융지주 결산①] KB 이익 1위·신한 성장 선두", "[2026 금융지주 결산②] 우리은행 사고액 2843억"),
    ("노명문 대신저축은행 대표, 불법사금융 예방 캠페인 동참", "강진두 KB증권 대표, '사람 살리는 금융' 캠페인 동참"),
    ("수원팔달경찰서, 로맨스 스캠 피해 예방 하나은행 직원에 감사장 전달", "금천서, 보이스피싱 막은 신한은행 직원 2명에 감사장"),
    ("[단독] 은행 3곳 중 1곳, 연말 충당금 적립률 더 낮춘다", "신한은행, 충당금 적립률 회복세…남은 과제는 요주의여신"),
])
def test_alike_titles_of_other_stories_stay_apart(one, other):
    assert [folded for _, folded in cards(one, other)] == [[], []]


def test_an_issue_like_one_folded_title_only_is_not_drawn_in(monkeypatch):
    items = [issue(t, n) for n, t in enumerate("가나다라", 1)]
    for item, size in zip(items, (4, 3, 2, 1)):
        item.article.cluster_size = size
    alike = {frozenset("가나"), frozenset("가다"), frozenset("나라")}
    monkeypatch.setattr(SameStory, "same_card", lambda _, a, b: frozenset((a.article.title, b.article.title)) in alike)
    found = [(c.article.title, [i.article.title for i in f]) for c, f in gather(items, SameStory(items))]
    assert found == [("가", ["나", "다"]), ("라", [])]
    alike.add(frozenset("다라"))  # 접힌 이슈 둘과 같으면 그 카드에 접는다
    assert [c.article.title for c, _ in gather(items, SameStory(items))] == ["가"]


def test_the_replay_shows_gathered_titles_without_network_or_files(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "reports" / "_candidates"
    folder.mkdir(parents=True)
    (folder / "2026-12-31_candidates.csv").touch()
    made = ["우리은행 가계대출 금리 5% 돌파", "우리은행 가계대출 금리 5% 넘었다", "신한은행 퇴직연금 조직 신설"]
    items = [issue(t, n) for n, t in enumerate(made, 1)]
    monkeypatch.setattr(replay_stories, "CANDIDATES", folder)
    monkeypatch.setattr(replay_stories, "load_rows", lambda _: [])
    monkeypatch.setattr(replay_stories, "replay", lambda *_, **__: ([], items))
    monkeypatch.setattr(replay_stories, "ProcessPoolExecutor", InThisProcess)
    monkeypatch.setattr(replay_stories, "top_report_items", lambda _: [])  # 셋뿐이면 모두 Top 10이라 접지 않는다
    monkeypatch.setattr(socket, "socket", lambda *_, **__: pytest.fail("network"))
    monkeypatch.chdir(tmp_path)
    before = sorted(tmp_path.rglob("*"))
    assert replay_stories.main(["--days", "5"]) == 0
    out = capsys.readouterr().out
    assert " 은행 3 → 2" in out and f"  {made[0]}\n    - {made[1]}" in out and "1일, 카드 3 → 2" in out
    assert sorted(tmp_path.rglob("*")) == before


class InThisProcess:
    def __init__(self, *_):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    map = staticmethod(map)


def test_repeats_and_wrong_titles_are_counted_and_unclear_ones_are_not():
    story = {"가": 1, "나": 1, "다": 2, "라": "애매", "마": 1}
    n = replay_stories.count([("가", ["나", "다", "라"]), ("마", [])], story)
    assert (n.cards, n.repeats, n.folded, n.wrong, n.unsure_folded, n.unsure_cards) == (2, 1, 2, 1, 1, 0)
    assert replay_stories.judge([], []) == 1


def test_the_judged_cards_hold_titles_and_numbers_only():
    judged = json.loads(replay_stories.JUDGED.read_text(encoding="utf-8"))
    assert "사람 라벨이 아니다" in judged["note"]
    assert all(set(r) == {"date", "sector", "title", "story"} for r in judged["cards"])
    assert all(r["story"] == "애매" or isinstance(r["story"], int) for r in judged["cards"])
    assert len({*judged["tune"], *judged["check"], *judged["loan"]}) == sum(len(judged[k]) for k in ("tune", "check", "loan"))


def test_top_issues_stay_cards_and_come_first(monkeypatch):
    items = [issue(t, n) for n, t in enumerate("가나다", 1)]
    items[0].article.cluster_size = 9
    monkeypatch.setattr(SameStory, "same_card", lambda *_: True)
    found = gather(items, SameStory(items), [items[2], items[1]])
    assert [(c.article.title, [i.article.title for i in f]) for c, f in found] == [("다", ["가"]), ("나", [])]


def test_similar_issues_are_listed_both_ways_from_the_most_alike(monkeypatch):
    items = [issue(t, n) for n, t in enumerate("가나다라", 1)]
    alike = {frozenset("가나"): 0.3, frozenset("가다"): 0.9}
    key = lambda a, b: frozenset((a.article.title, b.article.title))  # noqa: E731
    monkeypatch.setattr(SameStory, "same_card", lambda _, a, b: key(a, b) in alike)
    monkeypatch.setattr(SameStory, "score", lambda _, a, b: alike[key(a, b)])
    names = lambda limit: {  # noqa: E731
        item.article.title: [i.article.title for i in near[id(item)]]
        for near in [similar(items, SameStory(items), limit)] for item in items if id(item) in near
    }
    assert names(5) == {"가": ["다", "나"], "나": ["가"], "다": ["가"]}
    assert names(1)["가"] == ["다"]

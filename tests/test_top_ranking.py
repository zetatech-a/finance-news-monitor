from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from src.pipeline.continuity import SameStory
from src.pipeline.normalize import Article
from src.pipeline.report import _coverage_score, _select_top_items, _top_rank_score, top_report_items, visible_report_items
from src.pipeline.tagger import TaggedArticle


def _mk(
    idx: int,
    title: str,
    *,
    sector: str = "은행",
    topics: list[str] | None = None,
    score: float = 8.0,
    cluster_id: str | None = None,
    publisher: str | None = None,
) -> TaggedArticle:
    article = Article(
        title=title,
        description=title,
        link=f"https://example.com/{idx}",
        originallink=None,
        naver_link=None,
        pub_date=datetime(2026, 6, 22, 12, 0) - timedelta(minutes=idx),
        query="test",
        relevance_score=score,
        cluster_id=cluster_id,
        cluster_size=2 if cluster_id else 1,
    )
    if publisher is not None:
        setattr(article, "press", publisher)
    return TaggedArticle(
        article=article,
        sectors=[sector],
        topics=topics or [],
        matched_keywords=[],
    )


def _titles(items: list[TaggedArticle]) -> list[str]:
    return [item.article.title for item in items]


def test_regulatory_and_risk_rank_above_low_value_items_with_similar_scores():
    items = [
        _mk(1, "다음주 한국은행 및 금융위·금감원 일정", sector="입법·정책", topics=["일정·브리핑"]),
        _mk(2, "칼럼 금리 인하 시기와 금융시장", sector="거시·시장", topics=["칼럼·오피니언"]),
        _mk(3, "은행권 사회공헌 캠페인 확대", sector="은행", topics=["업계동정·사회공헌"]),
        _mk(4, "금감원, 저축은행 검사 착수", sector="감독·제재", topics=["감독·제재"]),
        _mk(5, "SNS 얼굴 박제 불법추심 피해 확산", sector="대부", topics=["불법사금융"]),
    ]
    titles = _titles(_select_top_items(items, limit=5))
    assert titles.index("금감원, 저축은행 검사 착수") < titles.index("다음주 한국은행 및 금융위·금감원 일정")
    assert titles.index("SNS 얼굴 박제 불법추심 피해 확산") < titles.index("은행권 사회공헌 캠페인 확대")


def test_low_value_items_remain_visible_but_deprioritized_in_top_items():
    items = [
        _mk(1, "다음주 한국은행 및 금융위·금감원 일정", sector="입법·정책", topics=["일정·브리핑"], score=8.3),
        _mk(2, "은행권 사회공헌 캠페인 확대", sector="은행", topics=["업계동정·사회공헌"], score=8.3),
        _mk(3, "금감원, 저축은행 검사 착수", sector="감독·제재", topics=["감독·제재"], score=8.1),
    ]
    assert set(_titles(visible_report_items(items))) == set(_titles(items))
    top_titles = _titles(top_report_items(items, limit=3))
    assert top_titles[0] == "금감원, 저축은행 검사 착수"
    assert set(top_titles) == set(_titles(items))


def test_top_selection_is_deterministic_with_content_type_adjustments():
    items = [
        _mk(1, "금융 브리핑 NH농협은행·신협중앙회·새마을금고"),
        _mk(2, "저축은행 예금금리 4%대 재진입", sector="저축은행"),
        _mk(3, "금융위 금융권 제도개선 방안 발표", sector="입법·정책", topics=["정책·제도개선"]),
    ]
    assert _titles(top_report_items(items, limit=3)) == _titles(top_report_items(list(reversed(items)), limit=3))


def test_unknown_regulatory_risk_ranks_above_stock_promo_with_similar_score():
    regulatory = _mk(
        1, "불법사금융 피해 확산 금감원 제재 착수", sector="감독·제재", topics=["불법사금융"], score=8.0
    )
    regulatory.article.link = "https://news.naver.com/main/read.naver?oid=1"
    promo = _mk(
        2, "특징주 은행주 급등 투자자 관심", sector="은행", topics=["증시·시장시황"], score=8.0, publisher="증권속보"
    )

    assert _titles(top_report_items([promo, regulatory], limit=2))[0] == regulatory.article.title


def test_major_finance_hard_news_ranks_above_unknown_low_information():
    hard_news = _mk(
        1, "저축은행 건전성 점검 강화", sector="저축은행", topics=["건전성"], score=8.0, publisher="매일경제"
    )
    low_info = _mk(2, "오늘의 금융 브리핑 모음", sector="저축은행", topics=["일정·브리핑"], score=8.0)
    low_info.article.link = "https://news.naver.com/main/read.naver?oid=2"

    assert _titles(top_report_items([low_info, hard_news], limit=2))[0] == hard_news.article.title

def test_cluster_title_dedupe_is_preserved():
    items = [
        _mk(1, "금감원 은행권 검사 착수", sector="감독·제재", cluster_id="same"),
        _mk(2, "금감원 은행권 검사 확대", sector="감독·제재", cluster_id="same"),
        _mk(3, "대부 불법추심 단속", sector="대부"),
    ]
    tops = top_report_items(items, limit=10)
    assert len(tops) == 2
    assert sum(1 for item in tops if item.article.cluster_id == "same") == 1


def test_only_low_value_items_still_fill_top_items():
    items = [
        _mk(1, "다음주 한국은행 및 금융위·금감원 일정", sector="입법·정책", topics=["일정·브리핑"]),
        _mk(2, "칼럼 금리 인하 시기와 금융시장", sector="거시·시장", topics=["칼럼·오피니언"]),
        _mk(3, "은행권 사회공헌 캠페인 확대", sector="은행", topics=["업계동정·사회공헌"]),
    ]
    assert len(top_report_items(items, limit=10)) == 3


# --- 같은 소식은 한 자리 (docs/plans/top-ten-worth-reading.md U1) ---------------


def _related(item: TaggedArticle, *titles: str) -> TaggedArticle:
    item.article.related_articles = [{"title": t, "link": f"https://example.com/r/{n}"} for n, t in enumerate(titles)]
    return item


OTHERS = ["보험사 후순위채 발행 잇따라", "카드론 잔액 석 달째 감소", "증권사 유동성 비율 규제 확대", "캐피탈채 스프레드 축소"]


def test_the_same_news_split_into_two_issues_takes_one_place():
    items = [
        _related(_mk(1, "금감원, 디지털금융보안국 신설...금융권 해킹 총력 대응", sector="감독·제재", score=9.0),
                 "금감원, 금융보안 전담국 신설…민생특사경 준비단도 출범"),
        _mk(2, "금감원, 보안 전담국·민생특사경준비단 신설… 포용금융 조직도 마련", sector="감독·제재", score=8.9),
        *(_mk(10 + n, t, sector=s) for n, (t, s) in enumerate(zip(OTHERS, ("보험", "여전", "IB·자본시장", "여전")))),
    ]
    titles = _titles(_select_top_items(items, limit=4))
    assert items[0].article.title in titles
    assert items[1].article.title not in titles  # 대표 제목끼리는 다르지만 묶인 기사 제목이 같은 소식이다
    assert items[1].article.title in _titles(_select_top_items(items, limit=4, once=False))


def test_different_news_on_one_topic_keeps_both_places():
    pairs = [
        ("불법사금융업자 탈세까지 잡는다…공정위·금융위·국세청·금감원 공조", "불법사금융 향하는 취약계층… 대출 거절부터 위기 포착"),
        ("은행 부동산PF 신용공여 20% 한도 확정…2027년 1월부터 시행", "부동산 PF 수치 개선 착시…? 내년 저축은행 더 어려워질 이유"),
        ("금감원, 저축은행 검사 착수", "금감원, 보험사 불완전판매 제재"),
    ]
    for one, other in pairs:
        items = [_mk(1, one, sector="대부", score=9.0), _mk(2, other, sector="은행", score=8.9),
                 *(_mk(10 + n, t, sector="보험") for n, t in enumerate(OTHERS))]
        assert {one, other} <= set(_titles(_select_top_items(items, limit=3))), one


def test_the_same_number_or_body_tells_the_same_news_in_other_words():
    noise = [_mk(20 + n, t, sector="보험", score=1.5) for n, t in enumerate(OTHERS)]
    one = _mk(1, "이창용 전 한은 총재, 지방 이전에 우려…\"한은, 금융 중심지에 있어야\"", sector="은행", score=9.0)
    body = _mk(2, "지방 가도 걱정인 한국은행·금감원…이전비 2조원 어쩌나", sector="은행", score=8.9)
    titles = _titles(_select_top_items([one, body, *noise], limit=3))
    assert (one.article.title in titles) != (body.article.title in titles)
    count = _mk(1, "해외 코인거래소 제동…FIU, 9곳 접속차단 요청", sector="은행", score=9.0)
    again = _mk(2, "미신고 코인거래소 9곳 추가 적발…국내 이용자 접속 제한", sector="은행", score=8.9)
    unlike = _mk(3, "저축은행 9곳 새 대표 선임", sector="은행", score=8.8)  # 수만 같고 다른 소식이다
    titles = _titles(_select_top_items([count, again, unlike, *noise], limit=3))
    assert (count.article.title in titles) != (again.article.title in titles)
    assert unlike.article.title in titles


def test_the_same_news_fills_the_list_only_when_nothing_else_is_left():
    items = [_mk(n, f"금감원, 디지털금융보안국 신설 {n}보", sector="감독·제재", score=9.0 - n / 10) for n in range(1, 5)]
    items.append(_mk(9, "카드론 잔액 석 달째 감소", sector="여전", score=5.0))
    titles = _titles(_select_top_items(items, limit=10))
    assert titles[:2] == ["금감원, 디지털금융보안국 신설 1보", "카드론 잔액 석 달째 감소"]
    assert len(titles) == 5


def test_an_issue_without_related_articles_or_title_does_not_stop_the_list():
    odd = _mk(1, "", score=9.0)
    odd.article.related_articles = None
    plain = _related(_mk(2, "카드론 잔액 석 달째 감소"), None, "")
    assert _titles(_select_top_items([odd, plain], limit=10)) == ["카드론 잔액 석 달째 감소"]


def test_the_judged_places_are_mostly_told_apart_by_the_titles_alone():
    """실제 Top 10 14일의 대표 제목만으로도 잘못 빼는 자리가 없다. 묶인 제목까지 본 값은 replay_top10이 잰다."""
    from src.pipeline.continuity import SameStory

    path = Path(__file__).parent / "fixtures" / "top10_wasted.json"
    days = json.loads(path.read_text(encoding="utf-8"))["days"]
    assert (sum(len(d["same"]) for d in days.values()), sum(len(d["notice"]) for d in days.values())) == (24, 7)
    caught, wrong = 0, []
    for day in days.values():
        items, kept = [_mk(n, t) for n, t in enumerate(day["titles"], 1)], []
        stories = SameStory(items)
        for n, item in enumerate(items, 1):
            if any(stories.same(item, other) for other in kept):
                caught += str(n) in day["same"]
                if str(n) not in day["same"]:
                    wrong.append(item.article.title)
            else:
                kept.append(item)
    assert caught >= 12 and not wrong


def test_a_notice_takes_a_place_only_when_nothing_else_is_left():
    news = [_mk(n, f"{name} 연체율 {n}.{n}% 공시", sector=sector, score=3.0) for n, (name, sector) in enumerate(
        [("가나은행", "은행"), ("다라저축은행", "저축은행"), ("마바캐피탈", "여전")], 1
    )]
    notices = [
        _mk(11, "[사고] 2026 금융증권대상 시상식 개최", sector="보험", score=25.0),
        _mk(12, "[다음주 한국은행 및 금융위·금감원 일정]", sector="대부", score=25.0),
    ]
    assert set(_titles(_select_top_items(news + notices, limit=3))) == set(_titles(news))
    assert set(_titles(_select_top_items(news + notices, limit=5))[3:]) == set(_titles(notices))


def test_more_coverage_counts_beyond_five_reports_but_never_beats_relevance():
    scores = [_coverage_score(n) for n in (0, 1, 5, 6, 15, 30, 80, 5000)]
    assert scores[0] == scores[1] == 0.28 and abs(scores[2] - 1.4) < 1e-9
    assert scores[1:7] == sorted(scores[1:7]) and scores[3] > scores[2]
    assert scores[-1] == 3.0

    wide = _mk(1, "은행 신용대출 상품 개편", score=20.0)
    wide.article.cluster_size = 5000
    relevant = _mk(2, "카드사 신용대출 상품 개편", score=23.0)
    assert _top_rank_score(relevant) > _top_rank_score(wide)


def test_a_little_less_alike_is_the_same_news_only_with_a_word_of_its_own(monkeypatch):
    one = _mk(1, "4대 금융지주 내년 조직개편 키워드")
    other = _mk(2, "금융권 조직개편 마무리")
    apart = _mk(3, "금리 상승에 건전성 부담")
    third = _mk(4, "연체율 상승에 건전성 관리")
    monkeypatch.setattr(SameStory, "score", lambda self, a, b: 0.21)
    stories = SameStory([one, other, apart, third])
    assert stories.same(one, other)
    assert not stories.same(apart, third)  # "상승" is in any financial headline
    monkeypatch.setattr(SameStory, "score", lambda self, a, b: 0.19)
    assert not stories.same(one, other)

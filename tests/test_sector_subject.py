"""첫 업권은 기사가 다루는 업권이다 (계획 sector-by-subject U1). 제목과 요약은 만든 것이거나 짧게 줄인 것이다."""
import json
from datetime import datetime
from pathlib import Path

import pytest
import yaml

from scripts import replay_sectors
from src.pipeline.normalize import Article
from src.pipeline.tagger import tag_articles

TAXONOMY = yaml.safe_load(Path("queries.yml").read_text(encoding="utf-8"))


def primary(title: str, summary: str, **options) -> str:
    article = Article(title=title, description=summary, link="https://example.com/1", originallink=None, naver_link=None,
                      pub_date=datetime(2026, 12, 30, 9), query="시험")
    return tag_articles([article], TAXONOMY["sectors"], TAXONOMY["topics"], **options)[0].sectors[0]


PASSING = (
    ("금감원, 부서장 22명 승진", "불법사금융·보이스피싱 등 민생금융범죄를 직접 수사한다."),
    ("[오늘의 주요일정] 금융·증권", "12:00 상반기 대부업 실태조사 결과. 15:00 새도약기금 대부업권 간담회 개최"),
    ("외국인 불법 배달업 집중단속", "경찰은 명의도용과 계좌 부정 사용, 불법 사금융 등 연계 범죄 수사를 강화한다."),
    ("안성시, 새해 달라지는 부서 안내", "민원과에 팀이 생겨 담배소매와 대부업, 통신판매를 맡는다."),
    ("대통령 '345 비전' 실현 가능성", "디지털 성범죄와 부동산 불법행위, 불법 사금융, 지역 유착 비리를 점검했다."),
    ("리플 담보 대출 시작", "일본 거래소가 대부업 등록을 마치고 엔화 대출을 내놓는다."),
)


@pytest.mark.parametrize("title, summary", PASSING)
def test_a_story_that_only_mentions_lending_goes_elsewhere(title, summary):
    assert primary(title, summary) != "대부"
    assert primary(title, summary, by_subject=False) == "대부"  # 앞 규칙


@pytest.mark.parametrize("title, summary", [
    ("금감원, 대부업체 검사 착수", "대부업체 두 곳을 검사한다."),
    ("이억원 \"불법사금융 내몰림 막겠다\"", "금융위원장이 전통시장을 찾았다."),
    ("우수업체 '중복담보' 파장", "저축은행이 실태를 살핀다. 대부업권 자금이 마르고 있다."),
    ("미등록 대부 특별 수사", ""),
    ("테크대부·유미캐피탈대부 법정관리", "대부업체 두 곳이 회생을 신청했다."),
    ("휴가 첫날 숨진 병장", "온라인 대부업체 관계자라는 사람이 대부업 등록번호가 없다고 했다. 사채업자의 협박도 있었다."),
])
def test_a_story_about_lending_stays(title, summary):
    assert primary(title, summary) == "대부"


def test_an_unlawful_loan_contract_is_not_a_lease_of_public_land():
    story = ("휴가 첫날 숨진 군인", "개정 대부업법은 반사회적 대부계약의 원금과 이자를 무효로 본다. 미등록 대부업자가 사채를 썼다며 협박했다.")
    assert primary(*story) == "대부"
    assert primary("공유재산 대부계약 체결", "시가 토지 대부 신청을 받는다.") != "대부"


def test_corporate_bonds_are_not_private_loans():
    assert primary("기업 자금 조달 점검", "회사채와 공모사채, 사모사채 발행이 줄었다. 회사채 금리가 올랐다. 사모사채도 같다.") != "대부"


def rows():
    made = [("대부업체 3곳 회생 신청", "대부업체가 회생을 신청했다."), *PASSING]
    return [{"title": t, "summary": s, "url": f"https://example.com/{n}", "keep": "1", "score": "12", "prob": "0.9"} for n, (t, s) in enumerate(made)]


def test_the_replay_shows_what_moved_and_loses_no_story(tmp_path, monkeypatch):
    path = tmp_path / "2026-12-30_candidates.csv"
    path.touch()
    monkeypatch.setattr(replay_sectors, "load_rows", lambda _: rows())
    day = replay_sectors.replay_day(path)
    assert day.lost == 0
    assert sum(i.sector == "대부" for i in day.before) == len(rows())
    assert [i.title for i in day.after if i.sector == "대부"] == ["대부업체 3곳 회생 신청"]


def test_the_judged_list_holds_no_article_text():
    judged = json.loads(replay_sectors.JUDGED.read_text(encoding="utf-8"))
    assert "사람 라벨이 아니다" in judged["note"]
    assert {frozenset(r) for r in judged["issues"]} == {frozenset(("date", "title", "was", "about"))}
    assert {r["about"] for r in judged["issues"]} == {"대부", "아님", "애매"}


def test_the_measure_counts_both_ways(monkeypatch, tmp_path, capsys):
    issue = replay_sectors.Issue
    listed = [("가", "대부", "대부"), ("나", "대부", "아님"), ("다", "은행", "대부")]
    file = tmp_path / "judged.json"
    file.write_text(json.dumps({"issues": [{"date": "2026-12-30", "title": t, "was": w, "about": a} for t, w, a in listed]}), encoding="utf-8")
    monkeypatch.setattr(replay_sectors, "JUDGED", file)
    day = replay_sectors.Day("2026-12-30", [issue(t, "", w, True) for t, w, _ in listed],
                             [issue("가", "", "대부", True), issue("나", "", "은행", True), issue("다", "", "대부", True)], 0)
    assert replay_sectors.judge([day]) == 0
    out = capsys.readouterr().out
    assert "앞 규칙: 대부 2건 가운데 틀림 1 (50%), 진짜 대부 2건 가운데 대부가 아닌 것 1 (50%)" in out
    assert "지금 규칙: 대부 2건 가운데 틀림 0 (0%), 진짜 대부 2건 가운데 대부가 아닌 것 0 (0%)" in out
    assert replay_sectors.judge([]) == 1


def test_a_mention_is_kept_after_the_extractive_summary_replaces_the_text():
    article = Article(title="금감원, 부서장 22명 승진", description="불법사금융·보이스피싱 등 민생금융범죄를 수사한다.",
                      link="https://example.com/1", originallink=None, naver_link=None, pub_date=datetime(2026, 12, 30, 9), query="시험")
    other = Article(title="코스피 상승 마감", description="외국인이 샀다. 회사채 금리도 내렸다.", link="https://example.com/2",
                    originallink=None, naver_link=None, pub_date=datetime(2026, 12, 30, 9), query="시험")
    assert article.mentions_lending is None
    tag_articles([article, other], TAXONOMY["sectors"], TAXONOMY["topics"])
    assert (article.mentions_lending, other.mentions_lending) == (True, False)
    article.description, other.description = "부서장 22명이 승진했다.", "대부업체 주가도 올랐다."
    tag_articles([article, other], TAXONOMY["sectors"], TAXONOMY["topics"])
    assert (article.mentions_lending, other.mentions_lending) == (True, False)


def test_silent_titles_are_estimated_from_the_judged_sample(monkeypatch, tmp_path, capsys):
    judged = tmp_path / "judged.json"
    judged.write_text(json.dumps({"issues": [
        {"date": "d", "sector": "은행", "title": "가", "about": "아님"}, {"date": "d", "sector": "은행", "title": "나", "about": "애매"}]}), encoding="utf-8")
    monkeypatch.setattr(replay_sectors, "SILENT_JUDGED", judged)
    rows = [("d", "은행", "가", True), ("d", "은행", "나", True), ("d", "은행", "은행 다", False), ("d", "은행", "은행 라", False)]
    assert replay_sectors.show_silent(rows) == 0
    out = capsys.readouterr().out
    assert "은행\t4\t2\t50%\t1/1/0\t25.0% (50.0%)" in out and "여전\t0\t0\t0%\t0/0/0\t판정 없음" in out


def test_the_silent_sample_holds_titles_and_verdicts_only():
    issues = json.loads(replay_sectors.SILENT_JUDGED.read_text(encoding="utf-8"))["issues"]
    assert len(issues) == 153 and {r["about"] for r in issues} == {"맞음", "아님", "애매"}
    assert all(set(r) == {"date", "sector", "title", "about"} for r in issues)

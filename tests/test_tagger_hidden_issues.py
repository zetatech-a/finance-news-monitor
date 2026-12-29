"""업권을 못 정하던 큰 이슈가 제 업권에 놓이는지 (docs/plans/show-hidden-issues.md U2)."""
import json
from datetime import datetime
from pathlib import Path

import pytest
import yaml

from src.pipeline.normalize import Article
from src.pipeline.tagger import tag_articles

ISSUES = json.loads(
    (Path(__file__).parent / "fixtures" / "hidden_large_issues.json").read_text(encoding="utf-8")
)["issues"]
SECTORS = yaml.safe_load((Path(__file__).parents[1] / "queries.yml").read_text(encoding="utf-8"))["sectors"]


def sector(title: str, description: str = "") -> str:
    article = Article(title, description, "https://n.example/1", None, None, datetime(2026, 12, 25), "금융")
    (item,) = tag_articles([article], SECTORS)
    return item.sectors[0]


def test_most_large_issues_with_a_clear_sector_get_it():
    clear = [i for i in ISSUES if i["expected"] not in (None, "기타")]
    wrong = [(i["title"], sector(i["title"]), i["expected"]) for i in clear if sector(i["title"]) != i["expected"]]
    assert len(clear) >= 20
    assert len(wrong) <= len(clear) * 0.2, wrong


@pytest.mark.parametrize("title", [i["title"] for i in ISSUES if i["expected"] == "기타"])
def test_an_issue_outside_finance_stays_without_a_sector(title):
    assert sector(title) == "기타"


@pytest.mark.parametrize("title", [
    "금감원 사칭 전화에 속아 5천만원 잃은 60대",
    "토큰증권 말고 유가증권 신고서란",
    "스테이블코인 발행, 은행 예금 대신할까",
    "투자은행 출신 작가의 대출 이야기",
    "농협경제지주 직원들, 보리 수매 지원",
    "비은행 예금 작년보다 449조 늘어",
    "자본성증권 의존도 줄인 KB라이프",
])
def test_one_word_alone_is_not_a_sector(title):
    assert sector(title) in ("기타", "디지털자산", "IB·자본시장")


def test_a_sector_found_by_the_score_is_not_changed():
    assert sector("삼성증권 해킹에 가상자산 거래소 빗썸도 비상") == "디지털자산"


def test_the_size_of_self_employed_debt_is_about_the_economy():
    assert sector("자영업자 빚 1천100조 육박…60%는 다중채무자") == "거시·시장"

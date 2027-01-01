"""제목으로 같은 소식인지 알아본다.

- 어제 보고서에 이미 나온 소식(`mark_continued`): 표시만 하고 이슈·순서는 바꾸지 않는다.
- 묶기가 갈라놓은 같은 소식(`SameStory`): Top 10이 한 자리만 주는 데 쓴다.
- 제목이 비슷한 카드끼리 서로 잇기(`similar`): 카드에 「비슷한 소식」으로 보인다. 카드를 옮기거나 접지 않는다.
- 업권 자리의 같은 소식을 카드 하나로(`gather`): 새 날에서 자주 틀려 보고서에는 쓰지 않는다. `scripts/replay_stories.py`가 보인다.
"""
from __future__ import annotations

import logging
import math
import re
from collections import Counter
from collections.abc import Sequence
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

from src.pipeline.tagger import TaggedArticle

logger = logging.getLogger(__name__)

SAME_NEWS_THRESHOLD = 0.45
# 묶인 기사 제목끼리 가장 비슷한 짝으로 견주므로 대표 제목 하나씩만 견주는 위 기준보다 낮다.
# 실제 Top 10 14일로 고른 값이다: python -m scripts.replay_top10 --days 14 --sweep
SAME_STORY_THRESHOLD = 0.24
# 대표 제목 둘에 그 소식만의 말("조직개편")이 함께 있으면 이만큼만 비슷해도 같은 소식으로 본다.
SAME_WORD_THRESHOLD = 0.2
# 대표 제목에 같은 수("174곳")가 있으면 이만큼만 비슷해도 같은 소식으로 본다.
SAME_NUMBER_THRESHOLD = 0.1

_NUMBER = re.compile(r"\d[\d,.]*(?:조|억|만|천|곳|건|명|개|%|배)")
# 제목에 나오는 이름 -> 하나로 부르는 이름
_BODIES = {
    "한국은행": "한은", "한은": "한은", "금융감독원": "금감원", "금감원": "금감원", "금융위원회": "금융위", "금융위": "금융위",
    "금융정보분석원": "fiu", "fiu": "fiu", "예금보험공사": "예보", "예보": "예보", "국책은행": "국책은행", "국세청": "국세청",
    "공정위": "공정위", "서금원": "서금원", "새도약기금": "새도약기금", "닥사": "닥사",
    "신협": "신협", "농협": "농협", "새마을금고": "새마을금고",
}
# 어느 금융 기사에나 나와서 두 제목에 함께 있어도 같은 소식이라는 근거가 되지 않는 말
_COMMON = (
    "금융", "은행", "저축은행", "대부업", "가상자산", "불법사금융", "당국", "정부", "감독", "규제", "제재", "관리", "대출", "투자",
    "시장", "건전성", "부실", "위험", "우려", "강화", "추진", "확대", "대응", "내년", "올해", "이번", "다음", "주요", "일정", "상승", "하락",
)

# 아래는 업권 자리의 카드를 모을 때만 쓰는 기준이다(`SameStory.same_card`, `gather`). 카드를 접으면 그 제목이 눈에
# 덜 띄므로 잘못 모으지 않는 쪽으로 맞췄다. 값은 판정한 카드로 골랐다: python -m scripts.replay_stories --judged tune
SAME_CARD_THRESHOLD = 0.2
# 다른 말 둘, 또는 같은 기관과 말 하나가 함께 있을 때
CARD_WORDS_THRESHOLD = 0.14
# 한 은행의 소식과 은행권 전체의 소식은 말이 겹쳐도 다른 일이 많다("신한은행 충당금" ↔ "은행 3곳 중 1곳 충당금")
ONE_BANK_THRESHOLD = 0.25
# 서로 다른 은행의 소식이거나, 사람·지점마다 따로 있는 일일 때
OTHER_PARTY_THRESHOLD = 0.35

# 여러 회사의 소식을 한 기사에 모은 단신은 어느 카드와도 같은 소식이 아니다.
_DIGEST = re.compile(r"^\s*\[[^\]]*(?:동향|소식|이모저모|풍향계|NOW|오늘의|브리핑)[^\]]*\]")
_INSTALMENT = re.compile(r"^\s*\[([^\]]*?)\s*([①-⑳])")  # 연재의 회차
_EACH_ONE = re.compile(r"캠페인|동참|사람 살리|감사장|표창|이벤트|협약|MOU")
_BANK = re.compile(r"(신한|국민|하나|우리|농협|기업|산업|수협|제일|씨티|카카오|케이|토스|광주|전북|제주|부산|경남|수출입|아이엠)\s?(?:은행|뱅크)")
_IDIOM = {"뿌리", "뽑는"}


class _Titles(HTMLParser):
    """보고서의 카드 제목(`data-title`)과 접은 목록의 줄 제목을 모은다."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.titles: list[str] = []
        self._text: list[str] | None = None
        self._end = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        names = {name for name, _ in attrs}
        if tag == "a" and "data-title" in names:
            self._text, self._end = [], "a"
        elif tag == "li" and "data-folded-row" in names:
            self._text, self._end = [], "span"
        elif self._end == "span" and tag == "span":
            self._close()  # 제목 뒤의 언론사·기사 수

    def handle_endtag(self, tag: str) -> None:
        if self._text is not None and tag == self._end:
            self._close()

    def handle_data(self, data: str) -> None:
        if self._text is not None:
            self._text.append(data)

    def _close(self) -> None:
        title = " ".join("".join(self._text or []).split())
        if title:
            self.titles.append(title)
        self._text, self._end = None, ""


def report_titles(html: str) -> list[str]:
    parser = _Titles()
    parser.feed(html)
    return list(dict.fromkeys(parser.titles))


def _grams(title: str) -> set[str]:
    text = re.sub(r"[^0-9a-z가-힣]", "", title.lower())
    return {text[i : i + 2] for i in range(len(text) - 1)}


def _weigh(titles: set[str]) -> tuple[dict[str, set[str]], dict[str, float], dict[str, float]]:
    """제목마다 두 글자 조각, 조각마다 무게(흔할수록 가볍다), 제목마다 길이."""
    grams = {title: _grams(title) for title in titles}
    counts = Counter(gram for found in grams.values() for gram in found)
    weight = {gram: (math.log((1 + len(grams)) / (1 + n)) + 1) ** 2 for gram, n in counts.items()}
    norm = {title: math.sqrt(sum(weight[g] for g in found)) for title, found in grams.items()}
    return grams, weight, norm


def issue_titles(item: TaggedArticle) -> list[str]:
    """이슈의 대표 제목과 묶인 기사 제목."""
    related = item.article.related_articles if isinstance(item.article.related_articles, list) else []
    found = [item.article.title, *(r.get("title") for r in related if isinstance(r, dict))]
    return list(dict.fromkeys(title for t in found if (title := " ".join(str(t or "").split()))))


def _named(title: str) -> tuple[set[str], set[str], set[str]]:
    """제목에 나온 기관, 수, 그 밖의 말(앞 두세 글자)."""
    text = title.lower().replace(",", "")
    bodies = {name for word, name in _BODIES.items() if word in text}
    for word in _BODIES:
        text = text.replace(word, " ")
    words = {w[:2] if len(w) <= 3 else w[:3] for w in re.findall(r"[가-힣]{2,}", text) if not w.startswith(_COMMON)}
    return bodies, set(_NUMBER.findall(text)), words


class SameStory:
    """그날의 이슈 둘이 같은 소식인지 본다. 조각의 무게는 그날의 제목 전체에서 잰다.

    대표 제목과 묶인 기사 제목을 함께 견줘 비슷하면 같은 소식이다. 표현이 달라 비슷하지 않아도
    대표 제목 둘에 같은 수가 있거나, 같은 기관과 다른 말 둘이 함께 있으면 같은 소식으로 본다. 조금 덜
    비슷할 때는 그 소식만의 말이 하나라도 함께 있어야 한다.
    """

    def __init__(self, items: list[TaggedArticle]) -> None:
        self._titles = {id(item): issue_titles(item) for item in items}
        self._grams, self._weight, self._norm = _weigh({t for found in self._titles.values() for t in found})
        self._named = {id(item): _named(found[0]) if (found := self._titles[id(item)]) else (set(), set(), set()) for item in items}

    def same(self, one: TaggedArticle, other: TaggedArticle) -> bool:
        score = self.score(one, other)
        if score >= SAME_STORY_THRESHOLD:
            return True
        bodies, numbers, words = (a & b for a, b in zip(self._named[id(one)], self._named[id(other)]))
        return (
            bool(words) and score >= SAME_WORD_THRESHOLD
            or bool(numbers) and score >= SAME_NUMBER_THRESHOLD
            or bool(bodies) and len(words) >= 2
        )

    def same_card(self, one: TaggedArticle, other: TaggedArticle) -> bool:
        """업권 자리에서 카드 하나로 모을 만큼 같은 소식인가. `same`보다 엄격하다."""
        if not self._titles[id(one)] or not self._titles[id(other)]:
            return False
        a, b = self._titles[id(one)][0], self._titles[id(other)][0]
        part, other_part = _INSTALMENT.search(a), _INSTALMENT.search(b)
        if _DIGEST.search(a) or _DIGEST.search(b):
            return False
        if part and other_part and part[1] == other_part[1] and part[2] != other_part[2]:
            return False
        score = self.score(one, other)
        banks, other_banks = set(_BANK.findall(a)), set(_BANK.findall(b))
        if _EACH_ONE.search(a) or _EACH_ONE.search(b) or (banks and other_banks and not banks & other_banks):
            return score >= OTHER_PARTY_THRESHOLD
        if bool(banks) != bool(other_banks) and score < ONE_BANK_THRESHOLD:
            return False
        bodies, numbers, words = (x & y for x, y in zip(self._named[id(one)], self._named[id(other)]))
        words = words - _IDIOM
        return (
            score >= SAME_CARD_THRESHOLD
            or (len(words) >= 2 or bool(bodies and words)) and score >= CARD_WORDS_THRESHOLD
            or bool(numbers) and score >= SAME_NUMBER_THRESHOLD
            or len(bodies) >= 2 and score >= SAME_NUMBER_THRESHOLD
            or len(words) >= 3
        )

    def score(self, one: TaggedArticle, other: TaggedArticle) -> float:
        """두 이슈의 제목 가운데 가장 비슷한 짝의 유사도(0~1)."""
        return max((self._score(a, b) for a in self._titles[id(one)] for b in self._titles[id(other)]), default=0.0)

    def _score(self, a: str, b: str) -> float:
        size = self._norm[a] * self._norm[b]
        # 정렬해서 더해야 실행마다 끝자리가 같다(집합의 순서는 실행마다 다르다).
        return sum(sorted(self._weight[g] for g in self._grams[a] & self._grams[b])) / size if size else 0.0


def gather(
    items: list[TaggedArticle], stories: SameStory, top: Sequence[TaggedArticle] = ()
) -> list[tuple[TaggedArticle, list[TaggedArticle]]]:
    """한 업권의 카드를 소식마다 하나로 모은다. (카드, 그 카드에 접을 이슈) 목록이고 빠지는 이슈는 없다.

    Top 10에 든 이슈(``top``)는 모두 그 순서대로 카드로 남고, 나머지는 보도가 많은 이슈부터 보아 먼저 온 것이 카드가 된다. 카드와 같은 소식이거나, 이미 접힌 이슈 둘 이상과
    같으면서 그것이 접힌 이슈의 절반 이상이면 그 카드에 접는다. 접힌 이슈 하나와만 같을 때 접으면 조금씩
    다른 소식이 한 카드로 번진다.
    """
    cards: list[tuple[TaggedArticle, list[TaggedArticle]]] = []
    rank = {id(item): n for n, item in enumerate(top)}
    for item in sorted(items, key=lambda i: (rank.get(id(i), len(rank)), -(i.article.cluster_size or 1))):
        for card, folded in cards if id(item) not in rank else ():
            alike = sum(stories.same_card(item, other) for other in folded)
            if stories.same_card(item, card) or alike >= 2 and alike * 2 >= len(folded):
                folded.append(item)
                break
        else:
            cards.append((item, []))
    return cards


def similar(items: list[TaggedArticle], stories: SameStory, limit: int = 5) -> dict[int, list[TaggedArticle]]:
    """이슈(``id``)마다 제목이 비슷한 다른 이슈. 가장 비슷한 것부터 ``limit``개까지다."""
    found: dict[int, list[tuple[float, TaggedArticle]]] = {}
    for n, one in enumerate(items):
        for other in items[n + 1 :]:
            if stories.same_card(one, other):
                score = stories.score(one, other)
                found.setdefault(id(one), []).append((score, other))
                found.setdefault(id(other), []).append((score, one))
    return {key: [item for _, item in sorted(near, key=lambda x: -x[0])[:limit]] for key, near in found.items()}


def same_news(titles: list[str], earlier: list[str], threshold: float = SAME_NEWS_THRESHOLD) -> dict[str, tuple[str, float]]:
    """제목마다 가장 비슷한 어제 제목과 유사도. 기준보다 낮으면 없다.

    두 글자 조각의 가중 코사인 유사도다. 이틀치 제목에 흔한 조각일수록 가볍다.
    """
    grams, weight, norm = _weigh({*titles, *earlier})
    having: dict[str, list[str]] = {}
    for title in earlier:
        for gram in grams[title]:
            having.setdefault(gram, []).append(title)

    result: dict[str, tuple[str, float]] = {}
    for title in titles:
        shared: Counter[str] = Counter()
        for gram in grams[title]:
            for other in having.get(gram, ()):
                shared[other] += weight[gram]
        if not shared:
            continue
        best, score = max(
            ((other, value / (norm[title] * norm[other])) for other, value in shared.items()), key=lambda x: x[1]
        )
        if score >= threshold:
            result[title] = (best, score)
    return result


def mark_continued(tagged: list[TaggedArticle], report_date: datetime, report_dir: Path) -> int:
    """전날 보고서에도 나온 소식에 `previous_title`을 채우고 그 수를 돌려준다.

    전날 보고서가 없거나 읽다가 실패하면 표시만 빠진다. 보고서와 메일은 그대로 나간다.
    """
    try:
        path = report_dir / f"{(report_date - timedelta(days=1)):%Y-%m-%d}.html"
        if not path.exists():
            logger.info("Continuity: no report of the day before")
            return 0
        found = same_news(
            [" ".join((item.article.title or "").split()) for item in tagged],
            report_titles(path.read_text(encoding="utf-8")),
        )
        marked = 0
        for item in tagged:
            match = found.get(" ".join((item.article.title or "").split()))
            if match:
                item.article.previous_title = match[0]
                marked += 1
        logger.info("Continuity: %d of %d issues were in the report of the day before", marked, len(tagged))
        return marked
    except Exception as exc:  # 표시 하나 때문에 보고서가 멈추면 안 된다
        logger.warning("Continuity marks skipped: %s", type(exc).__name__)
        return 0

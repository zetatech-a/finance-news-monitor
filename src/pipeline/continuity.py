"""어제 보고서에 이미 나온 소식인지 알아본다. 표시만 하고 이슈·순서·Top 10은 바꾸지 않는다."""
from __future__ import annotations

import logging
import math
import re
from collections import Counter
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

from src.pipeline.tagger import TaggedArticle

logger = logging.getLogger(__name__)

SAME_NEWS_THRESHOLD = 0.45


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


def same_news(titles: list[str], earlier: list[str], threshold: float = SAME_NEWS_THRESHOLD) -> dict[str, tuple[str, float]]:
    """제목마다 가장 비슷한 어제 제목과 유사도. 기준보다 낮으면 없다.

    두 글자 조각의 가중 코사인 유사도다. 이틀치 제목에 흔한 조각일수록 가볍다.
    """
    grams = {title: _grams(title) for title in {*titles, *earlier}}
    counts = Counter(gram for found in grams.values() for gram in found)
    weight = {gram: (math.log((1 + len(grams)) / (1 + n)) + 1) ** 2 for gram, n in counts.items()}
    norm = {title: math.sqrt(sum(weight[g] for g in found)) for title, found in grams.items()}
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

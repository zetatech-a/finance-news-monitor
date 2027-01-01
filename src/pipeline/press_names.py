"""원문 주소의 도메인을 언론사 이름으로 바꾼다. 보고서를 그릴 때만 쓴다.

이름표는 ``press_names.tsv``(도메인, 이름, 이름을 확인한 자리)다. 확인한 것만 넣고, 표에 없으면 도메인을
그대로 보인다. ``Article.press``와 ``source_quality.publisher_name``은 바꾸지 않는다: 바꾸면 매체 점수와
묶기가 이름을 받는다.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from src.pipeline.fields import field_value

TABLE = Path(__file__).with_name("press_names.tsv")
# 같은 매체의 앞머리만. 다른 하위 도메인은 매체가 다를 수 있어 표에 직접 적힌 것만 이름을 쓴다.
_SAME_PRESS = ("www.", "m.", "news.", "view.")
_HOST = re.compile(r"(?:[a-z0-9-]+\.)+[a-z]{2,}")


def read_table(path: Path = TABLE) -> dict[str, str]:
    rows = (line.split("\t") for line in path.read_text(encoding="utf-8").splitlines() if line and not line.startswith("#"))
    return {row[0]: row[1] for row in rows}


NAMES = read_table()


def name_of(domain: str) -> str:
    """도메인의 언론사 이름. 표에 없으면 빈 문자열."""
    host = domain.strip().lower().rstrip(".")
    while host not in NAMES:
        prefix = next((p for p in _SAME_PRESS if host.startswith(p)), None)
        if prefix is None:
            return ""
        host = host[len(prefix):]
    return NAMES[host]


def press_text(value: str) -> str:
    """언론사 칸의 글. 도메인이면 이름으로 바꾸고, 이름이거나 표에 없는 도메인이면 그대로 둔다."""
    text = (value or "").strip()
    return (name_of(text) or text) if _HOST.fullmatch(text.lower()) else text


def source_domain(article: Any) -> str:
    """원문 주소의 도메인. 네이버 주소뿐이면 빈 문자열."""
    for key in ("originallink", "link"):
        try:
            host = urlparse(str(field_value(article, key) or "")).hostname or ""
        except ValueError:
            continue
        if host and host != "naver.com" and not host.endswith(".naver.com"):
            return host.removeprefix("www.")
    return ""

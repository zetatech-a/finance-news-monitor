from __future__ import annotations

import json
import logging
import math
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from src.pipeline.content_type import is_notice
from src.pipeline.continuity import SameStory, issue_titles
from src.pipeline.fields import field_value as _field, unwrap_article as _article
from src.pipeline.issue_cluster import unsupported_in_large_clusters
from src.pipeline.press_names import name_of, source_domain
from src.pipeline.report import RELATED_OPEN_LIMIT, visible_report_items
from src.pipeline.tagger import TaggedArticle

logger = logging.getLogger(__name__)

MISC_SECTOR = "\uae30\ud0c0"

# 업권마다 제목이 그 업권을 부르는 말. 대표 제목과 묶인 기사 제목 어디에도 없으면 "제목에 업권의 말이 없는 이슈"다.
# 그런 이슈가 모두 틀린 것은 아니다. 판정한 표본: `python -m scripts.replay_sectors --silent` (docs/plans/sector-by-subject.md U3)
SECTOR_TITLE_WORDS = {
    "대부": re.compile(r"대부|사금융|사채|추심|최고\s?금리|서민\s?금융|도약기금|채무\s?조정|햇살론"),
    "은행": re.compile(r"은행|銀|뱅크|행장|인뱅|산은|기은|수은|(?:신한|하나|우리|kb|bnk|jb|im|nh농협)금융|금융지주|주담대|예대"),
    "저축은행": re.compile(r"저축\s?(?:은행|銀)|2금융|sbi|상상인"),
    "상호금융": re.compile(r"상호금융|신협|농협|수협|축협|금고|산림조합|조합장|조합원|단위조합|nh"),
    "여전": re.compile(r"카드|캐피탈|여전|여신|리스|할부|렌탈|신기사|가맹점|간편결제"),
    "보험": re.compile(r"보험|생명|손보|생보|화재|실손|킥스|k-ics|설계사"),
    "디지털자산": re.compile(
        r"코인|가상\s?자산|가상화폐|암호화폐|디지털\s?자산|비트|이더|btc|eth|xrp|리플|솔라나|스테이블|토큰|sto|거래소|업비트|두나무|빗썸|바이낸스"
        r"|블록체인|테더|클래리티|크립토|온체인|웹3|usdt|usdc|채굴|서클|코빗|지갑|디파이|스트래티지|세일러|닥사|고팍스"
    ),
}
# 큰 묶음에서 제목이 그 이슈를 부르지 않는 기사가 하루에 이보다 많으면 실행 로그에 경고한다 (docs/plans/split-mixed-issues.md U4).
UNSUPPORTED_WARNING = 50

COUNT_KEYS = (
    "raw_items",
    "normalized_articles",
    "deduped_articles",
    "rule_filtered_articles",
    "relevance_filtered_articles",
    "tagged_before_cluster",
    "final_tagged_representatives",
    "displayed_articles",
)

PUBLISHER_KEYS = ("press", "publisher", "office", "company", "source")


def _clean_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _safe_int(value: Any, default: int = 0) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return int(value)
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _number_or_none(value: Any) -> int | float | None:
    if value in (None, "") or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        try:
            number = float(str(value).strip())
        except (TypeError, ValueError):
            return None
    if not math.isfinite(number):
        return None
    if number.is_integer():
        return int(number)
    return number


def _first_number(article: Any, *keys: str) -> int | float | None:
    for key in keys:
        value = _number_or_none(_field(article, key))
        if value is not None:
            return value
    return None


def _cluster_size(article: Any, *, default: int | None) -> int | None:
    value = _number_or_none(_field(article, "cluster_size"))
    if value is None:
        return default
    size = int(value)
    if size < 1:
        return default
    return size


def _pub_timestamp(article: Any) -> float:
    value = _field(article, "pub_date")
    if isinstance(value, datetime):
        try:
            return float(value.timestamp())
        except Exception:
            return 0.0
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return float(parsed.timestamp())
        except ValueError:
            return 0.0
    return 0.0


def _primary_sector(item: TaggedArticle | Any) -> str:
    sectors = _field(item, "sectors") or []
    if isinstance(sectors, (list, tuple)) and sectors:
        sector = _clean_str(sectors[0])
        if sector:
            return sector
    return MISC_SECTOR


def _topics(item: TaggedArticle | Any) -> list[str]:
    raw_topics = _field(item, "topics") or []
    if not isinstance(raw_topics, (list, tuple, set)):
        return []
    return [topic for topic in (_clean_str(value) for value in raw_topics) if topic]


def _primary_url(article: Any) -> str:
    for key in ("naver_link", "originallink", "link", "url"):
        value = _clean_str(_field(article, key))
        if value:
            return value
    return ""


def _publisher(article: Any) -> str:
    for key in PUBLISHER_KEYS:
        value = _clean_str(_field(article, key))
        if value:
            return value
    return ""


def _sorted_counter(counter: Counter[str]) -> dict[str, int]:
    return {key: int(counter[key]) for key in sorted(counter)}


def _percentile_nearest_rank(values: list[int], percentile: int) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    rank = math.ceil((percentile / 100) * len(ordered))
    index = min(max(rank - 1, 0), len(ordered) - 1)
    return int(ordered[index])


def _sample(item: TaggedArticle | Any) -> dict[str, Any]:
    article = _article(item)
    return {
        "title": _clean_str(_field(article, "title")),
        "url": _primary_url(article),
        "sector": _primary_sector(item),
        "relevance_score": _first_number(article, "relevance_score", "score"),
        "relevance_prob": _first_number(article, "relevance_prob", "prob"),
        "cluster_size": _cluster_size(article, default=None),
    }


def _sample_sort_key(item: TaggedArticle | Any) -> tuple[float, str, str]:
    article = _article(item)
    return (
        -_pub_timestamp(article),
        _clean_str(_field(article, "title")),
        _primary_url(article),
    )


def _cluster_sample_sort_key(item: TaggedArticle | Any) -> tuple[int, str, str]:
    article = _article(item)
    return (
        -int(_cluster_size(article, default=1) or 1),
        _clean_str(_field(article, "title")),
        _primary_url(article),
    )


def is_title_silent(item: TaggedArticle) -> bool:
    """대표·묶인 기사의 제목 어디에도 첫 업권의 말이 없는가. 낱말을 정하지 않은 업권은 재지 않는다."""
    words = SECTOR_TITLE_WORDS.get(_primary_sector(item))
    return bool(words) and not any(words.search(title.lower()) for title in issue_titles(item))


def _title_silent_counts(tagged: list[TaggedArticle]) -> dict[str, int] | None:
    """업권마다 제목에 업권의 말이 없는 이슈 수. 재지 못하면 None이고 나머지 지표는 남는다."""
    try:
        silent = Counter(_primary_sector(item) for item in tagged if is_title_silent(item))
        return {sector: silent[sector] for sector in sorted(SECTOR_TITLE_WORDS)}
    except Exception as exc:
        logger.warning("Title-silent sectors were not measured: %s", type(exc).__name__)
        return None


def cluster_support(tagged_before_cluster: list[TaggedArticle]) -> dict[str, int] | None:
    """큰 묶음의 기사 수와, 그 가운데 제목이 묶음의 이슈를 부르지 않는 기사 수.

    대표 기사의 요약이 바뀌기 전, 묶은 직후에 부른다. `scripts.measure_clusters`와 같은 함수로 센다.
    """
    try:
        groups: dict[str, list[TaggedArticle]] = {}
        for item in tagged_before_cluster:
            groups.setdefault(str(_field(item.article, "cluster_id")), []).append(item)
        unsupported, members = unsupported_in_large_clusters(list(groups.values()))
    except Exception as exc:
        logger.warning("Large clusters were not measured: %s", type(exc).__name__)
        return None
    if unsupported > UNSUPPORTED_WARNING:
        logger.warning("Large clusters hold %d of %d articles whose headline does not name the issue", unsupported, members)
    return {"unsupported": unsupported, "in_large": members}


def _unnamed_related(tagged: list[TaggedArticle]) -> dict[str, int | None]:
    """보고서에서 바로 보이지 않는 묶인 기사: 카드에서 접힌 것과, 카드가 없어 제목이 나오지 않는 것."""
    try:
        shown = {id(item) for item in visible_report_items(tagged)}
        related = [(id(item) in shown, len(item.article.related_articles or [])) for item in tagged]
        return {
            "related_folded_on_cards": sum(max(0, n - RELATED_OPEN_LIMIT) for card, n in related if card),
            "related_without_card": sum(n for card, n in related if not card),
        }
    except Exception as exc:
        logger.warning("Unnamed related articles were not measured: %s", type(exc).__name__)
        return {"related_folded_on_cards": None, "related_without_card": None}


def _taxonomy_metrics(tagged: list[TaggedArticle]) -> dict[str, Any]:
    sector_counts: Counter[str] = Counter()
    topic_counts: Counter[str] = Counter()
    no_topic_items: list[TaggedArticle] = []

    for item in tagged:
        sector_counts[_primary_sector(item)] += 1
        topics = _topics(item)
        if not topics:
            no_topic_items.append(item)
        topic_counts.update(topics)

    total = len(tagged)
    no_topic_count = len(no_topic_items)
    samples = [
        _sample(item)
        for item in sorted(no_topic_items, key=_sample_sort_key)[:10]
    ]
    return {
        "sector_counts": _sorted_counter(sector_counts),
        "title_silent_counts": _title_silent_counts(tagged),
        "topic_counts": _sorted_counter(topic_counts),
        "no_topic_count": no_topic_count,
        "no_topic_ratio": round(no_topic_count / total, 4) if total else 0.0,
        "no_topic_samples": samples,
    }


def _cluster_metrics(
    tagged: list[TaggedArticle], mega_cluster_threshold: int, support: dict[str, int] | None
) -> dict[str, Any]:
    sizes = [int(_cluster_size(_article(item), default=1) or 1) for item in tagged]
    mega_items = [
        item
        for item in tagged
        if int(_cluster_size(_article(item), default=1) or 1) >= mega_cluster_threshold
    ]
    return {
        "cluster_count": len(tagged),
        "cluster_size_p50": _percentile_nearest_rank(sizes, 50),
        "cluster_size_p95": _percentile_nearest_rank(sizes, 95),
        "cluster_size_max": max(sizes, default=0),
        "mega_cluster_threshold": int(mega_cluster_threshold),
        "mega_cluster_count": len(mega_items),
        "mega_cluster_samples": [
            _sample(item)
            for item in sorted(mega_items, key=_cluster_sample_sort_key)[:10]
        ],
        "large_cluster_support": support,
        **_unnamed_related(tagged),
    }


def _top10_repeats(top_items: list[TaggedArticle], day: list[TaggedArticle]) -> dict[str, int | None]:
    """같은 소식으로 본 짝과 안내의 수. 재지 못하면 비워 두고 나머지 값은 남긴다."""
    try:
        stories = SameStory([*day, *top_items])
        return {
            "same_story_pairs": sum(
                stories.same(one, other) for n, one in enumerate(top_items) for other in top_items[:n]
            ),
            "notice_count": sum(map(is_notice, top_items)),
        }
    except Exception as exc:
        logger.warning("Top 10 repeats were not measured: %s", type(exc).__name__)
        return {"same_story_pairs": None, "notice_count": None}


def _top10_metrics(top_items: list[TaggedArticle], day: list[TaggedArticle]) -> dict[str, Any]:
    sector_counts: Counter[str] = Counter()
    topic_counts: Counter[str] = Counter()
    no_topic_count = 0

    for item in top_items:
        sector_counts[_primary_sector(item)] += 1
        topics = _topics(item)
        if not topics:
            no_topic_count += 1
        topic_counts.update(topics)

    return {
        "count": len(top_items),
        "sector_counts": _sorted_counter(sector_counts),
        "topic_counts": _sorted_counter(topic_counts),
        "no_topic_count": no_topic_count,
        **_top10_repeats(top_items, day),
        "items": [_sample(item) for item in top_items],
    }


def _publisher_metrics(tagged: list[TaggedArticle]) -> dict[str, Any]:
    publisher_counts: Counter[str] = Counter()
    missing_publisher_count = 0

    for item in tagged:
        publisher = _publisher(_article(item))
        if publisher:
            publisher_counts[publisher] += 1
        else:
            missing_publisher_count += 1

    return {
        "publisher_counts": _sorted_counter(publisher_counts),
        "missing_publisher_count": missing_publisher_count,
    }


def _press_name_metrics(tagged: list[TaggedArticle]) -> dict[str, Any] | None:
    """보고서에 언론사 이름이 나온 이슈, 도메인만 나온 이슈, 비어 있는 이슈의 수. 접은 이슈는 따로 센다."""
    try:
        shown = {id(item) for item in visible_report_items(tagged)}
        counts = {place: dict.fromkeys(("named", "domain_only", "empty"), 0) for place in ("cards", "folded")}
        unknown: Counter[str] = Counter()
        for item in tagged:
            domain = source_domain(item.article)
            kind = "named" if _publisher(_article(item)) or name_of(domain) else "domain_only" if domain else "empty"
            counts["cards" if id(item) in shown else "folded"][kind] += 1
            if kind == "domain_only":
                unknown[domain] += 1
        # 표에 더할 것을 고르는 데 쓴다. 많은 순서를 지키려고 목록으로 남긴다.
        top = sorted(unknown.items(), key=lambda pair: (-pair[1], pair[0]))[:10]
        return {**counts, "unknown_domains": [{"domain": d, "issues": n} for d, n in top]}
    except Exception as exc:
        logger.warning("Press names were not measured: %s", type(exc).__name__)
        return None


def _count_metrics(
    counts: dict[str, int],
    tagged_before_cluster: list[TaggedArticle],
    tagged_final: list[TaggedArticle],
) -> dict[str, int]:
    inferred = {
        "tagged_before_cluster": len(tagged_before_cluster),
        "final_tagged_representatives": len(tagged_final),
        "displayed_articles": len(tagged_final),
    }
    return {
        key: _safe_int(counts.get(key, inferred.get(key, 0)))
        for key in COUNT_KEYS
    }


def build_quality_metrics(
    *,
    report_date: str,
    generated_at: datetime | None,
    counts: dict[str, int],
    tagged_before_cluster: list[TaggedArticle],
    tagged_final: list[TaggedArticle],
    top_items: list[TaggedArticle] | None = None,
    mega_cluster_threshold: int = 50,
    large_cluster_support: dict[str, int] | None = None,
) -> dict[str, Any]:
    final_items = list(tagged_final)
    before_cluster_items = list(tagged_before_cluster)
    top_items = list(top_items or [])

    return {
        "date": report_date,
        "generated_at": generated_at.isoformat() if generated_at else None,
        "counts": _count_metrics(counts, before_cluster_items, final_items),
        "taxonomy": _taxonomy_metrics(final_items),
        "clusters": _cluster_metrics(final_items, mega_cluster_threshold, large_cluster_support),
        "top10": _top10_metrics(top_items, final_items),
        "publishers": _publisher_metrics(final_items),
        "press_names": _press_name_metrics(final_items),
    }


def write_quality_metrics(metrics: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path

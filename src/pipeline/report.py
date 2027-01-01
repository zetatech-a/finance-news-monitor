from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import markdown

from src.pipeline.continuity import SameStory, similar
from src.pipeline.fields import field_value as _field
from src.pipeline.press_names import press_text, source_domain
from src.pipeline.tagger import TaggedArticle
from src.pipeline.content_type import classify_content_type, is_notice
from src.pipeline.source_quality import source_quality_rank_adjustment

import logging
import math
import re
import html as ihtml

logger = logging.getLogger(__name__)


def md_escape(text: str) -> str:
    t = (text or "").strip()
    t = re.sub(r"<[^>]+>", "", t)
    t = ihtml.unescape(t)
    t = t.replace("\\", "\\\\")
    t = t.replace("[", r"\[").replace("]", r"\]")
    t = t.replace("(", r"\(").replace(")", r"\)")
    return t


def md_link(title: str, url: str) -> str:
    safe_title = md_escape(title)
    safe_url = (url or "").strip()
    return f"[{safe_title}](<{safe_url}>)"


def _truncate(text: str, n: int = 170) -> str:
    t = (text or "").strip().replace("\n", " ").replace("\r", " ")
    if len(t) > n:
        return t[: n - 3].rstrip() + "..."
    return t


def _h(text: str) -> str:
    return ihtml.escape((text or "").strip(), quote=True)


def _fmt_dt(x: Any) -> str:
    if x is None:
        return ""
    if isinstance(x, datetime):
        return x.strftime("%m-%d %H:%M")
    try:
        s = str(x)
        return s[:16]
    except Exception:
        return ""


def _ts_dt(x: Any) -> float:
    if isinstance(x, datetime):
        try:
            return float(x.timestamp())
        except Exception:
            return 0.0
    return 0.0


def _get_press(article: Any) -> str:
    for key in ("press", "publisher", "office", "company", "source"):
        v = getattr(article, key, None)
        if v:
            return str(v).strip()
    return ""


def _shown_press(article: Any) -> str:
    """화면에 적는 언론사. 기사에 이름이 없으면 원문 도메인의 이름, 표에 없으면 도메인이다."""
    return press_text(_get_press(article) or source_domain(article))


def _link_naver(article: Any) -> str:
    return (getattr(article, "naver_link", None) or "").strip()


def _link_original(article: Any) -> str:
    return (getattr(article, "originallink", None) or "").strip()


def _link_fallback(article: Any) -> str:
    return (getattr(article, "link", None) or "").strip()


def _primary_link(article: Any) -> str:
    # 제목 클릭은 네이버 우선, 없으면 원문, 없으면 link
    return _link_naver(article) or _link_original(article) or _link_fallback(article)


def ai_summary_lines(article: Any) -> list[str]:
    """표시용 AI 3줄 요약. 계약(문자열 3개, 비어있지 않음)을 만족할 때만 반환한다.

    검색/정렬/필터와 랭킹은 여전히 description을 쓴다 — 여기서 반환하는 값은
    화면 표시와 검색 haystack 보강에만 쓰인다.
    """
    lines = _field(article, "summary_lines")
    if not isinstance(lines, list) or len(lines) != 3:
        return []
    if not all(isinstance(line, str) and line.strip() for line in lines):
        return []
    return [line.strip() for line in lines]


# 원본 스니펫이 이보다 짧으면 정보가 없다고 보고 현재 description을 쓴다.
# (extractive_summary._is_quality_summary와 같은 기준)
MIN_SOURCE_DESCRIPTION_CHARS = 24


# --- 요약 표시 상태 -----------------------------------------------------------
#
# 표시 상태는 세 가지뿐이고, 판정은 **여기 한 곳**에서만 한다.
# 카드 템플릿(Top 10 / 업권별)과 마크다운이 모두 이 helper를 재사용한다.
#
#   ai               유효한 Gemini 3줄이 있다 → 강조된 3-bullet 패널
#   content_rejected Gemini가 내용 부적합(usable=false)으로 거부했다 → 중립 미리보기 + 상태 표시
#   preview          그 밖의 모든 fallback(API 장애 / 본문 부족 / 비활성화 / 대상 아님)
#
# preview와 content_rejected를 표시상 구분하는 것뿐이고, **어떤 문장을 보여줄지**는
# 기존 `display_summary_text()` 계약(원본 스니펫 우선)을 그대로 따른다.
SUMMARY_STATE_AI = "ai"
SUMMARY_STATE_CONTENT_REJECTED = "content_rejected"
SUMMARY_STATE_PREVIEW = "preview"

AI_SUMMARY_TITLE = "AI 핵심 요약"
PREVIEW_TITLE = "기사 미리보기"
CONTENT_REJECTED_LABEL = "AI 요약 제외"
# 내부 사유 문자열(title_body_mismatch 등)은 절대 노출하지 않는다 —
# 사용자에게는 이 한 문장으로만 설명한다.
# 사유는 세 가지(title_body_mismatch / multi_topic / insufficient_content)이므로
# 특정 두 사유만 전제로 하는 문구를 쓰지 않는다 — 본문 품질(insufficient_content)까지
# 포괄해야 한다.
CONTENT_REJECTED_HELP = (
    "기사 구조나 본문 품질상 AI 요약이 적합하지 않아 기사 미리보기를 표시합니다."
)


def summary_state(article: Any) -> str:
    """카드/마크다운이 공유하는 요약 표시 상태."""
    if ai_summary_lines(article):
        return SUMMARY_STATE_AI
    if _field(article, "summary_rejection_reason"):
        return SUMMARY_STATE_CONTENT_REJECTED
    return SUMMARY_STATE_PREVIEW


def display_summary_text(article: Any) -> str:
    """표시용 요약 한 줄.

    1) 유효한 Gemini 3줄
    2) Gemini가 내용 부적합(usable=false)으로 거부했으면 **원본 네이버 스니펫**
       — 이 경우 현재 description은 오염된 크롤링 본문에서 만든 추출요약일 수 있다
    3) 원본 스니펫이 없거나 너무 짧으면 현재 description
    4) 그 밖의 경우(일반 API 장애 포함)는 기존 description 그대로
    """
    lines = ai_summary_lines(article)
    if lines:
        return " ".join(lines)

    description = (_field(article, "description") or "").strip()
    if _field(article, "summary_rejection_reason"):
        source = (_field(article, "source_description") or "").strip()
        if len(source) >= MIN_SOURCE_DESCRIPTION_CHARS:
            return source
    return description


def _md_summary_text(article: Any, default_limit: int) -> str:
    """마크다운에 넣을 요약. 검증을 통과한 AI 3줄은 자르지 않는다.

    AI 요약은 이미 계약으로 길이가 묶여 있다(정확히 3줄, 줄당 `GEMINI_MAX_LINE_CHARS`).
    여기서 고정 한도로 또 자르면 운영자가 그 값을 기본(90)보다 올렸을 때 **마크다운에만**
    세 번째 문장이 사라진 채 저장되고 HTML 리포트와 내용이 어긋난다.
    한도가 필요한 것은 길이가 보장되지 않는 추출요약·스니펫 쪽이다.
    """
    text = display_summary_text(article)
    if ai_summary_lines(article):
        return text
    return _truncate(text, default_limit)


def md_summary_block(article: Any, default_limit: int) -> list[str]:
    """마크다운 기사 항목 한 건이 차지하는 줄들.

    최상위 "기사 1건 = 불릿 1개" 구조는 그대로 두고(기존 소비자·테스트 호환),
    AI 3줄만 중첩 목록으로 펼쳐 세 문장이 각각 bullet로 남게 한다.

    중첩은 **4칸** 들여쓴다. Python-Markdown(write_report의 마크다운→HTML fallback 경로)은
    2칸 들여쓰기를 중첩으로 보지 않고 형제 항목으로 펴버려서 어느 기사의 요약인지 사라진다.
    """
    press = _shown_press(article)
    prefix = f"- {md_link(article.title or '', _primary_link(article))}{f' · {md_escape(press)}' if press else ''} — "

    state = summary_state(article)
    if state == SUMMARY_STATE_AI:
        block = [f"{prefix}**{AI_SUMMARY_TITLE}**"]
        block.extend(f"    - {md_escape(line)}" for line in ai_summary_lines(article))
        return block

    label = PREVIEW_TITLE
    if state == SUMMARY_STATE_CONTENT_REJECTED:
        label = f"{PREVIEW_TITLE} · {CONTENT_REJECTED_LABEL}"
    return [f"{prefix}**{label}** {md_escape(_md_summary_text(article, default_limit))}"]


def summary_panel_html(article: Any) -> str:
    """카드 안에 들어가는 요약 패널.

    AI 문장·fallback 문장은 **먼저 escape한 뒤에만** 우리가 만든 구조에 넣는다.
    모델 출력 안의 `<script>`/`<b>`/`<br>`은 HTML로 해석되지 않는다.
    """
    state = summary_state(article)

    # 패널은 <div>다. <section>을 쓰면 리포트의 업권 섹션(<section data-group>)과
    # 태그가 겹쳐 섹션 단위로 카드를 세는 쪽이 깨진다. 패널 제목은 화면에 보이는
    # 텍스트로 제공하므로 별도의 aria-label은 필요 없다.
    if state == SUMMARY_STATE_AI:
        items = "".join(f"<li>{_h(line)}</li>" for line in ai_summary_lines(article))
        return (
            f"<div class='summary-panel summary-panel--ai'>"
            f"<div class='summary-panel__header'>"
            f"<span class='summary-panel__icon' aria-hidden='true'>✦</span>"
            f"<span class='summary-panel__title'>{_h(AI_SUMMARY_TITLE)}</span>"
            f"</div>"
            # 실제 <ul><li> 구조라 CSS가 일부 제거되는 메일 클라이언트에서도 bullet이 남는다.
            f"<ul class='summary-panel__list' data-summary>{items}</ul>"
            f"</div>"
        )

    status_html = ""
    if state == SUMMARY_STATE_CONTENT_REJECTED:
        # 색상이 아니라 텍스트로 상태를 알린다. 도움말은 native title(마우스) +
        # 시각적으로 숨긴 보조 텍스트(스크린리더)로 제공한다 — 새 JS 의존성은 없다.
        status_html = (
            f"<span class='summary-panel__status' title='{_h(CONTENT_REJECTED_HELP)}'>"
            f"{_h(CONTENT_REJECTED_LABEL)}"
            f"<span class='sr-only'> — {_h(CONTENT_REJECTED_HELP)}</span>"
            f"</span>"
        )

    # 클래스 'summary'를 유지해 기존 미리보기 clamp 정책(데스크톱 3줄 / 모바일 2줄)을 그대로 쓴다.
    return (
        f"<div class='summary-panel summary-panel--preview'>"
        f"<div class='summary-panel__header'>"
        f"<span class='summary-panel__title'>{_h(PREVIEW_TITLE)}</span>"
        f"{status_html}"
        f"</div>"
        f"<p class='summary summary-panel__text' data-summary>{_h(display_summary_text(article))}</p>"
        f"</div>"
    )


def _numeric_field(article: Any, *keys: str) -> float | None:
    for key in keys:
        v = _field(article, key)
        if v in (None, ""):
            continue
        if isinstance(v, (int, float)):
            return float(v)
        try:
            return float(str(v).strip())
        except (TypeError, ValueError):
            continue
    return None


def _is_high_confidence_misc(article: Any) -> bool:
    prob = _numeric_field(article, "relevance_prob", "prob")
    if prob is not None:
        return prob >= 0.80
    score = _numeric_field(article, "relevance_score", "score")
    return score is not None and score >= 6


# 리포트 섹션 표시 순서(대부업권 우선). "기타"는 마크다운에서만 목록 말미에 붙는다.
SECTOR_ORDER: tuple[str, ...] = (
    "대부",
    "은행",
    "저축은행",
    "상호금융",
    "여전",
    "보험",
    "증권(브로커리지/리테일)",
    "자산운용·연기금",
    "IB·자본시장",
    "핀테크·플랫폼",
    "디지털자산",
    "거시·시장",
    "감독·제재",
    "입법·정책",
)


LENDING_SECTOR = "대부"


def _primary_sector(item: TaggedArticle) -> str:
    return item.sectors[0] if item.sectors else "기타"


def _is_visible_in_main_report(item: TaggedArticle) -> bool:
    sector = _primary_sector(item)
    return sector != "기타" or _is_high_confidence_misc(item.article)


def _build_visible_sector_buckets(
    items: list[TaggedArticle],
) -> tuple[dict[str, list[TaggedArticle]], list[str]]:
    by_sector: dict[str, list[TaggedArticle]] = defaultdict(list)
    misc_review_items: list[TaggedArticle] = []
    for item in items:
        if not _is_visible_in_main_report(item):
            continue
        sector = _primary_sector(item)
        if sector == "기타":
            misc_review_items.append(item)
            continue
        by_sector[sector].append(item)

    misc_review_items = sorted(
        misc_review_items,
        key=lambda x: _ts_dt(getattr(x.article, "pub_date", None)),
        reverse=True,
    )[:10]
    if misc_review_items:
        by_sector["기타"] = misc_review_items

    ordered_sectors = list(SECTOR_ORDER) + [s for s in by_sector.keys() if s not in SECTOR_ORDER]
    return by_sector, ordered_sectors


def _relevance_value(article: Any) -> float | None:
    """
    관련도 값은 score 우선, 없으면 확률값 fallback.
    """
    for k in ("relevance_score", "score"):
        v = _field(article, k)
        if isinstance(v, (int, float)):
            return float(v)
    for k in ("relevance_prob", "prob", "relevance"):
        v = _field(article, k)
        if isinstance(v, (int, float)):
            return float(v)
    return None


def _relevance_label(v: float) -> tuple[str, str]:
    # (label, css_class)
    if v >= 8:
        return ("High", "r-high")
    if v >= 4:
        return ("Med", "r-med")
    return ("Low", "r-low")


def _relevance_label_for_article(article: Any, rel: float) -> tuple[str, str]:
    score_v = _field(article, "relevance_score")
    if not isinstance(score_v, (int, float)):
        score_v = _field(article, "score")
    if isinstance(score_v, (int, float)):
        return _relevance_label(float(score_v))
    return _relevance_label(rel * 10.0 if 0.0 <= rel <= 1.0 else rel)


def _relevance_sort_value_for_article(article: Any, rel: float) -> float:
    score_v = _field(article, "relevance_score")
    if not isinstance(score_v, (int, float)):
        score_v = _field(article, "score")
    if isinstance(score_v, (int, float)):
        return float(score_v)
    return rel * 10.0 if 0.0 <= rel <= 1.0 else rel


def _is_schedule_notice_article(text: str) -> bool:
    schedule_notice_patterns = (
        "다음주",
        "이번주",
        "주요 일정",
        "브리핑 일정",
        "일정",
        "행사 안내",
        "개최 안내",
        "세미나 개최",
        "포럼 개최",
    )
    return any(p in text for p in schedule_notice_patterns)


def _has_material_policy_action(text: str) -> bool:
    material_patterns = (
        "입법예고",
        "시행령",
        "시행규칙",
        "제도 개편",
        "규제 완화",
        "규제 강화",
        "제재",
        "과징금",
        "행정처분",
        "검사 결과",
        "대책 발표",
    )
    return any(p in text for p in material_patterns)


def _coverage_score(reports: int) -> float:
    """보도 수의 점수. 5건까지는 한 건마다 0.28, 그 뒤로는 두 배가 될 때마다 0.8, 많아야 3.0이다.

    관련도 1점이 1점이므로 아무리 많이 보도돼도 관련도가 3점 높은 소식을 넘지 못한다.
    """
    reports = max(reports, 1)
    return min(min(reports, 5) * 0.28 + 0.8 * math.log2(max(reports, 5) / 5), 3.0)


def _top_rank_score(item: TaggedArticle) -> float:
    sector = _primary_sector(item)
    topics = set(item.topics or [])
    title = (getattr(item.article, "title", None) or "").lower()
    summary = (getattr(item.article, "description", None) or "").lower()
    text = f"{title} {summary}"

    def _has_any(needles: tuple[str, ...]) -> bool:
        return any(n in text for n in needles)

    score = 0.0
    relevance = _relevance_value(item.article)
    if isinstance(relevance, float):
        score += relevance if relevance > 1.0 else relevance * 7.5
    cluster_size = _field(item.article, "cluster_size")
    if isinstance(cluster_size, int):
        score += _coverage_score(cluster_size)

    sector_weights = {
        "대부": 2.1,
        "저축은행": 1.6,
        "상호금융": 1.5,
        "여전": 1.5,
        "보험": 1.3,
        "감독·제재": 1.8,
        "입법·정책": 1.8,
        "IB·자본시장": 1.25,
    }
    score += sector_weights.get(sector, 0.0)

    anchor_weights = {
        ("불법사금융", "불법추심", "보이스피싱", "고리대금", "새도약기금"): 2.0,
        ("연체", "부실", "pf", "부동산pf", "건전성", "자본규제"): 1.5,
        ("자금시장", "유동성", "여전채", "카드채", "캐피탈채", "abcp"): 1.4,
        ("금감원", "금융위", "검사", "제재", "과징금", "입법예고", "제도개선"): 1.3,
        ("k-ics", "킥스", "지급여력", "실손", "불완전판매"): 1.2,
        ("fiu", "sto", "스테이블코인", "가상자산거래소"): 1.5,
        ("fomc", "cpi", "pce", "기준금리", "국채금리", "달러", "외환"): 0.9,
    }
    score += sum(weight for keys, weight in anchor_weights.items() if _has_any(keys))
    topic_text = " ".join(topics).lower()
    score += sum(weight * 0.7 for keys, weight in anchor_weights.items() if any(k in topic_text for k in keys))

    if _has_any(("비트코인 신고가", "암호화폐 랠리", "코인 시세", "뉴욕증시 상승 마감", "나스닥 상승 마감")):
        score -= 1.2
    if _has_any(("피자데이", "이벤트", "행사 개최", "브랜드 캠페인")):
        score -= 1.3
    if _has_any(("금융권 소식", "금융 레이더", "업계 소식", "종합")):
        score -= 1.1

    content_type_weights = {
        "regulatory": 1.5,
        "risk": 1.3,
        "hard_news": 0.6,
        "market": 0.2,
        "product": -0.2,
        "price_quote": -0.8,
        "schedule": -2.5,
        "opinion": -2.3,
        "profile": -2.0,
        "event": -1.8,
        "pr": -1.7,
        "local_social": -1.6,
        "briefing": -1.4,
    }
    content_type = classify_content_type(item)
    score += content_type_weights.get(content_type, 0.0)
    score += source_quality_rank_adjustment(item)

    low_value_topic_penalties = {
        "일정·브리핑": -1.5,
        "업계동정·사회공헌": -1.2,
        "칼럼·오피니언": -1.8,
    }
    score += sum(weight for topic, weight in low_value_topic_penalties.items() if topic in topics)
    if content_type == "price_quote" and "증시·시장시황" in topics:
        score -= 0.4

    if _is_schedule_notice_article(text):
        score -= 0.8
        if not _has_material_policy_action(text):
            score -= 0.6

    score += _ts_dt(getattr(item.article, "pub_date", None)) / 1_000_000_000_000
    return score


def _select_top_items(
    tagged: list[TaggedArticle], limit: int = 10, *, once: bool = True
) -> list[TaggedArticle]:
    """Top 자리를 고른다. 이미 뽑힌 이슈와 같은 소식, 일정·시상·공모 안내는 다른 후보가 없을 때만 넣는다.

    ``once=False``는 두 규칙이 없던 때의 결과다(점수는 지금 것). 전후를 견주는 `scripts/replay_top10.py`만 쓴다.
    """
    pool = [it for it in tagged if _is_visible_in_main_report(it)]
    ranked = sorted(
        pool,
        key=lambda it: (
            _top_rank_score(it),
            _ts_dt(getattr(it.article, "pub_date", None)),
            (_field(it.article, "title") or ""),
        ),
        reverse=True,
    )

    selected: list[TaggedArticle] = []
    seen_clusters: set[str] = set()
    seen_titles: set[str] = set()
    cap_by_sector = {"거시·시장": 2, "디지털자산": 2, "기타": 1}
    sector_limit = 3

    def norm_title(x: str) -> str:
        return re.sub(r"\s+", " ", (x or "").strip().lower())

    def is_global_topic(item: TaggedArticle) -> bool:
        return "해외·글로벌" in set(item.topics or [])

    def is_generic_market_move(item: TaggedArticle) -> bool:
        text = f"{(_field(item.article, 'title') or '').lower()} {(_field(item.article, 'description') or '').lower()}"
        needles = ("비트코인 신고가", "암호화폐 랠리", "코인 시세", "뉴욕증시 상승 마감", "나스닥 상승 마감", "피자데이", "행사 개최")
        return any(n in text for n in needles)

    stories = SameStory(pool)
    told: list[TaggedArticle] = []  # 이미 뽑힌 소식이라 건너뛴 이슈. 이것과 같은 소식도 같은 소식이다

    notices = {id(item) for item in pool if once and is_notice(item)}

    def is_told(item: TaggedArticle) -> bool:
        return once and any(stories.same(item, other) for other in (*selected, *told))

    def is_taken(item: TaggedArticle) -> bool:
        title_key = norm_title(getattr(item.article, "title", None) or "")
        cluster_id = str(_field(item.article, "cluster_id") or "").strip()
        return not title_key or title_key in seen_titles or bool(cluster_id) and cluster_id in seen_clusters

    def fits_caps(item: TaggedArticle) -> bool:
        sector = _primary_sector(item)
        return not (
            sum(_primary_sector(x) == sector for x in selected) >= cap_by_sector.get(sector, sector_limit)
            or is_global_topic(item) and sum(map(is_global_topic, selected)) >= 2
            or is_generic_market_move(item) and sum(map(is_generic_market_move, selected)) >= 2
        )

    def waits_for_others(item: TaggedArticle, repeats: bool) -> bool:
        """거시·디지털자산은 다른 업권의 후보가 남아 있으면 상한을 넘지 않는다."""
        capped = {"거시·시장", "디지털자산"}
        return _primary_sector(item) in capped and any(
            _primary_sector(x) not in capped and id(x) not in notices and not is_taken(x) and (repeats or not is_told(x)) for x in ranked
        )

    def take(repeats: bool, may_take: Callable[[TaggedArticle], bool]) -> None:
        for item in ranked:
            if len(selected) >= limit:
                return
            if is_taken(item) or not may_take(item):
                continue
            if not repeats and is_told(item):
                told.append(item)
                continue
            selected.append(item)
            seen_titles.add(norm_title(item.article.title or ""))
            if cluster_id := str(_field(item.article, "cluster_id") or "").strip():
                seen_clusters.add(cluster_id)

    # 상한 안에서 → 상한을 풀고 → (그래도 모자라면) 같은 소식까지 넣어 같은 차례로 → 남은 것 아무거나(안내도)
    for repeats in (False, True):
        take(repeats, lambda item: id(item) not in notices and fits_caps(item))
        take(repeats, lambda item: id(item) not in notices and not waits_for_others(item, repeats))
    take(True, lambda item: True)
    return selected


def _top_lines_html(top_items: list[TaggedArticle]) -> str:
    """첫 화면의 열 줄: 순위, 제목, 업권, 보도 수, 어제에 이어. 누르면 아래 카드로 간다."""
    if not top_items:
        return ""
    lines = []
    for rank, item in enumerate(top_items, 1):
        title = item.article.title or ""
        size = _cluster_size(item.article)
        marks = [f"<span class='top-line__sector'>{_h(_primary_sector(item))}</span>"]
        if size > 1:
            marks.append(f"<span>{size}건 보도</span>")
        if _previous_title(item.article):
            marks.append("<span>어제에 이어</span>")
        lines.append(
            f"<li data-top-line><a href='#top-{rank}' title='{_h(title)}'><span class='top-line__rank'>{rank}</span>"
            f"<span class='top-line__title'>{_h(title)}</span><span class='top-line__marks'>{''.join(marks)}</span></a></li>"
        )
    return f"<nav class='top-lines' aria-label='오늘의 Top 이슈 10'><ol>{''.join(lines)}</ol></nav>"


def visible_report_items(tagged: list[TaggedArticle]) -> list[TaggedArticle]:
    """Return the same article set that the HTML report renders in sector sections."""
    by_sector, ordered_sectors = _build_visible_sector_buckets(tagged)
    return [item for sector in ordered_sectors for item in by_sector.get(sector, [])]


def _cluster_size(article: Any) -> int:
    try:
        return int(_field(article, "cluster_size") or 1)
    except (TypeError, ValueError):
        return 1


def folded_report_items(tagged: list[TaggedArticle]) -> list[TaggedArticle]:
    """카드로 나오지 않는 이슈. HTML이 접은 목록에 큰 것부터 모두 싣는다.

    `visible_report_items`와 합치면 넘겨받은 이슈 전부다(빠지는 이슈 0개).
    """
    shown = {id(item) for item in visible_report_items(tagged)}
    return sorted(
        (item for item in tagged if id(item) not in shown),
        key=lambda x: (-_cluster_size(x.article), -_ts_dt(getattr(x.article, "pub_date", None))),
    )


def lending_mentions(tagged: list[TaggedArticle]) -> list[TaggedArticle]:
    """대부업을 말하지만 대부 업권에 놓이지 않은 이슈. 보도가 많은 것부터."""
    return sorted(
        (item for item in tagged if item.article.mentions_lending and _primary_sector(item) != LENDING_SECTOR),
        key=lambda x: (-_cluster_size(x.article), -_ts_dt(getattr(x.article, "pub_date", None))),
    )


def top_report_items(
    tagged: list[TaggedArticle], limit: int = 10
) -> list[TaggedArticle]:
    """Return the same Top issue items selected for the HTML report."""
    return _select_top_items(visible_report_items(tagged), limit=limit)


def render_markdown(
    report_date: datetime,
    tagged: list[TaggedArticle],
    keyword_trends: list[tuple[str, int]],
) -> str:
    header = f"# 금융권 일일 언론동향 ({report_date.strftime('%Y-%m-%d')})"
    lines = [header, ""]

    top_items = _select_top_items(tagged, limit=10)

    lines.append("## 오늘의 Top 이슈 10")
    if top_items:
        for item in top_items:
            lines.extend(md_summary_block(item.article, 180))
    else:
        lines.append("- 해당 기간 기사 없음")

    lines.append("")
    lines.append("## 업권별 주요 기사")

    # HTML 리포트와 동일한 노출 규칙 사용 — '기타'는 고신뢰 기사만 최대 10건.
    # (과거에는 MD가 모든 기타 기사를 노출해 HTML과 목록이 어긋났다)
    by_sector, ordered_sectors = _build_visible_sector_buckets(tagged)
    for sector in ordered_sectors:
        if sector not in by_sector:
            continue
        lines.append(f"### {sector}")
        for item in sorted(
            by_sector[sector],
            key=lambda x: _ts_dt(getattr(x.article, "pub_date", None)),
            reverse=True,
        )[:10]:
            lines.extend(md_summary_block(item.article, 170))
        lines.append("")

    lines.append("## 키워드 트렌드")
    if keyword_trends:
        for keyword, count in keyword_trends:
            lines.append(f"- {keyword}: {count}")
    else:
        lines.append("- 키워드 데이터 없음")

    lines.append("")
    lines.append("---")
    lines.append("본 리포트는 Naver News Search API 기반으로 생성되었습니다.")
    return "\n".join(lines)


# =========================
# ✅ 제품형 UI용 CSS / JS — templates/ 파일에서 로드
# =========================

_TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"

# import 시점에 1회 로드 후 HTML에 인라인 삽입 — 산출물 형태는 기존과 동일하다.
# UI 수정은 파이썬 문자열이 아니라 templates/*.css, *.js 파일에서 한다.
_UI_CSS = (_TEMPLATES_DIR / "report.css").read_text(encoding="utf-8")
_UI_JS = (_TEMPLATES_DIR / "report.js").read_text(encoding="utf-8")
_LIGHT_CSS = (_TEMPLATES_DIR / "light.css").read_text(encoding="utf-8")




RELATED_OPEN_LIMIT = 5


def _related_html(related_articles: list[Any], primary_link: str) -> str:
    """카드의 관련 기사 목록. 5건은 바로 보이고 나머지는 <details>로 펼친다.

    같은 링크는 한 번만 쓴다. 링크가 없는 기사는 제목으로 남긴다.
    """
    items: list[str] = []
    seen_links = {primary_link}
    for related in related_articles:
        if not isinstance(related, dict):
            continue
        title = str(related.get("title") or "").strip()
        link = str(related.get("link") or "").strip()
        if not title or (link and link in seen_links):
            continue
        press = press_text(str(related.get("press") or ""))
        # 같은 제목 보도가 흔하므로 출처 라벨로 링크를 구분해준다
        press_html = f" <span class='count'>{_h(press)}</span>" if press else ""
        label = _h(_truncate(title, 70))
        if link:
            seen_links.add(link)
            label = f"<a href='{_h(link)}' target='_blank' rel='noopener noreferrer'>{label}</a>"
        items.append(f"<li>{label}{press_html}</li>")
    if not items:
        return ""
    shown, rest = items[:RELATED_OPEN_LIMIT], items[RELATED_OPEN_LIMIT:]
    result = "<ul class='related' aria-label='관련 기사'>" + "".join(shown) + "</ul>"
    if rest:
        result += (
            f"<details class='related-more'><summary>나머지 {len(rest)}건</summary>"
            "<ul class='related' aria-label='나머지 관련 기사'>" + "".join(rest) + "</ul></details>"
        )
    return result


def _previous_title(article: Any) -> str:
    """같은 소식으로 본 전날 보고서의 제목. 없으면 새 소식이다."""
    return str(_field(article, "previous_title") or "").strip()


def _similar_issues(items: list[TaggedArticle]) -> dict[int, list[TaggedArticle]]:
    """카드마다 제목이 비슷한 다른 카드. 찾다가 실패하면 이 줄만 빠지고 보고서는 그대로 나간다."""
    try:
        return similar(items, SameStory(items))
    except Exception as exc:
        logger.warning("Similar issues skipped: %s", type(exc).__name__)
        return {}


def _similar_html(items: list[TaggedArticle], card_ids: dict[int, str]) -> str:
    """카드 아래의 접은 줄. 제목이 비슷할 뿐이므로 같은 소식이라고 부르지 않는다."""
    if not items:
        return ""
    rows = "".join(
        f"<li><a href='#{card_ids[id(item)]}' data-to-card>{_h(item.article.title or '')}</a>"
        f" <span class='count'>{_h(_primary_sector(item))}</span></li>"
        for item in items
    )
    return (
        f"<details class='similar'><summary>비슷한 소식 {len(items)}건</summary>"
        "<div class='note'>제목이 비슷한 카드입니다. 다른 사건일 수 있습니다.</div>"
        f"<ul class='related' aria-label='비슷한 소식'>{rows}</ul></details>"
    )


def _folded_html(items: list[TaggedArticle]) -> str:
    """업권을 정하지 못해 카드가 없는 이슈의 접은 목록. 한 줄에 제목·언론사·기사 수."""
    if not items:
        return ""
    rows: list[str] = []
    for item in items:
        a = item.article
        title, press, link, size = a.title or "", _shown_press(a), _primary_link(a), _cluster_size(a)
        label = _h(title)
        if link:
            label = f"<a href='{_h(link)}' target='_blank' rel='noopener noreferrer'>{label}</a>"
        meta = " · ".join(part for part in (press, f"기사 {size}건" if size > 1 else "") if part)
        hay = " ".join([title, press, source_domain(a), *(item.topics or [])])
        before = _previous_title(a)
        # 전날 제목을 읽는 쪽(continuity)은 줄의 첫 <span> 앞까지만 제목으로 본다.
        mark = f" <span class='count continued' title='어제: {_h(before)}'>어제에 이어</span>" if before else ""
        rows.append(
            f"<li data-folded-row data-hay='{_h(hay)}' data-topics='{_h('|'.join(item.topics or []))}'"
            f"{' data-continued' if before else ''}>"
            f"{label} <span class='count'>{_h(meta)}</span>{mark}</li>"
        )
    return (
        "<details class='folded' id='foldedIssues'>"
        f"<summary>업권을 정하지 못한 이슈 <span id='foldedCount'>{len(items)}</span>건</summary>"
        "<div class='note'>자동으로 업권을 붙이지 못해 카드로 싣지 않은 이슈입니다. 기사가 많은 순서입니다.</div>"
        "<ul class='folded__list'>" + "".join(rows) + "</ul></details>"
    )


def _mentions_html(items: list[TaggedArticle], card_ids: dict[int, str]) -> str:
    """대부 업권 자리 끝의 접은 목록. 카드가 있는 이슈는 그 카드로, 없는 이슈는 원문으로 간다."""
    if not items:
        return ""
    rows: list[str] = []
    for item in items:
        title, link, card = _h(item.article.title or ""), _h(_primary_link(item.article)), card_ids.get(id(item))
        original = f"href='{link}' target='_blank' rel='noopener noreferrer'"
        if card:
            label = f"<a href='#{card}' data-to-card>{title}</a>"
        else:
            label = f"<a {original}>{title}</a>" if link else title
        sector = _primary_sector(item) if card else "업권 미정"
        source = f" <a class='count' {original} aria-label='원문: {title}'>원문</a>" if card and link else ""
        rows.append(f"<li>{label} <span class='count'>{_h(sector)}</span>{source}</li>")
    return (
        "<details class='folded' id='lendingMentions'>"
        f"<summary>본문에서 대부업을 언급한 기사 {len(items)}건</summary>"
        "<div class='note'>대부업을 다루는 기사로 보지 않아 다른 자리에 놓은 이슈입니다. 제목을 누르면 놓인 카드로 가고, 카드가 없으면 원문이 열립니다.</div>"
        "<ul class='folded__list'>" + "".join(rows) + "</ul></details>"
    )


def render_html(
    report_date: datetime,
    tagged: list[TaggedArticle],
    keyword_trends: list[tuple[str, int]],
) -> str:
    date_str = report_date.strftime("%Y-%m-%d")

    by_sector, ordered_sectors = _build_visible_sector_buckets(tagged)
    visible_items = [item for s in ordered_sectors for item in by_sector.get(s, [])]
    top_items = _select_top_items(visible_items, limit=10)
    sector_counts = {s: len(by_sector.get(s, [])) for s in ordered_sectors}
    def pill_html(sector: str, count: int) -> str:
        return f"<button class='pill' type='button' aria-pressed='false' data-sector-pill data-sector='{_h(sector)}'><strong>{_h(sector)}</strong><span class='count'>{count}</span></button>"

    pills = [
        "<button class='pill active' type='button' aria-pressed='true' data-sector-pill data-sector='ALL'><strong>전체</strong><span class='count'>{}</span></button>".format(
            len(visible_items)
        )
    ]
    for s in ordered_sectors:
        count = sector_counts[s]
        if count <= 0:
            continue
        pills.append(pill_html(s, count))

    topic_counts: dict[str, int] = defaultdict(int)
    no_topic_count = 0
    for item in visible_items:
        topics = item.topics or []
        if not topics:
            no_topic_count += 1
        for topic in topics:
            topic_counts[topic] += 1
    topic_pills = [
        "<button class='pill active' type='button' aria-pressed='true' data-topic-pill data-topic='ALL'><strong>전체 주제</strong></button>"
    ]
    for topic, count in sorted(topic_counts.items(), key=lambda kv: (-kv[1], kv[0])):
        topic_pills.append(
            f"<button class='pill' type='button' aria-pressed='false' data-topic-pill data-topic='{_h(topic)}'><strong>{_h(topic)}</strong><span class='count'>{count}</span></button>"
        )
    if no_topic_count > 0:
        topic_pills.append(
            f"<button class='pill' type='button' aria-pressed='false' data-topic-pill data-topic='__NO_TOPIC__'><strong>주제 없음</strong><span class='count'>{no_topic_count}</span></button>"
        )

    mentions = lending_mentions(tagged)
    on_card = {id(item) for item in visible_items}
    card_ids = {id(item): f"mention-{n}" for n, item in enumerate(mentions, 1) if id(item) in on_card}
    near = _similar_issues(visible_items)
    for n, item in enumerate(visible_items, 1):
        if id(item) in near:  # 비슷한 소식은 서로 잇는다. 줄이 있는 카드가 곧 다른 카드가 가리키는 카드다
            card_ids.setdefault(id(item), f"card-{n}")

    def card_html(item: TaggedArticle, rank: int = 0) -> str:
        """``rank``는 Top 10의 자리. 업권 자리의 카드는 0이다."""
        is_top = rank > 0
        a = item.article
        sector = item.sectors[0] if item.sectors else "기타"
        topics = item.topics or []
        topic_joined = "|".join(topics)

        title = a.title or ""
        ai_lines = ai_summary_lines(a)
        # AI 3줄이 없을 때 표시할 문장 — 내용 거부 기사는 원본 스니펫으로 되돌아간다.
        summary = display_summary_text(a) if not ai_lines else (a.description or "")
        pub = _fmt_dt(getattr(a, "pub_date", None))
        ts = _ts_dt(getattr(a, "pub_date", None))
        press = _shown_press(a)

        naver = _link_naver(a)
        orig = _link_original(a)
        primary = _primary_link(a)

        rel = _relevance_value(a)
        cluster_id = _field(a, "cluster_id")
        cluster_size_int = _cluster_size(a)
        related_articles = _field(a, "related_articles") or []
        if not isinstance(related_articles, list):
            related_articles = []
        rel_label = None
        rel_class = ""
        rel_val = 0.0
        if isinstance(rel, float):
            rel_val = _relevance_sort_value_for_article(a, rel)
            rel_label, rel_class = _relevance_label_for_article(a, rel)

        cached = bool(getattr(a, "summary_cached", False))
        # AI 3줄이 있으면 검색 대상에 함께 넣는다(원본 요약도 계속 검색된다).
        # 내용 거부 기사의 description은 오염된 본문에서 만든 추출요약이므로
        # 검색 대상에서도 뺀다 — 넣어두면 무관한 키워드로 이 기사가 잡힌다.
        searchable_description = (
            "" if _field(a, "summary_rejection_reason") else (a.description or "")
        )
        hay = " ".join(
            [
                title,
                summary,
                searchable_description,
                " ".join(ai_lines),
                sector,
                press,
                source_domain(a),
                " ".join(topics),
            ]
        ).strip()

        btns: list[str] = []
        if naver:
            btns.append(
                f"<a class='btn small primary' href='{_h(naver)}' target='_blank' rel='noopener noreferrer'>네이버</a>"
            )
        if orig and orig != naver:
            btns.append(
                f"<a class='btn small' href='{_h(orig)}' target='_blank' rel='noopener noreferrer'>원문</a>"
            )
        if not btns and primary:
            btns.append(
                f"<a class='btn small primary' href='{_h(primary)}' target='_blank' rel='noopener noreferrer'>열기</a>"
            )

        # 배지 위계: 업권(1차) > TOP(강조) > 관련도/캐시/클러스터(보조) > 주제(가장 약함).
        # 모두 같은 `.badge` 기본형을 쓰고 수식 클래스로만 강도를 나눈다.
        badges = [f"<span class='badge badge--sector'>{_h(sector)}</span>"]
        if is_top:
            badges.append("<span class='badge badge--top'>TOP</span>")
        if rel_label is not None:
            badges.append(f"<span class='badge badge--soft {rel_class}'>Rel {rel_label}</span>")
        if cached:
            badges.append("<span class='badge badge--soft'>⚡ 캐시</span>")
        # 'AI 3줄' 메타 배지는 요약 패널 제목(`AI 핵심 요약`)과 중복이라 제거했다.
        if cluster_size_int > 1:
            badges.append(f"<span class='badge badge--soft'>관련 기사 {cluster_size_int}건</span>")
        before = _previous_title(a)
        if before:
            badges.append("<span class='badge badge--soft'>어제에 이어</span>")
        before_html = f"  <div class='note continued'>어제: {_h(before)}</div>" if before else ""
        topic_badges = (
            "".join(f"<span class='badge badge--topic'>{_h(t)}</span>" for t in topics)
            or "<span class='badge badge--topic'>주제 없음</span>"
        )
        related_html = _related_html(related_articles, primary) if cluster_size_int > 1 else ""

        # Top 10 카드와 업권별 카드가 같은 helper를 쓴다 — 상태 분기는 한 곳에만 있다.
        summary_panel = summary_panel_html(a)

        press_html = (
            f"<span class='meta-row__sep' aria-hidden='true'>·</span>"
            f"<span class='meta-row__press'>{_h(press)}</span>"
            if press
            else ""
        )

        anchor = f"top-{rank}" if rank else card_ids.get(id(item))
        anchor_html = f"id='{anchor}' tabindex='-1' " if anchor else ""

        return (
            f"<article class='card' data-card {anchor_html}"
            f"data-sector='{_h(sector)}' data-top={'1' if is_top else '0'} "
            f"data-hay='{_h(hay)}' data-topics='{_h(topic_joined)}' data-ts='{ts}' data-rel='{rel_val}' "
            f"data-cluster='{_h(str(cluster_id or ''))}' data-cluster-size='{cluster_size_int}' "
            f"data-url='{_h(primary)}'{' data-continued' if before else ''}>"
            f"  <div class='card-head'>"
            # 제목은 CSS로 3줄까지만 노출하므로 전체 제목을 title 속성으로도 확인할 수 있게 한다.
            f"    <h3 class='title'>"
            f"      <a href='{_h(primary)}' target='_blank' rel='noopener noreferrer' title='{_h(title)}' data-title>{_h(title)}</a>"
            f"    </h3>"
            # 토글 버튼 — 이름은 고정하고 저장 여부는 aria-pressed로만 바뀐다.
            f"    <button class='clip' type='button' title='기사 저장' aria-label='기사 저장' aria-pressed='false' data-clip>☆</button>"
            f"  </div>"
            f"  <div class='meta-row meta-row--primary'>"
            f"    <span class='meta-row__time'>{_h(pub)}</span>"
            f"    {press_html}"
            f"    {''.join(badges)}"
            f"  </div>"
            f"{before_html}"
            f"  <div class='meta-row meta-row--topics'>{topic_badges}</div>"
            f"  {summary_panel}"
            f"  {related_html}"
            f"  {_similar_html(near.get(id(item), []), card_ids)}"
            # margin-top:auto로 카드 하단에 붙는 영역 — 카드 높이가 달라도 링크 줄이 정렬된다.
            f"  <div class='actions card__actions'>{''.join(btns)}</div>"
            f"</article>"
        )

    top_cards = (
        "\n".join(card_html(it, rank) for rank, it in enumerate(top_items, 1))
        if top_items
        else "<div class='note'>해당 기간 Top 이슈가 없습니다.</div>"
    )

    sector_sections: list[str] = []
    for s in ordered_sectors:
        items = sorted(
            by_sector.get(s, []),
            key=lambda x: _ts_dt(getattr(x.article, "pub_date", None)),
            reverse=True,
        )
        if not items:
            continue
        cards = "\n".join(card_html(it) for it in items)
        section_note = "고신뢰 기타 기사만 최대 10건 표시" if s == "기타" else "섹터 클릭/검색/정렬 가능"
        sector_sections.append(
            f"<section data-group id='sec-{_h(s)}'>"
            f"  <div class='section-head'>"
            f"    <h2>{_h(s)}<span class='count'>{len(items)}</span></h2>"
            f"    <div class='note'>{_h(section_note)}</div>"
            f"  </div>"
            f"  <div class='grid'>{cards}</div>"
            f"  <div class='load-more-wrap'><button class='btn' type='button' data-load-more data-offset='20'>더보기</button></div>"
            f"{_mentions_html(mentions, card_ids) if s == LENDING_SECTOR else ''}"
            f"</section>"
        )
    if mentions and not by_sector.get(LENDING_SECTOR):  # 대부 카드가 없는 날에도 언급한 기사는 보인다
        sector_sections.insert(0, _mentions_html(mentions, card_ids))

    if keyword_trends:
        chips = []
        for kw, n in keyword_trends[:20]:
            chips.append(
                f"<span class='kchip'>{_h(kw)} <span class='n'>{n}</span></span>"
            )
        chips_html = "<div class='kchips'>" + "".join(chips) + "</div>"
    else:
        chips_html = "<div class='note'>키워드 데이터 없음</div>"

    new_only = (
        '<label class="toggle"><input id="newOnly" type="checkbox"/> 새 소식만</label>'
        if any(_previous_title(item.article) for item in tagged)
        else ""
    )

    html_page = f"""<!doctype html>
<html lang="ko" data-theme="light">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>금융권 일일 언론동향 {date_str}</title>
  <style>{_UI_CSS}</style>
</head>
<body>
  <div class="report-shell">
    <header class="report-header">
      <div class="report-header__identity">
        <h1>금융권 일일 언론동향 <span class="report-header__date">({date_str})</span></h1>
        <div class="meta">대부업권 우선 · 전 금융업권 주요 기사 요약</div>
      </div>
      <div class="report-header__actions">
        <span id="savedCount" class="status-chip" role="status" aria-live="polite">저장 0건</span>
        <button id="themeBtn" class="btn" type="button" aria-label="다크 모드로 전환">다크</button>
      </div>
    </header>

    {_top_lines_html(top_items)}
    <section class="report-controls" aria-label="검색 및 필터">
      <div class="report-controls__primary">
        <div class="input" title="제목/요약/업권/주제에서 검색">
          <span class="input__icon" aria-hidden="true">🔎</span>
          <input id="searchInput" type="text" aria-label="기사 검색" placeholder="키워드로 검색 (예: 연체, PF, 국민연금)"/>
        </div>
        <span class="select"><label class="select__label" for="sortSel">정렬</label><select id="sortSel"><option value="new" selected>최신순</option><option value="rel">관련도순</option></select></span>
        <label class="toggle"><input id="topOnly" type="checkbox"/> Top만</label>
        <label class="toggle"><input id="favOnly" type="checkbox"/> 저장만</label>
        {new_only}
        <span id="resultCount" class="status-chip" role="status" aria-live="polite">전체 {len(visible_items)}건</span>
      </div>
      <div class="report-controls__filters">
        <div class="filter-group" role="group" aria-labelledby="sectorFilterLabel">
          <span class="filter-group__label" id="sectorFilterLabel">업권 필터</span>
          <div class="nav-wrap" data-scroll-hint><div class="nav">{''.join(pills)}</div><span class="nav-hint left" aria-hidden="true">‹</span><span class="nav-hint right" aria-hidden="true">›</span></div>
        </div>
        <div class="filter-group" role="group" aria-labelledby="topicFilterLabel">
          <span class="filter-group__label" id="topicFilterLabel">주제 필터</span>
          <div class="nav-wrap" data-scroll-hint><div class="nav">{''.join(topic_pills)}</div><span class="nav-hint left" aria-hidden="true">‹</span><span class="nav-hint right" aria-hidden="true">›</span></div>
        </div>
      </div>
    </section>

    <main class="report-content">
      <div id="emptyState" class="note empty-state" style="display:none;">필터 조건에 맞는 기사가 없습니다. 검색어/필터를 조정해 보세요.</div>
      <section data-group id="sec-TOP"><div class="section-head section-head--top"><h2>오늘의 Top 이슈 10<span class="count">{len(top_items) if top_items else 0}</span></h2><div class="note">전 금융권 주요 기사 중 대부·시장 영향도가 큰 이슈 우선</div></div><div class="grid">{top_cards}</div><div class='load-more-wrap'><button class='btn' type='button' data-load-more data-offset='20'>더보기</button></div></section>
      {''.join(sector_sections)}
      {_folded_html(folded_report_items(tagged))}
      <section data-group id="sec-KW"><div class="section-head"><h2>키워드 트렌드</h2><div class="note">상위 20개</div></div>{chips_html}</section>
      <div class="footer">본 리포트는 Naver News Search API 기반으로 자동 생성되었습니다.<br>AI가 기사 본문을 3줄로 정리한 경우 <strong>AI 핵심 요약</strong>으로 표시하며, AI 요약이 적용되지 않은 경우 <strong>기사 미리보기</strong>를 표시합니다.</div>
    </main>
  </div>
  <script>{_UI_JS}</script>
</body>
</html>
"""
    return html_page


# -----------------------------
# write_report / write_index 유지
# -----------------------------



def write_report(
    report_date: datetime,
    markdown_text: str,
    output_dir: Path,
    html_override: str | None = None,
) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    date_str = report_date.strftime("%Y-%m-%d")
    md_path = output_dir / f"{date_str}.md"
    html_path = output_dir / f"{date_str}.html"

    md_path.write_text(markdown_text, encoding="utf-8")

    if html_override:
        html_path.write_text(html_override, encoding="utf-8")
        return {"markdown": md_path, "html": html_path}

    html_content = markdown.markdown(
        markdown_text,
        extensions=["tables"],
        output_format="html5",
    )

    html_page = (
        "<!doctype html>\n"
        "<html lang='ko'>\n"
        "<head>\n"
        "  <meta charset='utf-8'/>\n"
        "  <meta name='viewport' content='width=device-width, initial-scale=1'/>\n"
        f"  <title>금융권 일일 언론동향 {date_str}</title>\n"
        f"  <style>{_LIGHT_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        "  <div class='wrap'>\n"
        "    <div class='header'>\n"
        "      <div class='header-top'>\n"
        f"        <div>\n"
        f"          <h1>금융권 일일 언론동향 <span style='color:var(--muted)'>({date_str})</span></h1>\n"
        "          <div class='meta'>대부업권 우선 · 전 금융업권 주요 기사 요약</div>\n"
        "        </div>\n"
        "        <div class='pills'>\n"
        "          <div class='pill'>생성: 자동</div>\n"
        "          <div class='pill'>출처: Naver News Search API</div>\n"
        "        </div>\n"
        "      </div>\n"
        "      <div class='notice'>Tip: 기사 제목을 클릭하면 원문으로 이동합니다. "
        "(AI가 기사 본문을 3줄로 정리한 경우 AI 핵심 요약으로 표시하며, "
        "AI 요약이 적용되지 않은 경우 기사 미리보기를 표시합니다)</div>\n"
        "    </div>\n"
        "    <div class='main'>\n"
        f"{html_content}\n"
        "    </div>\n"
        "    <div class='footer'>\n"
        "      본 리포트는 자동 생성 문서입니다. 분류/필터 기준은 향후 학습 데이터에 따라 개선됩니다.\n"
        "    </div>\n"
        "  </div>\n"
        "</body>\n"
        "</html>"
    )

    html_path.write_text(html_page, encoding="utf-8")
    return {"markdown": md_path, "html": html_path}


def write_index(recent_reports: list[Path], output_dir: Path) -> Path:
    index_path = output_dir / "index.html"

    items = []
    for path in recent_reports:
        items.append(
            f"<li style='margin:10px 0;'>"
            f"<a style='font-weight:700;' href='{path.name}'>{path.stem}</a>"
            f" <span style='color:var(--muted); font-size:12px;'>리포트 보기</span>"
            f"</li>"
        )
    links = "\n".join(items) if items else "<li>리포트가 아직 없습니다.</li>"

    html_page = (
        "<!doctype html>\n"
        "<html lang='ko'>\n"
        "<head>\n"
        "  <meta charset='utf-8'/>\n"
        "  <meta name='viewport' content='width=device-width, initial-scale=1'/>\n"
        "  <title>리포트 모아보기</title>\n"
        f"  <style>{_LIGHT_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        "  <div class='wrap'>\n"
        "    <div class='header'>\n"
        "      <div class='header-top'>\n"
        "        <div>\n"
        "          <h1>최근 14일 리포트</h1>\n"
        "          <div class='meta'>날짜를 클릭하면 해당 리포트를 열 수 있습니다.</div>\n"
        "        </div>\n"
        "        <div class='pills'>\n"
        "          <div class='pill'><a href='./'>폴더</a></div>\n"
        "        </div>\n"
        "      </div>\n"
        "    </div>\n"
        "    <div class='main'>\n"
        f"      <ul style='list-style: none; padding-left:0; margin:0;'>{links}</ul>\n"
        "    </div>\n"
        "  </div>\n"
        "</body>\n"
        "</html>"
    )

    index_path.write_text(html_page, encoding="utf-8")
    return index_path

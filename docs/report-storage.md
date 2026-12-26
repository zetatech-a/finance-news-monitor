# 보고서 저장 방식 조사

- 작성: 2026-12-11 (계획 `docs/plans/maintenance-baseline.md` U1, 조사 단위)
- 기준 커밋: `22e508fec81f491ba2396f85cf66236429b465de` (`origin/main`, 2026-12-11 `Daily report`)
- 측정 클론: 전체 이력 클론 (`git fetch --unshallow` 후, `git rev-parse --is-shallow-repository` = `false`)
- 범위: 조사만 한다. `reports/` 파일, 워크플로, git 이력은 바꾸지 않았다.
- 출처: HQ `products/finance-news-monitor.md` "다음 할 일: 보고서 커밋 분리 방식 검토"

## 1. 현황 수치

모든 명령은 저장소 루트에서, `SHA=22e508fec81f491ba2396f85cf66236429b465de`로 실행한다.

| 항목 | 값 | 측정 명령 |
|---|---|---|
| `main` 전체 커밋 수 | 569 | `git rev-list --count $SHA` |
| 그중 `Daily report` 커밋 | 311 (55%) | `git log $SHA --grep='Daily report' --oneline \| wc -l` |
| `Daily report` 첫 커밋 / 마지막 커밋 | 2026-02-06 / 2026-12-11 | `git log $SHA --grep='Daily report' --format=%cs \| tail -1` (첫), `\| head -1` (마지막) |
| 월별 `Daily report` 커밋 | 2026-03~11 매달 30~32개 | `git log $SHA --grep='Daily report' --format=%cd --date=format:%Y-%m \| sort \| uniq -c` |
| 기준 커밋 트리의 `reports/` 크기 | 132.7 MiB (저장소 트리 전체 134.7 MiB) | `git ls-tree -r -l $SHA reports/ \| awk '{t+=$4} END{print t/1048576}'` |
| 기준 커밋 팩 크기 | 145.6 MiB (전체 클론, `size-pack`) | `git count-objects -vH` |
| 이력 blob 중 `reports/` 경로 비중 | 145.8 MiB 중 145.1 MiB (디스크 기준, 반올림 100%) | `git rev-list --objects $SHA \| git cat-file --batch-check='%(objecttype) %(objectsize:disk) %(rest)' \| awk '$1=="blob"{t+=$2; if($3 ~ /^reports\//) r+=$2} END{print t/1048576, r/1048576}'` |

`reports/` 하위 폴더별 (기준 커밋 트리, `git ls-tree -r -l $SHA reports/`를 폴더별로 합산):

| 폴더 | 파일 수 | 크기 |
|---|---|---|
| `reports/` 최상위 (`YYYY-MM-DD.md`·`.html`, `index.html`) | 123 | 48.3 MiB |
| `reports/_candidates/` | 91 | 40.0 MiB |
| `reports/_metrics/` | 546 | 35.5 MiB |
| `reports/_cache/` | 2 | 8.8 MiB |
| `reports/_sent/` | 91 | 33.3 KiB |

- 계획 작성 시점 참고치(2026-12-09: 커밋 563 중 `Daily report` 309, `reports/` 134M, 팩 약 144MiB)와 같은 흐름이다. 이틀 사이 커밋 6개, `Daily report` 2개가 늘었다.
- 해석: git 이력의 무게는 사실상 전부 `reports/`에서 온다. 트리 크기는 보존 정책(`scripts/prune_reports.py`) 덕에 일정 범위에 머물지만, 지운 파일도 이력에는 남아 팩은 계속 커진다.

## 2. 다음 실행이 git에서 다시 읽는 상태

`daily.yml`은 `actions/checkout`(`fetch-depth: 0`) 뒤 `git pull --rebase origin main`을 두 번 하고, 실행 끝에 `git add reports/` → `Daily report` 커밋 → `pull --rebase`·`push`(3회 재시도)한다. 다음 실행은 이 커밋을 다시 읽는다.

| 파일 | 읽는 곳 | 없어지면 |
|---|---|---|
| `reports/_sent/YYYY-MM-DD_email_sent.json` | `scripts/phase5_delivery.py` `precheck` (`marker_path`) | 여러 크론 트리거(외부 Cloudflare Cron 포함)가 같은 날 **중복 발송** |
| `reports/_cache/summary_cache.json` | `src/run_daily.py` `load_cache` | 요약을 다시 만든다(비용·시간 증가, 결과는 같아야 함) |
| `reports/_cache/gemini_summary_cache.json` | `src/run_daily.py` `load_gemini_cache` | Gemini 요청 수 증가, 무료 한도 소진 위험 |
| `reports/_candidates/*_candidates.csv` (최근 21일) | `scripts/refresh_relevance_candidate_model.py` (`--lookback-days 21`) | 후보 모델 학습 입력 감소 → `--best-effort`로 건너뜀 |
| `reports/_candidates/*` (임의 날짜) | `scripts/evaluate_cluster_review.py`, 라벨 표본 스크립트(`make_relevance_labeling_sample.py` 등), replay 테스트의 실제 데이터 재현 | 분석·재현 불가 |
| `reports/YYYY-MM-DD.html` (당일) | `src/notify_email.py`(첨부), `phase5_delivery.py mark-sent` | 당일 발송 불가 (이전 보고서로 대체 금지) |
| `reports/*.html` (최근) | `src/run_daily.py` `write_index` → `reports/index.html` (최근 14개) | 인덱스 목록이 비어 보임 |

- 보존: `daily.yml`이 `prune_reports.py --report-keep-days 60`을 부른다. 일별 보고서 60일, `_candidates`·`_metrics`·`_sent` 90일, `index.html`·`_cache/`는 지우지 않는다.
- `reports/index.html`을 GitHub Pages로 공개하는지는 `[미확인]` (Pages API가 이 세션 프록시에서 막힘, HTTP 403). 저장 위치를 옮길 때 소유자가 확인해야 한다.

## 3. 분리 방식 후보

지킬 불변 조건 (`AGENTS.md`): 메일은 오늘 보고서로만 보낸다(이전 보고서 대체 금지), `daily.yml` 동시성 `cancel-in-progress: false`, `reports/` 수동 편집 금지, 메일은 BCC 한 번에 보낸다.

| 후보 | 방식 | 영향받는 헌장 지표 | 불변 조건·상태 영향 | 구현 시 바꾸는 것 | 되돌리는 법 |
|---|---|---|---|---|---|
| **A. 현행 유지(정리만)** | `reports/`를 계속 `main`에 커밋. 필요하면 보존 기간만 조정 | 없음 (당일 발송 성공률은 현재 수준 유지) | 변화 없음. `_sent` 중복 방지 그대로 | 없음, 또는 `daily.yml`의 `prune_reports.py` 인수 (감시 등급) | 인수 원복 |
| B. 고아 브랜치(예: `reports`)에 커밋 | `daily.yml`이 `reports` 브랜치를 `reports/`에 worktree로 받아 읽고, 끝나면 그 브랜치에 커밋·push | 당일 발송 성공률: `_sent`를 다른 브랜치에서 읽게 되므로 precheck·mark-sent 경로가 바뀐다. 실수하면 중복 발송 또는 미발송 | `main` 이력은 깨끗해진다. 동시성 규칙 유지 필요. 기존 이력은 그대로(재작성 안 함) | `daily.yml`, 필요 시 `phase5_delivery.py`·`run_daily.py`의 경로 인수, 테스트. 기존 `reports/` 이전 커밋 1회 | 워크플로 원복 후 `reports` 브랜치 내용을 `main`에 다시 커밋 |
| C. 별도 저장소 | 보고서 전용 저장소에 커밋 | B와 같음 + 다른 저장소 쓰기 권한 실패가 발송 이후 상태 저장 실패로 이어질 수 있음 | 기본 `GITHUB_TOKEN`으로는 다른 저장소에 쓸 수 없어 **새 비밀값**(배포 키·PAT)이 필요 | `daily.yml`, 새 저장소·비밀값(소유자 작업) | 워크플로 원복 |
| D. Actions 아티팩트·캐시 | 상태 파일을 아티팩트/캐시로 넘김 | 당일 발송 성공률에 **해로움**: 캐시는 7일 미사용 시 축출, 아티팩트는 보존 기간이 지나면 사라지고 다음 실행이 직접 내려받아야 한다. `_sent`를 잃으면 중복 발송 | `_sent`·캐시를 git 밖에 두면 크론 경합 시 일관성 보장이 약함 | `daily.yml` 대폭 수정 | 워크플로 원복 |

공통: B·C·D 모두 `.github/workflows/daily.yml`을 바꾼다. 게이트 v4(2026-12-26)에서 B·D는 감시 등급이라 독립 리뷰가 끝나면 병합되고, 비밀값이 느는 C는 소유자 `/승인`이 필요하다. 이미 쌓인 이력(팩 145.6 MiB)은 어느 후보로도 줄지 않는다. 줄이려면 이력 재작성과 force-push가 필요하고, 에이전트 실행 대상이 아니다.

## 4. 추천

**A. 현행 유지(정리만).**

- 근거: 분리의 이득은 `main` 이력의 읽기 편의와 클론 크기다. 해가 된다는 증거(발송 실패, 시간 초과, 저장소 한도 경고)는 없다. 반면 B~D는 모두 `_sent` 중복 방지 경로를 바꿔 헌장 1번 지표(당일 발송 성공률)를 위험에 둔다.
- 에이전트 실행에 주는 영향: 전체 클론이 약 146 MiB다. 대기열 세션은 얕은 클론으로 시작하므로 영향이 작다. 얕은 클론의 replay 테스트 실패는 계획 U3이 다룬다.
- 다시 볼 신호: 팩이 GitHub 권장 저장소 크기(1 GB)의 절반에 가까워지거나, `daily.yml`의 checkout(`fetch-depth: 0`) 시간이 실행 시간 예산을 압박할 때. 그때는 B를 우선 검토한다 (기본 토큰으로 가능하고 새 비밀값이 필요 없음).
- 정리 범위로 고려할 만한 것: `_metrics/` 보존 기간 단축(파일 546개, 35.5 MiB). 단, 트리만 줄고 이력은 그대로라 효과가 작다. 소유자가 원할 때만 `daily.yml` 인수 변경으로 한다.

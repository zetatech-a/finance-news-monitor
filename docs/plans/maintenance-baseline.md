# 계획: 유지보수 기반 정리 (보고서 저장 조사·브랜치 목록·얕은 클론 테스트)

<!--
원본: zetatech-development-hq standards/plans/_template.md
위치: 제품 저장소 docs/plans/<slug>.md (slug는 영문 소문자·숫자·.-_)
작성: 에이전트(issue-to-pr 8절, HQ 수신함) 또는 본인. 게이트를 통과하면 자동 병합된다 (v3: 소유자 승인 불필요).
진행 상황은 이 파일이 아니라 병합된 PR의 plan-unit 표지로 센다. 바꾸려면 새 PR로 고치거나 새 계획을 연다.
-->

- 작성: 2026-12-09 (에이전트 초안, 계획 대기열 예약 실행)
- 목표: 유지보수 모드 방침에 맞춰 기능은 늘리지 않고, HQ 제품 문서의 "다음 할 일"에 남은 보고서 커밋 분리 검토와 원격 브랜치 정리를 소유자가 결정할 수 있는 조사 문서로 만든다. 클라우드 에이전트 세션(얕은 클론)에서 전체 테스트가 변경과 무관하게 실패하는 문제를 없앤다. 헌장 성공 지표 3개를 잴 수 있게 기준선과 측정 방법을 정한다.
- 근거:
  - HQ `products/finance-news-monitor.md` "현재 상태"(보고서를 `main`에 매일 커밋 → `main` 이력 오염, 분리 검토 대상 / 병합 완료 원격 브랜치 미삭제, 정리는 환경 구축 후)와 "다음 할 일"(보고서 커밋 분리 방식 검토). "방침"(신규 기능 개발 최소화, 안정 운영 우선)
  - `AGENTS.md` `Commands`(얕은 클론에서 replay 테스트 4개가 변경과 무관하게 실패), `docs/ARCHITECTURE.md` "Reports Directory"·"Test Suite"
  - HQ `decisions/2026-12-08-automation-v3-autonomy-first.md`(되돌릴 수 없는 외부 작업은 실행하지 않고 결정 대기에 올림)
  - 열린 Issue: 없음 (2026-12-09 확인). HQ 최신 주간 기록(`weekly/2026-W49.md`)에 이 저장소의 `구조화 후보` 없음
- 성공 기준: 2027-01-15까지 `git clone --depth 1`로 만든 클론에서 `python -m pytest tests/ -q`의 실패 수가 0이고(현재 4), 헌장 지표 3개 중 3개에 측정 명령이 있는 기준선 문서가 `main`에 있다.
- 중단 기준: U1~U5 중 어느 PR이든 병합된 뒤 `reports/_sent/`에 평일 표지 누락이 1일이라도 생기거나, 전체 이력 CI(`ci.yml`)의 `-rs` 출력에 replay 테스트 skip이 1건이라도 나타나면 다음 단위를 멈추고 방향을 다시 본다.
- 종료 조건: U1~U5의 `plan-unit` 표지를 단 PR이 모두 병합되어 있다.

## 이전 계획 회고

첫 계획 (이 저장소의 대기열 첫 계획).

## 방향 메모

<!-- 2026-12-09 소급 작성 (HQ decisions/2026-12-09-plan-quality-layer.md 7절 시범 운영). 원래 계획에는 방향 대안 비교가 없었다. -->

- 헌장: HQ `products/finance-news-monitor.md` § 헌장 v1.0.0
  - 사명(인용): "대부업권 중심의 국내 금융 뉴스를 매일 걸러 묶고 요약해, 업무에 필요한 기사만 당일 보고서로 받아 보게 하는 일간 모니터. 유지보수 모드에서 **안정 운영**을 우선한다."
  - 비목표(인용): 신규 기능을 넓히지 않는다(기능 추가는 성공 지표를 움직이는 경우로 한정) · 이전 보고서로 당일 발송을 대신하지 않는다
  - 성공 지표: 당일 발송 성공률(월) · 관련성 품질(측정 표본·라벨 방식 `[소유자 확인]`, 측정 방법은 다음 계획의 조사 단위로) · 운영 개입(월)
- 증거: `reports/_sent`에 2026-09-10~2026-12-09 평일 65일 중 65일 발송 표지(검토자 측정). 얕은 클론에서 `pytest` 4개 실패(재현). `models/`는 git 이력에 없음(`git log -- models/` 결과 없음).

| 대안 | 움직이는 헌장 지표 | 기대효과 | 비용 | 위험 |
|---|---|---|---|---|
| A. 위생 조사 2개 + 테스트 하네스 1개 (원래 범위) | 직접 없음 (U3이 에이전트 실행의 거짓 실패를 줄여 안정 운영을 간접 지원) | 싸고 되돌릴 수 있음 | 단위 3개 | 지표가 움직이지 않음 |
| **B. A + 지표 측정 확립 (채택)** | 3개 지표 모두 측정 가능 | 헌장이 요구한 측정 조사를 수행 | 조사 단위 2개 추가, 문서만 | 낮음 |
| C. 발송 신뢰성 보강(`daily.yml` 실패·지연 감지, `_sent` 연속성 테스트) | 당일 발송 성공률 | 발송 보호 | 워크플로 변경은 소유자 병합 | 현재 측정값에 누락이 없어 효과 증명이 어려움 |

- 선택: B, 범위 모드 **선택 확장**(조사 단위 U4·U5만 추가, 기능·워크플로 변경 없음).
- U2(원격 브랜치 목록)는 헌장 지표와 무관하다. HQ 제품 문서 "다음 할 일"을 닫고 대기열 1회 비용이라 유지한다.
- 위험한 전제: ① 운영 모델이 있다 → `models/`가 git에 없어 U4에서 `run_daily`가 실제로 어느 폴백 모드로 도는지 먼저 확인한다. ② 보고서 저장 위치를 옮겨도 발송이 안전하다 → U1 표에 지표 영향 열을 두고, 해가 되는 증거가 없으면 추천 기본값을 "현행 유지(정리만)"로 한다.

## 의존 관계

U1~U5 모두 독립. 보고서 분리 구현과 브랜치 삭제는 U1·U2 결과와 소유자 결정 뒤의 일이라 이 계획에 넣지 않는다 (`## 다음 계획 후보`).

## U1. 보고서 저장 방식 조사 (조사 단위)

- 의존: 없음
- 파일: `docs/report-storage.md`(신규), `docs/ARCHITECTURE.md`("Reports Directory" 표)
- 보호 경로: 없음
- 종료 조건: `docs/report-storage.md`에 현황 수치(측정 명령 포함), 파이프라인이 git에서 다시 읽는 상태 파일 목록, 분리 방식 후보별 불변 조건 영향 표, 추천안이 있고 코드·워크플로 변경은 없다.
- 검증: `python -m pytest tests/ -q`, `git diff --check`, 문서에 고정한 기준 커밋 SHA로 측정 명령을 다시 실행해 수치가 일치하는지 확인(`git rev-list --count <sha>`, `git log <sha> --grep='Daily report' --oneline | wc -l`, `git ls-tree -r -l <sha> reports/`). 팩 크기는 측정한 클론 종류(전체·얕은)를 함께 적는다
- 메모:
  - 출처: HQ `products/finance-news-monitor.md` "다음 할 일: 보고서 커밋 분리 방식 검토"
  - 측정할 것: `main` 전체 커밋 수 대비 `Daily report` 커밋 수, `reports/` 하위 폴더별 크기, 팩 크기. 계획 작성 시점 참고치(2026-12-09, 이 세션 측정): 커밋 563개 중 `Daily report` 309개, `reports/` 134M(`_candidates` 40M, `_metrics` 37M, `_cache` 8.9M, `_sent` 368K), 팩 약 144MiB
  - 분리로 깨지면 안 되는 것(`daily.yml`이 커밋한 파일을 다음 실행이 다시 읽음): `reports/_sent/`(크론 중복 발송 방지), `reports/_cache/summary_cache.json`·`gemini_summary_cache.json`, 후보 모델 학습의 `_candidates` 21일 조회 구간, `scripts/prune_reports.py` 보존 기간, `index.html`. 불변 조건: 오늘 보고서로만 발송, 이전 보고서로 대체 금지, `daily.yml` 동시성 `cancel-in-progress: false`, `reports/` 수동 편집 금지
  - 후보별 표에 "영향받는 헌장 지표" 열을 둔다(특히 `_sent` 중복 방지와 당일 발송 성공률). 지표에 해가 된다는 증거가 없으면 추천 기본값은 "현행 유지(정리만)"다
  - 후보 예: 현행 유지(정리만), 별도 브랜치(예: 고아 브랜치)에 보고서 커밋, 별도 저장소, Actions 아티팩트·캐시. 각 후보의 되돌리는 법과 구현 시 `.github/workflows/daily.yml`(보호 경로, `.github/**`) 변경 여부를 적는다
  - `docs/ARCHITECTURE.md` "Reports Directory" 표에 `reports/_cache/gemini_summary_cache.json` 행이 빠져 있다(구조도 70행·README 370행에는 있음). 같은 PR에서 행을 추가한다
  - 이 단위는 조사만 한다. `reports/` 파일, 워크플로, 이력 재작성은 하지 않는다

## U2. 원격 브랜치 정리 목록 (조사 단위)

- 의존: 없음
- 파일: `docs/maintenance/remote-branches.md`(신규)
- 보호 경로: 없음
- 종료 조건: `docs/maintenance/remote-branches.md`가 `main`을 뺀 모든 원격 브랜치를 head SHA, 병합 여부(근거: `origin/main` 조상 여부 또는 병합된 PR 번호), 삭제 권고·복구 명령과 함께 나열하고, 브랜치는 하나도 삭제되지 않았다.
- 검증: 문서에 측정 시각과 `git ls-remote --heads origin` 스냅샷을 그대로 남기고, 스냅샷의 줄 수가 문서의 행 수 + 1(`main`)과 일치한다(이후 브랜치 수는 병합·자동 삭제로 바뀐다). `git diff --check`, `python -m pytest tests/ -q`
- 메모:
  - 출처: HQ `products/finance-news-monitor.md` "원격 브랜치 78개 (병합 완료 72개 미삭제 — 정리는 환경 구축 후)". 2026-12-09 측정 시 원격 브랜치는 `main` 포함 80개
  - 스쿼시 병합 브랜치는 `origin/main`의 조상이 아니므로 PR API(`gh api "repos/zetatech-a/finance-news-monitor/pulls?state=all&head=zetatech-a:<branch>"`)로 병합 여부를 확인한다. 열린 PR이나 병합되지 않은 브랜치는 "보존"으로 표시한다. 열린 PR의 head 브랜치(이 단위 PR 자신 포함)는 "보존(열린 PR)" 행으로 포함한다
  - 삭제는 되돌리기 어려운 데이터 삭제라 실행하지 않는다. 소유자용 삭제 명령과 SHA 기반 복구 명령(`git push origin <sha>:refs/heads/<branch>`)만 적고 PR `## 결정 대기`에 올린다
  - "Automatically delete head branches"는 2026-12-08부터 켜져 있어(HQ `playbooks/setup-checklist.md`) 목록은 그 이전 브랜치가 대상이다

## U3. 얕은 클론에서 git 이력 의존 테스트를 명시적으로 건너뛰기

- 의존: 없음
- 파일: `tests/conftest.py` 또는 git 이력을 읽는 테스트 파일(`tests/test_cluster_replay_reproducibility.py`, `tests/test_replay_matcher_revision.py`, `tests/test_period_particle_review.py` 등), `AGENTS.md` `Commands`, `docs/ARCHITECTURE.md` "Test Suite"
- 보호 경로: 없음 (`AGENTS.md`의 보호 절은 `Autonomy`·`Hard boundaries`뿐)
- 종료 조건: `git clone --depth 1`로 만든 클론에서 `python -m pytest tests/ -q`가 실패 0개(해당 테스트는 얕은 클론 사유로 skip)이고, 전체 이력 클론에서는 같은 테스트가 skip 없이 실행되어 통과한다.
- 검증: 얕은 클론과 전체 클론 각각에서 `python -m pytest tests/ -q -rs` 결과 비교(얕은 클론의 skip 사유 문자열에 `git fetch --unshallow`가 있는지 확인), `git diff --check`
- 메모:
  - 출처: `AGENTS.md` `Commands` "In a shallow clone ... 4 replay tests fail for reasons unrelated to your change". 계획 대기열·라벨 실행은 얕은 클론에서 시작하므로 매 실행이 `git fetch --unshallow`에 기댄다
  - 건너뛰기 조건은 `git rev-parse --is-shallow-repository`가 `true`일 때만으로 한정한다. 전체 이력에서 기준 커밋이 없으면 지금처럼 실패해야 한다(실패를 숨기지 않는다). CI(`ci.yml`)는 `fetch-depth: 0`이라 계속 실행된다
  - 먼저 얕은 클론에서 실패하는 테스트 목록을 실제로 확인한 뒤 고친다(AGENTS.md의 "4개"는 기록 시점 수치)
  - skip 사유 문자열에 `git fetch --unshallow` 명령을 넣는다. `src/pipeline/issue_cluster.py`·`text_matcher.py`를 바꾸는 PR은 로컬에서도 unshallow 후 실행해야 replay 검증이 돈다는 문구를 `AGENTS.md` `Commands`에 유지한다(CI는 `fetch-depth: 0`이라 안전망은 남는다)
  - `AGENTS.md` `Commands`의 해당 줄과 `docs/ARCHITECTURE.md` "Test Suite"를 같은 PR에서 새 동작에 맞게 고친다

## U4. 관련성 품질 측정 방법 조사 (조사 단위)

- 의존: 없음
- 파일: `docs/metrics/relevance-quality.md`(신규)
- 보호 경로: 없음
- 종료 조건: 문서에 ① 운영 모델 파일 유무와 `run_daily`가 실제로 쓰는 분류 모드(`candidate_hybrid`·`rule_only` 등)를 코드·최근 `daily.yml` 로그로 확인한 결과, ② 측정 표본 후보 2개 이상(예: `reports/_candidates/*.csv`의 날짜별 무작위 n건)과 라벨 방식 후보 2개 이상(소유자 라벨, 규칙 기반 근사 등)의 비용·편향 비교, ③ 추천안이 있고, 코드·모델·워크플로 변경은 없다.
- 검증: `python -m pytest tests/ -q`, `git diff --check`
- 메모: 2026-12-09 소급 검토에서 추가 (계획 검토 1·3). 근거: 헌장 지표 "관련성 품질 … 측정 방법은 다음 계획의 조사 단위로". `models/`는 git 이력에 없다(`git log -- models/` 결과 없음). 반면 `train_model.yml`은 `git add models/relevance.joblib`, `src/run_daily.py`는 `models/relevance.joblib`를 운영 모델 경로로 쓴다. 라벨 방식 선택은 소유자 확인 사항(결정 대기 4). 후보 모델을 운영 모델 경로에 쓰지 않는다(`AGENTS.md` Hard boundaries).

## U5. 당일 발송 성공률·운영 개입 기준선 (조사 단위)

- 의존: 없음
- 파일: `docs/metrics/baseline.md`(신규)
- 보호 경로: 없음
- 종료 조건: 기준 커밋 SHA와 기간을 박고, ① 평일 수 대비 `reports/_sent/*_email_sent.json` 표지가 있는 날 수(당일 발송 성공률), ② 같은 기간 `daily.yml` 실패·재실행 run 수(`gh api .../actions/workflows/daily.yml/runs`, 운영 개입의 근사)가 측정 명령과 함께 문서에 있다.
- 검증: 문서의 명령을 기준 SHA·기간으로 다시 실행해 같은 값, `python -m pytest tests/ -q`, `git diff --check`
- 메모: 2026-12-09 소급 검토에서 추가 (계획 검토 2). 검토자 측정 참고치: 2026-09-10~2026-12-09 평일 65일 중 65일 발송 표지. 워크플로를 dispatch하지 않고 끝난 run만 읽는다.

## 계획 검토

2026-12-09 소급 검토 (HQ `decisions/2026-12-09-plan-quality-layer.md` 7절 시범 운영). 맥락 없는 서브에이전트가 이 계획, 헌장 v1.0.0, HQ `standards/plans/review-rubric.md`만 받아 검토했고, 지적 3은 `git log -- models/`로 다시 확인했다.

| 번호 | 분류 | 항목 | 지적 | 처리 |
|---|---|---|---|---|
| 1 | 전제 도전 | P2·K2 | 헌장 성공 지표 3개 중 어느 것도 움직이는 단위가 없고, 헌장이 다음 계획에 넘긴 관련성 품질 측정 조사를 결정 대기 3이 배제했다 | U4 추가(측정 조사, 코드 변경 없음), 결정 대기 3 문구 수정, 결정 대기 4 |
| 2 | 취향 | P2·P5 | 당일 발송 성공률 기준선을 저장소에서 바로 잴 수 있는데 쓰이지 않았다 | U5 추가 |
| 3 | 기계적 | K5·P1 | 헌장이 데이터 출처로 든 `models/`가 git 이력에 없다 | U4 종료 조건 ①에 확인 추가 |
| 4 | 기계적 | K3·E3 | U1 "측정 명령을 다시 실행해 수치 일치"는 매일 바뀌는 수치라 지킬 수 없다 | 기준 커밋 SHA 고정 |
| 5 | 기계적 | K3·E3 | U2 "`ls-remote` 줄 수 = 행 수 + 1"은 열린 PR 브랜치·자동 삭제로 어긋난다 | 스냅샷 기준, 열린 PR 브랜치 행 규칙 |
| 6 | 기계적 | K5 | 얕은 클론에서 실패하는 `tests/test_period_particle_review.py`가 U3 파일 목록에 없다 | 추가 |
| 7 | 취향 | E5·E3 | 얕은 클론 skip이 replay 검증 없는 로컬 통과를 만든다 | skip 사유에 `git fetch --unshallow`, `-rs` 확인 |
| 8 | 취향 | P1·P2 | U1 문제의 지표 영향이 적혀 있지 않고, 저장 위치 이동은 당일 발송 성공률을 해칠 수 있다 | U1 표에 지표 영향 열, 기본 추천 "현행 유지(정리만)" |
| 9 | 취향 | P2 | U2가 어떤 지표도 움직이지 않는 이유가 없다 | 방향 메모에 기록 |

- 헌장 신호: C2 후보(관련성 품질은 측정 표본·라벨 방식이 `[소유자 확인]`이고 데이터 출처 `models/`가 git에 없다. U4가 측정 방법을 정한다). C5 약함(결정 대기 3이 "신규 기능 최소화"를 분류 품질 측정까지 배제하는 뜻으로 읽음, 이번 수정으로 해소). HQ `## 헌장 점검 기록`에 남긴다.

## 결정 대기

1. **보고서 커밋 분리 여부·방식**
   - 결정할 것: `reports/`를 `main`에 매일 커밋하는 현행을 유지할지, 다른 저장 위치로 옮길지
   - 추천: 이번 계획은 U1 조사까지만 하고, 구현은 U1 문서의 추천안을 소유자가 고른 뒤 다음 계획에서 진행한다. 구현은 `daily.yml`(보호 경로)을 건드려 어차피 소유자 병합이다
   - 근거: `_sent`·캐시·후보 CSV를 다음 실행이 다시 읽어 저장 위치를 옮기면 중복 발송 방지와 학습 입력이 함께 바뀐다
   - 되돌리는 법: U1은 문서만 추가하므로 PR 되돌리기
2. **병합 완료 원격 브랜치 삭제**
   - 결정할 것: U2 목록의 "삭제 권고" 브랜치를 지울지
   - 추천: U2 목록 확인 후 소유자가 직접 삭제한다. 에이전트는 삭제하지 않는다(데이터 삭제)
   - 근거: HQ 제품 문서의 "정리는 환경 구축 후", v3 결정의 되돌릴 수 없는 외부 작업 규칙
   - 되돌리는 법: 목록의 SHA로 `git push origin <sha>:refs/heads/<branch>`
3. **기능 단위 없음, 측정 조사 단위만 둔다**
   - 결정할 것: 유지보수 모드에서 기능·분류 품질 개선 단위를 계획에 넣을지
   - 추천: 기능·분류 개선 단위는 넣지 않는다. 헌장 성공 지표를 잴 수 있게 하는 조사 단위(U4·U5)만 둔다. 개선은 측정값이 나온 뒤 다음 계획에서 지표를 근거로 정한다
   - 근거: 헌장 비목표 "기능 추가는 위 지표를 움직이는 경우로 한정", 헌장 지표 "관련성 품질 … 측정 방법은 다음 계획의 조사 단위로"
   - 되돌리는 법: 새 계획 PR로 단위 추가
4. **관련성 품질 라벨 방식 (U4)**
   - 결정할 것: 관련성 품질을 잴 라벨을 누가 어떻게 붙일지 (소유자 직접 라벨 / 규칙 기반 근사 / 둘 병행)
   - 추천: U4 문서의 비교를 보고 정한다. 답이 오기 전에는 U4가 추천안만 적고 측정은 시작하지 않는다
   - 근거: 헌장 지표 표 `[소유자 확인] 측정 표본·라벨 방식 미정`
   - 되돌리는 법: U4 문서 수정 PR

## 다음 계획 후보

- 보고서 저장 위치 분리 구현: U1 추천안과 소유자 결정 뒤. `daily.yml`·`train_model.yml` 등 `.github/**`를 건드리면 보호 경로(소유자 병합). `_sent` 중복 방지·캐시·후보 학습 입력의 연속성 테스트 포함
- 기존 보고서 이력 정리(이력 재작성·대용량 정리)는 force-push가 필요할 수 있어 에이전트 실행 대상이 아니다. 필요하면 소유자 작업으로 결정 대기에 올린다
- 병합 완료 브랜치 삭제 후 HQ `products/finance-news-monitor.md` "현재 상태" 수치 갱신(HQ 저장소 작업)
- HQ 방침의 LAW RADER 묶음 상품 후보(규제 + 업권 뉴스)는 방향이 정해지지 않아 계획에 넣지 않는다. HQ 제품 문서가 구체화되면 후보로 검토

<!--
작성 규칙
- 단위 제목은 "## U<번호>. 제목" 형식. 번호는 계획 안에서 유일 (대기열이 표지로 진척을 센다)
- 1단위 = 1PR ≈ 대기열 1회 분량. 하루에 못 끝낼 크기면 쪼갠다
- 조사로 풀 수 있는 [미확인] 항목은 조사 단위(결과를 docs/에 기록)로 먼저 둔다
-->

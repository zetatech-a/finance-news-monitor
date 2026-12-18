# 원격 브랜치 정리 목록

- 계획: `docs/plans/maintenance-baseline.md` U2 (조사 단위). **이 문서는 목록만 만든다. 브랜치는 하나도 삭제하지 않았다.**
- 측정 시각: 2026-12-17 08:21 UTC (`git ls-remote --heads origin`, 아래 스냅샷)
- 기준 `main`: `77726f68fde21f1dc5ecd1b7a8ee74660ab6eefa`
- 결과: `main` 제외 79개 중 삭제 권고 77개, 보존 2개. 스냅샷 80줄 = 행 79 + `main` 1
- 이 PR의 head 브랜치(`claude/funny-hawking-csdq54`)는 스냅샷 뒤에 만들어져 표에 없다. 열린 PR 브랜치이므로 보존 대상이다.

## 판정 방법

1. 전체 이력 클론(`git fetch --unshallow`)에서 `git merge-base --is-ancestor <head> origin/main`.
2. PR API(`gh api "repos/zetatech-a/finance-news-monitor/pulls?state=all&per_page=100&page=N"`)에서 `head.ref`가 같은 PR을 찾는다. 스쿼시 병합 브랜치는 `main`의 조상이 아니므로 이 근거를 쓴다.
3. 판정
   - 열린 PR이 있으면 **보존(열린 PR)**.
   - 병합된 PR의 head SHA가 브랜치 head와 같으면 **삭제 권고** (병합 뒤 추가 커밋이 있으면 보존).
   - PR은 없지만 head가 `origin/main` 조상이면 **삭제 권고** (내용이 모두 `main`에 있음).
   - 나머지는 **보존(미병합)**: `main`에 없는 커밋이 있을 수 있다.

## 보존

| 브랜치 | head SHA | 마지막 커밋 | 근거 | 판정 |
|---|---|---|---|---|
| `claude/smoke-gemini-3.5-flash-lite` | `e54f7c5597e1` | 2026-10-14 | PR 없음, `origin/main` 조상 아님 | 보존(미병합) |
| `zetatech-a-patch-1` | `911e3047ff5d` | 2026-02-19 | PR 없음, `origin/main` 조상 아님 | 보존(미병합) |

보존 브랜치를 지울지는 소유자가 내용을 보고 정한다 (PR `## 결정 대기`).

## 삭제 권고

| 브랜치 | head SHA | 마지막 커밋 | 근거 |
|---|---|---|---|
| `agent/automation-v1` | `58112bf73e7a` | 2026-10-28 | #87 병합 (head 일치) |
| `agent/standards-v1` | `0cf686bc4bb5` | 2026-10-28 | #86 병합 (head 일치) |
| `claude/article-card-summary-display-h0n3p3` | `cffe0223c685` | 2026-08-05 | #82 병합 (head 일치) |
| `claude/claude-md-mm4na1y0odl7zgjz-Y6qzW` | `a7566b00e1b0` | 2026-02-27 | #10 병합 (head 일치) |
| `claude/cloudflare-workers-scheduler-sfatl1` | `1229182a34ef` | 2026-08-03 | #80 병합 (head 일치) |
| `claude/code-structure-review-kgq3bn` | `c5dde63a4b9b` | 2026-07-23 | #79 병합 (head 일치) |
| `claude/email-recipient-visibility-qfh9f8` | `6fe38aa49bc9` | 2026-07-14 | #68 병합 (head 일치) |
| `claude/fix-email-schedule-time-YcBFH` | `61e35d1a978f` | 2026-03-04 | #11 병합 (head 일치) |
| `claude/gemini-article-summary-plan-zn7f8a` | `062352cf927a` | 2026-08-05 | #81 병합 (head 일치) |
| `claude/install-gstack-setup-pA6KZ` | `80187866548c` | 2026-03-22 | #29 병합 (head 일치) |
| `claude/intelligent-franklin-xlh8vx` | `2973be55ee96` | 2026-10-28 | #89 병합 (head 일치) |
| `claude/toolbar-width-grid-color-improvements-ot9xh4` | `91ef8263c02d` | 2026-08-05 | #83 병합 (head 일치) |
| `codex/conduct-regression-validation-for-improvements-2-6` | `e04959a91cf2` | 2026-03-13 | #22 병합 (head 일치) |
| `codex/create-python-files-and-submit-pr` | `2b8e0870f2e1` | 2026-02-06 | #2 병합 (head 일치) |
| `codex/enhance-sector-classification-quality` | `046c36c03a96` | 2026-04-06 | #31 병합 (head 일치) |
| `codex/enhance-summary-quality-by-reducing-noise` | `36c6f0971790` | 2026-04-09 | #35 병합 (head 일치) |
| `codex/fix-email-sending-logic-in-workflow` | `7327262ed402` | 2026-03-04 | #13 병합 (head 일치) |
| `codex/fix-macro-penalty-bug-in-ranking-logic` | `1b5463e5c107` | 2026-03-13 | #23 병합 (head 일치) |
| `codex/fix-misclassification-in-article-tagging` | `a9eed23b86f3` | 2026-02-19 | #7 병합 (head 일치) |
| `codex/fix-mobile-sheet-backdrop-display` | `7559e081d586` | 2026-03-11 | #17 병합 (head 일치) |
| `codex/fix-report-count-accuracy-in-phase-9b` | `a8c0e1ac2a6a` | 2026-05-27 | #52 병합 (head 일치) |
| `codex/fix-sector/topic-fallback-logic-in-ui` | `4ec342ad2224` | 2026-03-13 | #26 병합 (head 일치) |
| `codex/fix-ui/ux-inconsistencies-in-report` | `3f8cd909e1f8` | 2026-03-13 | #24 병합 (head 일치) |
| `codex/hotfix-bank-sector-classification-bug` | `9acfa59559bc` | 2026-03-13 | #28 병합 (head 일치) |
| `codex/implement-automatic-candidate-model-refresh` | `0fe5ecb4be5f` | 2026-05-14 | #44 병합 (head 일치) |
| `codex/implement-email-delivery-time-stabilization` | `c2d03e98fb2e` | 2026-05-14 | #43 병합 (head 일치) |
| `codex/implement-feature-updates-for-finance-news-monitor` | `73443805c820` | 2026-02-19 | #8 병합 (head 일치) |
| `codex/implement-filter_articles-in-filtering.py` | `85e3fbacc776` | 2026-02-09 | #5 병합 (head 일치) |
| `codex/implement-operational-retry-and-timeout-hardening` | `9e94bd30ca6c` | 2026-05-14 | #45 병합 (head 일치) |
| `codex/implement-phase-0.1-hotfix-for-metrics-accuracy` | `fa7626db1762` | 2026-06-22 | #58 병합 (head 일치) |
| `codex/implement-phase-1-changes` | `1a37cd45c354` | 2026-05-11 | #37 병합 (head 일치) |
| `codex/implement-phase-1.1-hotfix-for-fallback-guardrails` | `d7757171e046` | 2026-06-22 | #59 병합 (head 일치) |
| `codex/implement-phase-2-classification-improvements` | `9f449d9be06c` | 2026-05-12 | #38 병합 (head 일치) |
| `codex/implement-phase-2-for-relevance-filter` | `7eadd235d891` | 2026-06-22 | #60 병합 (head 일치) |
| `codex/implement-phase-3-content-type-classification` | `a88237a2f6e8` | 2026-06-23 | #61 병합 (head 일치) |
| `codex/implement-phase-3-issue-clustering` | `657a6f0734a3` | 2026-05-13 | #39 병합 (head 일치) |
| `codex/implement-phase-3.1-hotfix-for-guardrails` | `91d66d7db051` | 2026-06-23 | #63 병합 (head 일치) |
| `codex/implement-phase-3.1.1-hotfix-for-content-type` | `9ae97238b8dc` | 2026-06-24 | #64 병합 (head 일치) |
| `codex/implement-phase-3.1.2-hotfix-for-content-type` | `9240ccaab30f` | 2026-06-24 | #65 병합 (head 일치) |
| `codex/implement-phase-3.1.3-hotfix-for-content-type-guardrails` | `68a6ea4093ed` | 2026-06-24 | #66 병합 (head 일치) |
| `codex/implement-phase-4a-for-relevance-labeling` | `74f283c6bb69` | 2026-05-13 | #40 병합 (head 일치) |
| `codex/implement-phase-4b-automatic-pseudo-label-generation` | `6507c1909bb9` | 2026-05-13 | #41 병합 (head 일치) |
| `codex/implement-phase-4c-auto-for-relevance-filtering` | `fa72728a5aa5` | 2026-05-13 | #42 병합 (head 일치) |
| `codex/implement-phase-5-source-quality-handling` | `4d6cdc2650d9` | 2026-06-24 | #67 병합 (head 일치) |
| `codex/implement-phase-8b-sector-taxonomy-refinement` | `78066277a364` | 2026-05-18 | #47 병합 (head 일치) |
| `codex/implement-phase-8c-2-recall-guard-expansion` | `345d9225007d` | 2026-05-19 | #50 병합 (head 일치) |
| `codex/implement-phase-8c-relevance-filtering-improvements` | `cdfbd8878c9b` | 2026-05-18 | #48 병합 (head 일치) |
| `codex/implement-phase-8d-for-candidate-model-data` | `a3d1cc7464a0` | 2026-05-18 | #49 병합 (head 일치) |
| `codex/implement-phase-9a-for-loan-business-classification` | `83681db2e763` | 2026-05-27 | #51 병합 (head 일치) |
| `codex/implement-phase-9c-topic-taxonomy-improvements` | `50fb30d0f681` | 2026-05-27 | #53 병합 (head 일치) |
| `codex/implement-phase-9d-issue-clustering-enhancements` | `ff5355220359` | 2026-05-28 | #54 병합 (head 일치) |
| `codex/implement-phase-9e-top-10-selection-improvements` | `c4d849fcd674` | 2026-05-28 | #55 병합 (head 일치) |
| `codex/implement-shared-safe-text-matcher` | `a72149f673c8` | 2026-05-15 | #46 병합 (head 일치) |
| `codex/improve-daily-report-classification-pipeline` | `377cb89b84d3` | 2026-03-13 | #19 병합 (head 일치) |
| `codex/improve-financial-article-summary-quality` | `b3e2f12e0873` | 2026-04-06 | #32 병합 (head 일치) |
| `codex/improve-issue-clustering-precision-and-recall` | `32aae9f7b217` | 2026-06-23 | #62 병합 (head 일치) |
| `codex/improve-mobile-filter-ux-and-remove-quick-view` | `5346508e17b0` | 2026-04-06 | #30 병합 (head 일치) |
| `codex/improve-report-timing-and-freshness` | `e46c7a4f45b8` | 2026-03-13 | #27 병합 (head 일치) |
| `codex/improve-responsive-layout-for-reports` | `3171af86f243` | 2026-03-11 | #16 병합 (head 일치) |
| `codex/improve-sector-classification-quality` | `b37e889a5c63` | 2026-04-07 | #34 병합 (head 일치) |
| `codex/improve-topic-classification-quality` | `19ce41cebc7a` | 2026-04-09 | #36 병합 (head 일치) |
| `codex/improve-topic-tagging-and-top-issues-logic` | `20d824c5ec17` | 2026-03-13 | #21 병합 (head 일치) |
| `codex/modify-top-issues-output-format` | `9516dca84861` | 2026-02-09 | #4 병합 (head 일치) |
| `codex/optimize-client-performance-of-report` | `53b0f321fa29` | 2026-03-13 | #25 병합 (head 일치) |
| `codex/redesign-sector-tagging-logic-minimally` | `bf2c392b6c2d` | 2026-03-13 | #20 병합 (head 일치) |
| `codex/refactor-mobile-filter-sheet-ux` | `48695d732420` | 2026-04-07 | #33 병합 (head 일치) |
| `codex/update-daily-news-collection-parameters` | `264c5d44e2b2` | 2026-02-27 | #9 병합 (head 일치) |
| `codex/update-daily-workflow-for-new-schedule` | `a33cee4d8b8c` | 2026-03-10 | #15 병합 (head 일치) |
| `codex/update-daily-workflow-for-scheduling` | `c7a819a32732` | 2026-03-04 | #12 병합 (head 일치) |
| `codex/update-financial-report-ui/ux-positioning` | `c8549b698bff` | 2026-03-12 | #18 병합 (head 일치) |
| `codex/update-github-actions-workflow-schedule` | `c2c640ff2e20` | 2026-03-05 | #14 병합 (head 일치) |
| `codex/update-top_items-calculation-in-render_markdown` | `e0457c4b140e` | 2026-02-09 | #3 병합 (head 일치) |
| `codex/upgrade-report-with-new-taxonomy` | `802a6e72d6f3` | 2026-02-13 | #6 병합 (head 일치) |
| `fix/cloudflare-cron-guarded-retries` | `72f0cab96d92` | 2026-08-11 | #84 병합 (head 일치) |
| `fix/loan-news-clustering-recall` | `e8843df00387` | 2026-09-30 | #85 병합 (head 일치) |
| `phase0-quality-metrics` | `d24693824ea9` | 2026-06-22 | #56 병합 (head 일치) |
| `phase1-topic-fallbacks` | `0b07d1703b4e` | 2026-06-22 | #57 병합 (head 일치) |

## 소유자용 명령

삭제는 되돌리기 어려운 작업이라 에이전트 실행에서는 하지 않는다. 소유자가 실행하기 전에 스냅샷 뒤 head가 바뀌지 않았는지 확인한다.

```bash
# 1) 스냅샷 브랜치의 head가 그대로인지 확인 ('>' 줄이 없으면 일치. '<' 줄은 스냅샷 뒤 새 브랜치)
diff <(git ls-remote --heads origin | grep -v 'refs/heads/main$' | sort) \
     <(grep -v 'refs/heads/main$' docs/maintenance/remote-branches.snapshot | sort) | grep '^>'
# 2) 삭제 권고 브랜치 삭제
git push origin --delete \
  agent/automation-v1 \
  agent/standards-v1 \
  claude/article-card-summary-display-h0n3p3 \
  claude/claude-md-mm4na1y0odl7zgjz-Y6qzW \
  claude/cloudflare-workers-scheduler-sfatl1 \
  claude/code-structure-review-kgq3bn \
  claude/email-recipient-visibility-qfh9f8 \
  claude/fix-email-schedule-time-YcBFH \
  claude/gemini-article-summary-plan-zn7f8a \
  claude/install-gstack-setup-pA6KZ \
  claude/intelligent-franklin-xlh8vx \
  claude/toolbar-width-grid-color-improvements-ot9xh4 \
  codex/conduct-regression-validation-for-improvements-2-6 \
  codex/create-python-files-and-submit-pr \
  codex/enhance-sector-classification-quality \
  codex/enhance-summary-quality-by-reducing-noise \
  codex/fix-email-sending-logic-in-workflow \
  codex/fix-macro-penalty-bug-in-ranking-logic \
  codex/fix-misclassification-in-article-tagging \
  codex/fix-mobile-sheet-backdrop-display \
  codex/fix-report-count-accuracy-in-phase-9b \
  codex/fix-sector/topic-fallback-logic-in-ui \
  codex/fix-ui/ux-inconsistencies-in-report \
  codex/hotfix-bank-sector-classification-bug \
  codex/implement-automatic-candidate-model-refresh \
  codex/implement-email-delivery-time-stabilization \
  codex/implement-feature-updates-for-finance-news-monitor \
  codex/implement-filter_articles-in-filtering.py \
  codex/implement-operational-retry-and-timeout-hardening \
  codex/implement-phase-0.1-hotfix-for-metrics-accuracy \
  codex/implement-phase-1-changes \
  codex/implement-phase-1.1-hotfix-for-fallback-guardrails \
  codex/implement-phase-2-classification-improvements \
  codex/implement-phase-2-for-relevance-filter \
  codex/implement-phase-3-content-type-classification \
  codex/implement-phase-3-issue-clustering \
  codex/implement-phase-3.1-hotfix-for-guardrails \
  codex/implement-phase-3.1.1-hotfix-for-content-type \
  codex/implement-phase-3.1.2-hotfix-for-content-type \
  codex/implement-phase-3.1.3-hotfix-for-content-type-guardrails \
  codex/implement-phase-4a-for-relevance-labeling \
  codex/implement-phase-4b-automatic-pseudo-label-generation \
  codex/implement-phase-4c-auto-for-relevance-filtering \
  codex/implement-phase-5-source-quality-handling \
  codex/implement-phase-8b-sector-taxonomy-refinement \
  codex/implement-phase-8c-2-recall-guard-expansion \
  codex/implement-phase-8c-relevance-filtering-improvements \
  codex/implement-phase-8d-for-candidate-model-data \
  codex/implement-phase-9a-for-loan-business-classification \
  codex/implement-phase-9c-topic-taxonomy-improvements \
  codex/implement-phase-9d-issue-clustering-enhancements \
  codex/implement-phase-9e-top-10-selection-improvements \
  codex/implement-shared-safe-text-matcher \
  codex/improve-daily-report-classification-pipeline \
  codex/improve-financial-article-summary-quality \
  codex/improve-issue-clustering-precision-and-recall \
  codex/improve-mobile-filter-ux-and-remove-quick-view \
  codex/improve-report-timing-and-freshness \
  codex/improve-responsive-layout-for-reports \
  codex/improve-sector-classification-quality \
  codex/improve-topic-classification-quality \
  codex/improve-topic-tagging-and-top-issues-logic \
  codex/modify-top-issues-output-format \
  codex/optimize-client-performance-of-report \
  codex/redesign-sector-tagging-logic-minimally \
  codex/refactor-mobile-filter-sheet-ux \
  codex/update-daily-news-collection-parameters \
  codex/update-daily-workflow-for-new-schedule \
  codex/update-daily-workflow-for-scheduling \
  codex/update-financial-report-ui/ux-positioning \
  codex/update-github-actions-workflow-schedule \
  codex/update-top_items-calculation-in-render_markdown \
  codex/upgrade-report-with-new-taxonomy \
  fix/cloudflare-cron-guarded-retries \
  fix/loan-news-clustering-recall \
  phase0-quality-metrics \
  phase1-topic-fallbacks
```

복구 (브랜치별, 전체 SHA는 아래 스냅샷과 `docs/maintenance/remote-branches.snapshot`):

```bash
git push origin <sha>:refs/heads/<branch>
```

SHA가 GitHub에 남아 있는 동안(병합 PR이 참조하는 커밋은 남는다) 이 명령으로 같은 이름의 브랜치를 되살릴 수 있다.

## 스냅샷 (`git ls-remote --heads origin`, 2026-12-17 08:21 UTC)

```
58112bf73e7a04445358a01d4f47cea4b0c33875	refs/heads/agent/automation-v1
0cf686bc4bb5286f275c4f450bde1735f1732cca	refs/heads/agent/standards-v1
cffe0223c6859bca983b284118fa9a8755a221a8	refs/heads/claude/article-card-summary-display-h0n3p3
a7566b00e1b0d09a411671e8976e24d64e81d124	refs/heads/claude/claude-md-mm4na1y0odl7zgjz-Y6qzW
1229182a34ef185526f4b4727a01c86f00dc2f3d	refs/heads/claude/cloudflare-workers-scheduler-sfatl1
c5dde63a4b9bb07d1974c93106a6e874ab7ccd02	refs/heads/claude/code-structure-review-kgq3bn
6fe38aa49bc9fcddae8b952b7cee46ce9b50947b	refs/heads/claude/email-recipient-visibility-qfh9f8
61e35d1a978f0e19b7802c9ed380e27bbf5d75a3	refs/heads/claude/fix-email-schedule-time-YcBFH
062352cf927ad4a530f20b3e67d2d7bd16331df1	refs/heads/claude/gemini-article-summary-plan-zn7f8a
80187866548ce47b10f7b882d8f8895a69e6816d	refs/heads/claude/install-gstack-setup-pA6KZ
2973be55ee96685f0c0fd1fbde677c99352d740c	refs/heads/claude/intelligent-franklin-xlh8vx
e54f7c5597e1b54468ad15ba649aff064c3d300d	refs/heads/claude/smoke-gemini-3.5-flash-lite
91ef8263c02d0895d1a492ab5385aa9aded6b73f	refs/heads/claude/toolbar-width-grid-color-improvements-ot9xh4
e04959a91cf27498c2129488f32afff5dae31743	refs/heads/codex/conduct-regression-validation-for-improvements-2-6
2b8e0870f2e12bc2c8ac40a5616084415b7476d1	refs/heads/codex/create-python-files-and-submit-pr
046c36c03a9644c14f8f54086961012ebf6ddd3a	refs/heads/codex/enhance-sector-classification-quality
36c6f0971790b2351e434fc5703872e4502fddc6	refs/heads/codex/enhance-summary-quality-by-reducing-noise
7327262ed4021f9cf26572be963c34b6e29fe103	refs/heads/codex/fix-email-sending-logic-in-workflow
1b5463e5c1071117d0d9949001f4317c65e79d96	refs/heads/codex/fix-macro-penalty-bug-in-ranking-logic
a9eed23b86f39b9546513c39de15aba079497c50	refs/heads/codex/fix-misclassification-in-article-tagging
7559e081d5866a51df7e840d8c352fb2c0a96560	refs/heads/codex/fix-mobile-sheet-backdrop-display
a8c0e1ac2a6ad5a99e8c291b511fa8ebb5b96df1	refs/heads/codex/fix-report-count-accuracy-in-phase-9b
4ec342ad22243a088c5d01cad7382ad9900616ad	refs/heads/codex/fix-sector/topic-fallback-logic-in-ui
3f8cd909e1f8fbf19f5943d0f0fbc0d7caabf092	refs/heads/codex/fix-ui/ux-inconsistencies-in-report
9acfa59559bcb126b4b86a0672b833328df255d5	refs/heads/codex/hotfix-bank-sector-classification-bug
0fe5ecb4be5f34564592a89e0d069659d08d3bc6	refs/heads/codex/implement-automatic-candidate-model-refresh
c2d03e98fb2e35d263fd5bfe8eb7f9baa598f1a8	refs/heads/codex/implement-email-delivery-time-stabilization
73443805c820465335920ffe65d8dc07daa8d991	refs/heads/codex/implement-feature-updates-for-finance-news-monitor
85e3fbacc776354c731d19772e0f5ff64bbe600a	refs/heads/codex/implement-filter_articles-in-filtering.py
9e94bd30ca6c8e2533895d377231534838ec96c6	refs/heads/codex/implement-operational-retry-and-timeout-hardening
fa7626db1762a58249d97f2da9b02fb575b8b542	refs/heads/codex/implement-phase-0.1-hotfix-for-metrics-accuracy
1a37cd45c35496dd33364b20db2d45e5b748d69d	refs/heads/codex/implement-phase-1-changes
d7757171e04630a0f77a209dd2f98e460ef0ec6f	refs/heads/codex/implement-phase-1.1-hotfix-for-fallback-guardrails
9f449d9be06cbd8f000f5bd3cd4d538ef7ff5971	refs/heads/codex/implement-phase-2-classification-improvements
7eadd235d891debbb80484e827fbf8065db6b534	refs/heads/codex/implement-phase-2-for-relevance-filter
a88237a2f6e8a85b00836e75e92352924769e7f5	refs/heads/codex/implement-phase-3-content-type-classification
657a6f0734a3a1d9956d2e3eb9f4c794776d8099	refs/heads/codex/implement-phase-3-issue-clustering
91d66d7db0515c5f69ef7cc5ab1ac385183e2bcc	refs/heads/codex/implement-phase-3.1-hotfix-for-guardrails
9ae97238b8dc347bbfe3226cdffbb0de89a091f1	refs/heads/codex/implement-phase-3.1.1-hotfix-for-content-type
9240ccaab30f7720aa3479c31d4a7ad5bb90ca9e	refs/heads/codex/implement-phase-3.1.2-hotfix-for-content-type
68a6ea4093edccb3fcb4d8872716e8169c21ffe0	refs/heads/codex/implement-phase-3.1.3-hotfix-for-content-type-guardrails
74f283c6bb69fb1ce445ac658f36ae94ca576ed8	refs/heads/codex/implement-phase-4a-for-relevance-labeling
6507c1909bb9985758f6b0493e47fe7812a64c4a	refs/heads/codex/implement-phase-4b-automatic-pseudo-label-generation
fa72728a5aa5032ece3d8fd76223ce3147877e2e	refs/heads/codex/implement-phase-4c-auto-for-relevance-filtering
4d6cdc2650d900cd8c7a349a3f5bfab396abe38e	refs/heads/codex/implement-phase-5-source-quality-handling
78066277a36405201ca7e175a93837c8ece9f070	refs/heads/codex/implement-phase-8b-sector-taxonomy-refinement
345d9225007de101013fc61f62f72cd6534012a0	refs/heads/codex/implement-phase-8c-2-recall-guard-expansion
cdfbd8878c9b770d117b1b9b7fc3ee1f082e3762	refs/heads/codex/implement-phase-8c-relevance-filtering-improvements
a3d1cc7464a060377c3df24115a91db95d780924	refs/heads/codex/implement-phase-8d-for-candidate-model-data
83681db2e76312cb7092b48188c5c31777776348	refs/heads/codex/implement-phase-9a-for-loan-business-classification
50fb30d0f681d7df315bcf530246ad5049c7a1c5	refs/heads/codex/implement-phase-9c-topic-taxonomy-improvements
ff53552203596ab6209e5abd3b91b6804a32764f	refs/heads/codex/implement-phase-9d-issue-clustering-enhancements
c4d849fcd674d553af14bea7293ad33e32158f7a	refs/heads/codex/implement-phase-9e-top-10-selection-improvements
a72149f673c88938812ac74b4827c2205a2c691c	refs/heads/codex/implement-shared-safe-text-matcher
377cb89b84d3bca581c5b39f06eda0d7a72bfc2f	refs/heads/codex/improve-daily-report-classification-pipeline
b3e2f12e0873c8bf7dc42a39429682b1e2e21b72	refs/heads/codex/improve-financial-article-summary-quality
32aae9f7b217d674bac0de1c2d7d5885b87c12ec	refs/heads/codex/improve-issue-clustering-precision-and-recall
5346508e17b019611248af69b8e4bc471f6269d2	refs/heads/codex/improve-mobile-filter-ux-and-remove-quick-view
e46c7a4f45b86cf198190c1fb3333ba47b95e243	refs/heads/codex/improve-report-timing-and-freshness
3171af86f243abb6c4fcb41fb19c2a79bcf0e9d9	refs/heads/codex/improve-responsive-layout-for-reports
b37e889a5c63d8ec1bb304e1ec159626cf76571a	refs/heads/codex/improve-sector-classification-quality
19ce41cebc7a351b043b78b68fad30cfeaca20b2	refs/heads/codex/improve-topic-classification-quality
20d824c5ec177d8f2d6a6ac8640f349ccc1bc570	refs/heads/codex/improve-topic-tagging-and-top-issues-logic
9516dca8486138cec507433846dbf816c00d5780	refs/heads/codex/modify-top-issues-output-format
53b0f321fa299c6dd4175d36f5f617f5fa8a9bf8	refs/heads/codex/optimize-client-performance-of-report
bf2c392b6c2dd307a0daf43dfe602b02735853c1	refs/heads/codex/redesign-sector-tagging-logic-minimally
48695d7324207daf64a4e703dc5660c47451facd	refs/heads/codex/refactor-mobile-filter-sheet-ux
264c5d44e2b2fae0fca459697fea698a421fffd7	refs/heads/codex/update-daily-news-collection-parameters
a33cee4d8b8c5c4d3de6da5b229b46f8adf55e2b	refs/heads/codex/update-daily-workflow-for-new-schedule
c7a819a32732f2c1c0b7ef1f188f81a950981468	refs/heads/codex/update-daily-workflow-for-scheduling
c8549b698bff24ab23adb26f4b980270ab8b2ba6	refs/heads/codex/update-financial-report-ui/ux-positioning
c2c640ff2e208271126023f39e3631fb24b754cc	refs/heads/codex/update-github-actions-workflow-schedule
e0457c4b140e2776f6aaa9d3d7169b350f238f09	refs/heads/codex/update-top_items-calculation-in-render_markdown
802a6e72d6f333a7c50138fdf3d7eec1ae63e935	refs/heads/codex/upgrade-report-with-new-taxonomy
72f0cab96d92c86fe2728ffe235c5413aeb15879	refs/heads/fix/cloudflare-cron-guarded-retries
e8843df00387cee11709b3f9ff5ce8a34c161605	refs/heads/fix/loan-news-clustering-recall
77726f68fde21f1dc5ecd1b7a8ee74660ab6eefa	refs/heads/main
d24693824ea9952174f84e0f8237cf707b1f1c79	refs/heads/phase0-quality-metrics
0b07d1703b4e765de507fca4f956a54fe4d13225	refs/heads/phase1-topic-fallbacks
911e3047ff5d17ed45cd02c517accc02fd3b07ce	refs/heads/zetatech-a-patch-1
```

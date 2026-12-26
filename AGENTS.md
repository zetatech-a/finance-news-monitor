# AGENTS.md — Finance News Monitor

## Mission

Daily Korean financial news (loan-business/대부업권 focus) monitor: Naver News API → rule + ML relevance filter → sector/topic tagging → same-issue clustering → extractive summaries (+ optional display-only Gemini 3-line summaries) → Markdown/HTML reports, metrics JSON, and email. Runs every day on GitHub Actions (`daily.yml`).

Full pipeline, data structures, env vars, and API details: **`docs/ARCHITECTURE.md`**. Read the relevant section before changing a module.

## Working principle

Owner instruction, 2026-12-22. It comes right after the safety and legal boundaries in this file and before every other process rule.

- **Build the core first and show it running.** Add detailed rules, exceptions, documents, and evaluation tooling only after the core works, and only as much as it needs.
- **Never stall or spend time on micro issues.** For anything reversible, take a sensible default, record it in one line, and go on. When one source or feature is blocked, continue the core another way.
- **Count progress in working results.** Every plan unit ships code, data, or a screen. Do not write plans that chain research or preparation units.

## Commands (run before every PR)

```bash
pip install -r requirements.txt pytest
python -m pytest tests/ -q
python -m src.run_daily --dry_run          # verify window calculation only
```

- Some replay tests read historical commits (`@pytest.mark.git_history`, `tests/conftest.py`). In a shallow clone that lacks the commit they are skipped with a `git fetch --unshallow` hint; a full-history clone without the commit still fails. A PR that changes `src/pipeline/issue_cluster.py` or `text_matcher.py` must run `git fetch --unshallow` and the suite locally so the replay checks run (CI uses `fetch-depth: 0`).
- A guard test fails while `.github/workflows/daily.yml` or `src/ml/` have uncommitted edits. When editing them intentionally, run with `ALLOW_DELIVERY_SCHEDULE_CHANGES=1`.
- Tests must not touch the network (SMTP/HTTP are faked via monkeypatch).

## Non-negotiable invariants

### Pipeline order and classification
- Gemini 3-line summaries are **display-only**: they fill `Article.summary_lines` after visible items and Top 10 are fixed. Never write Gemini output into `Article.description` or move that step earlier.
- The extractive summary *does* overwrite `description` and feeds re-tagging and Top-10 ranking. Keep that order.
- `queries.yml` holds only base keyword lists; tagging is shaped by overrides in `src/pipeline/tagger.py`. When adding sectors/topics/keywords, check whether an override entry is also needed.
- Do not simplify Korean term guards in `text_matcher.py` / `tagger.py` (`은행`, `신협`, `금융위`, `보험`, `대부`, `여전`, `리스` …).
- The negative-score carve-out lives only in `relevance_score.py`; do not add it to `_rule_decide_relevance`.

### Data model
- Declare every pipeline-populated attribute on the `Article` dataclass; never attach fields with `setattr`.
- Read dict-or-Article fields with `field_value()` / `unwrap_article()` from `src/pipeline/fields.py`.

### ML models
- Train and serve with `model_input_text(title, summary)` from `src/ml/relevance_model.py`. Never build model input inline.
- Never copy the candidate model over `models/relevance.joblib`.
- Missing or broken models fall back (`candidate_hybrid` → rules, or `rule_only`); never raise.

### Gemini
- Never call one article per request on the normal path; use micro-batches (default 25). Do not make "send 50, then split on 400" the default.
- Never re-send articles that already succeeded.
- `usable=false` with a valid reason and empty lines is a normal response: do not cache it, retry it, or count it as an error. `usable=true` with `reason != "ok"` or a broken 3-line contract is a structural violation (retry).
- 429/5xx/timeout: retry the same batch; 400: split without retry.
- No `except Exception: pass` around Gemini. Programming errors raise `GeminiProgrammingError`; only `run_daily.apply_gemini_summaries` absorbs them, logging `exc_info=True`.
- `DEFAULT_MODEL` is the single model definition. No automatic model fallback. Use only the `google-genai` SDK.
- Bump `PROMPT_VERSION` / `SCHEMA_VERSION` when the prompt or schema changes — not for a model change alone.
- Gemini cache is its own file (`gemini_summary_cache.json`); never touch `summary_cache.json` for it. Do not cache summaries built from snippets after a failed body fetch.
- Never put URLs in prompts; sanitize angle brackets with `sanitize_article_text()`.
- Do not hardcode free-tier RPM/TPM/RPD numbers.
- Strict Gemini smoke checks belong only in `smoke.yml`. Never add them to `daily.yml`.

### Logging and secrets
- Never log API keys, full article bodies, prompts, full responses, or full URLs (host only via `safe_host()`).
- Never commit secrets. `.env.example` only; real values in GitHub Secrets.

### Delivery
- Email is one atomic SMTP send (envelope BCC). No per-recipient loops.
- Email requires today's report; never fall back to an older report.
- SMTP STARTTLS must pass a verifying context (`starttls(context=ssl.create_default_context())`). A bare `starttls()` skips certificate and hostname checks and exposes `SMTP_PASS`.
- `daily.yml` concurrency stays `cancel-in-progress: false`.
- Never hand-edit files under `reports/`; they are regenerated by CI.

## Autonomy

- Default: proceed and merge. Every agent PR merges without a human when `merge-gate` and CI (`test`) pass on the PR head (HQ `decisions/2026-12-26-automation-v4-unattended-merge.md`).
- This repository has no ruleset because its operating workflows push to `main`, so GitHub auto-merge cannot be enabled (HTTP 422). Leave it off: the `gate-merge` workflow merges a passing PR through the merge API, and never while `daily.yml` or `train_model.yml` is running. It cannot merge a PR that changes workflow files; the HQ plan queue merges those under the same conditions (HQ `playbooks/runbooks/plan-queue.md` section 2).
- The owner steers through product docs, vetoes with the `hold` label or a revert, and approves owner-class PRs with a `/승인` comment. Owner class is only what `merge-gate` reports as `owner`: the gate itself, the protected paths and sections in `.github/merge-gate.json`, weakened safety tests, a guarded file moved or deleted, and workflows that gain a permission, secret, or outside action. The gate asks the owner itself; agents never write `/승인`.
- Never wait for approval and never stop for ambiguity: choose the reversible option, record it under `## 가정`, and put owner questions under `## 결정 대기`.
- Never perform irreversible external actions in a run: real email sends (`resend_test.yml`, a non-dry `run_daily`), manual dispatch of `daily.yml` or `train_model.yml`, data deletion, force-push. Build the code and docs, then list the action under `## 결정 대기`.
- Never narrow automation because older text says so; propose it under the PR's `## 자동화 영향`.

## Hard boundaries

Changes to this section and `models/**` need the owner's `/승인`. Email delivery code and workflows are guarded: a guarded change needs a finished review by Codex or `ai-review` and never passes on a timeout. A workflow that gains a permission, secret, or outside action, and weakening a delivery safety test, are owner changes (`.github/merge-gate.json`).

- Email is one atomic SMTP send with envelope BCC, only with today's report, never an older one.
- Never write the candidate model over `models/relevance.joblib` from code or a PR; the operating model changes only through `train_model.yml` or an owner-approved PR.
- Never log or commit API keys, prompts, full article bodies, full responses, or full URLs.

## Harness upkeep (every agent, every PR)

- Changed commands, invariants, architecture, or configuration keys → update this file and the relevant docs in the same PR.
- A reviewer or the owner corrected a mistake that a one-line rule would have prevented → append it under `## Lessons`.
- A design choice a future reader needs → write it in the PR's `## 결정 사항` section (lifted into HQ weekly).
- Task runbook for issue-driven work: `.claude/skills/issue-to-pr/SKILL.md`. Improve the runbook by PR, like code.

## Code Review Rules

Used by automated pull request reviewers (Codex, Claude). Flag only these; leave style to CI.

### Pipeline integrity
- Flag Gemini output written into `Article.description`, or the Gemini step moved before visible/Top-10 selection.
- Flag model input built anywhere other than `model_input_text()`, or the candidate model written to the operating model path.

### Safety of delivery and logs
- Flag logging of API keys, prompts, full article bodies, full responses, or full URLs.
- Flag per-recipient email loops, older-report fallbacks, or changes to `daily.yml` concurrency.

### Plans (`docs/plans/**`)
- Flag a plan direction or unit that contradicts the charter quoted in its `## 방향 메모` (mission or non-goals), or a unit whose cited source does not exist or does not say what the plan claims.
- Flag exit conditions or success lines that cannot be checked: no number, command, or observable state.
- Flag a plan that lacks `## 방향 메모` or `## 계획 검토` (or `## 이전 계획 회고` when an earlier plan exists), or that drops a 전제 도전 finding without a `## 결정 대기` item (HQ `standards/plans/review-rubric.md`).

## Definition of done

- `python -m pytest tests/ -q` passes (with full history, see above).
- New behavior has a test; test assertions, not phase-named file names, are the spec.
- No unrelated refactors in the same PR. PR description follows `.github/pull_request_template.md`.

## Language

- Code, identifiers, commit messages: English. Comments and docs may be Korean (existing style).

## Lessons (append when an agent repeats a mistake)

<!-- 형식: - YYYY-MM-DD: <하지 말 것 / 대신 할 것> -->

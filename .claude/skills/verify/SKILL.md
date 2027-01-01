---
name: verify
description: Run Finance News Monitor's filter and clustering for real on yesterday's collected articles, offline, and read the result. Use before opening a PR that changes collection, filtering, tagging, clustering, or ranking, and whenever a PR needs its `실행 확인` line.
---

# Run it for real

No email, no Naver or Gemini call, nothing written under `reports/`. If imports fail, run `pip install -r requirements.txt pytest` first.

## Replay a real collection day

Reaches: relevance filter, sector and topic tagging, same-issue clustering, loan-business representatives.

```bash
D=$(mktemp -d); CSV=$(ls reports/_candidates/*_candidates.csv | tail -1); echo "$CSV"
python -m scripts.evaluate_loan_news --candidates "$CSV" --output "$D/after.json" > /dev/null; echo "exit=$?"
python - "$D/after.json" <<'EOF'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
gold = data.pop("golden")
print("golden:", {k: gold[k] for k in ("input_count", "kept_count", "cluster_count", "filter_precision", "candidate_recall")})
data.pop("golden_recorded_keep_clustering")
for name, day in data.items():
    r = day["rescored_replay"]
    print(name, {k: r[k] for k in ("input_count", "kept_count", "cluster_count", "largest_cluster", "loan_representatives")})
    for c in r["largest_cluster_samples"]:
        print("  ", c["size"], c["sector"], c["representative"])
EOF
git status --short reports/   # must print nothing
```

Good: `exit=0`, golden `filter_precision` and `candidate_recall` at 1.0, and cluster titles that make sense when you read them.

- **Compare before and after.** Run it on `main` first, then on your branch, and paste both lines in the PR. A changed number needs a reason.
- Clustering changes: also run `python -m scripts.measure_clusters $(ls reports/_candidates/2026-12-{09,1?,20,21,22}_candidates.csv)` on both. It prints per day the visible issues, the articles in large clusters whose headline does not name the issue (`unsupported`), and the largest cluster. 14 days take about a minute.
- Sector changes: `python -m scripts.replay_sectors --days 14` prints, per stored day, the issues whose first sector changed with the old and new sector, the number of issues, and `사라진 기사` (must be 0). `--end 2026-12-30 --judged` counts the rule against the judged issues in `tests/fixtures/loan_sector_judged.json` (possible until those candidates are pruned after 90 days): `지금 규칙: 대부 148건 가운데 틀림 3 (2%), 진짜 대부 126건 가운데 대부가 아닌 것 1 (1%)`. `--reports --days 5` marks with `-` the 대부 cards of real reports that only mention lending. `--silent --days 15 --end 2026-12-31` prints per sector how many issues never name it in a headline and an estimate of the misplaced share from the judged sample in `tests/fixtures/sector_silent_judged.json` (`은행 581 150 26% 21/6/13 13.6% (17.4%)`). About a minute for `--silent`, nearly two for 14 days, a few seconds for `--reports`; nothing is written.
- Top 10 changes: `python -m scripts.replay_top10 --days 14` prints each stored day's Top 10 without and with the "one place per story" and "no notices" rules (`-` left, `+` came in, `N위와 0.36` is the closest earlier place). Read every `-`: it must be the same announcement, event, or decision as a place above it, or a schedule, award, or contest notice. `--end 2026-12-29 --sweep` counts the rule against the 14 judged days in `tests/fixtures/top10_wasted.json`: `규칙  잡음 20  잘못 뺌 1`. About a minute each; nothing is written.
- Same-story changes (`continuity.py`): `python -m scripts.replay_stories --days 5` prints, per stored day and sector, the cards before and after gathering and the titles folded under each card. The report does not fold cards: the rule was wrong too often on new days. Read the folded lines: each must be the same announcement, event, or survey as its card. `--judged check` counts five judged days the rule was not fitted on: `모은 뒤 은행: … 잘못 모은 것 4/25 (16.0%, 애매 6)`, `모은 뒤 대부: … 잘못 모은 것 0/3 (0.0%, 애매 1)`; `--judged loan` counts sixteen days judged for the loan section only: `모은 뒤 대부: … 잘못 모은 것 5/43 (11.6%, 애매 1)`; `--judged tune` counts the other seven. All sets have been seen now: judge new days before measuring a changed rule. About half a minute each; nothing is written.
- Report page or email layout changes: run `python -m pytest -q tests/test_report_layout.py tests/test_report_templates.py`, then build the page below and look at it.
- `python -m src.run_daily --dry_run` only prints the collection window. It proves nothing about articles. Never run `run_daily` without `--dry_run` here.

## See the report page of a real collection day

Reaches: `render_html`, its CSS and JavaScript. No AI summaries. Press names come from the domain of each article (`press_names.tsv`).

```bash
D=$(mktemp -d); CSV=$(ls reports/_candidates/*_candidates.csv | tail -1)
python - "$CSV" "$D/report.html" <<'EOF'
import sys
from datetime import datetime
from pathlib import Path
from scripts.evaluate_loan_news import load_rows, replay
from src.pipeline.continuity import mark_continued
from src.pipeline.report import folded_report_items, render_html, visible_report_items
path = Path(sys.argv[1])
_, issues = replay(load_rows(path), recorded=True)
day = datetime.fromisoformat(path.name[:10])
print("already in yesterday's report:", mark_continued(issues, day, Path("reports")))
Path(sys.argv[2]).write_text(render_html(day, issues, []), encoding="utf-8")
print(len(issues), "issues =", len(visible_report_items(issues)), "cards +", len(folded_report_items(issues)), "folded")
EOF
echo "$D/report.html"
```

Good: the numbers add up, so no issue is missing from the page. All ten Top 10 lines are on the first screen (1200×900 and 390×844), and each one leads to its card, also after a search hid it. Open the file in a browser, unfold 「업권을 정하지 못한 이슈」, and search for a word that is only in that list: it opens by itself. At the end of the 대부 section, 「본문에서 대부업을 언급한 기사 N건」 lists the issues placed elsewhere: a title with a sector leads to its card, also behind 「더보기」. Each card names its press next to the time (`연합뉴스`), or shows the domain when the table does not have it; both can be searched. Under a card, 「비슷한 소식 N건」 unfolds up to five cards with a similar title, each with its sector; a click leads to that card, also behind a filter or 「더보기」. Cards marked 「어제에 이어」 name yesterday's headline, and 「새 소식만」 hides them.

## Collect from a fake news API

Reaches: `fetch_news` paging, per-query saturation, the `*_collection_metrics.json` writer. The answers are made up, so the counts say nothing about real coverage.

```bash
python - <<'EOF'
import argparse, json, tempfile
from datetime import timedelta
from pathlib import Path
from src import run_daily
from src.config import AppConfig, NaverConfig, now_kst
from src.fetchers import naver

end = now_kst(); start = end - timedelta(hours=24)
class Session:
    def get(self, url, *, headers, params, timeout):
        busy = params["query"] == "대출"   # 1 minute apart: 500 results cover only 8 hours
        first = params["start"] if busy else params["start"] * 60
        self.items = [{"title": f"t{i}", "description": "d", "link": f"https://n.example/{i}",
                       "pubDate": (end - timedelta(minutes=first + i * (1 if busy else 60))).isoformat()}
                      for i in range(params["display"])]
        return self
    status_code = 200
    def raise_for_status(self): pass
    def json(self): return {"items": self.items}
naver.requests.Session = Session
run_daily.REPORT_DIR = Path(tempfile.mkdtemp())
run_daily.load_config = lambda: AppConfig(naver=NaverConfig("id", "secret"))
run_daily.build_fetch_query_list = lambda *_: ["대출", "대부업"]
run_daily.collect_articles(argparse.Namespace(max_pages=5), start, end)
data = json.loads(next(run_daily.REPORT_DIR.rglob("*_collection_metrics.json")).read_text("utf-8"))
print("saturated:", data["saturated_query_count"], "/", data["query_count"])
for row in data["queries"]: print(row)
EOF
```

Good: `saturated: 1 / 2`, `대출` with 5 pages and `saturated: True`, `대부업` with 1 page and `False`. After a daily run, read the real file the same way under `reports/_metrics/`.

Add a command here when a unit adds something a person can run or see.

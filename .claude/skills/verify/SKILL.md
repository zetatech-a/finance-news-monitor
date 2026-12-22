---
name: verify
description: Run Finance News Monitor's filter and clustering for real on yesterday's collected articles, offline, and read the result. Use before opening a PR that changes filtering, tagging, clustering, or ranking, and whenever a PR needs its `실행 확인` line.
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
- Report page or email layout changes: run `python -m pytest -q tests/test_report_layout.py tests/test_report_templates.py`. There is no offline page preview yet; add one here when a unit builds it.
- `python -m src.run_daily --dry_run` only prints the collection window. It proves nothing about articles. Never run `run_daily` without `--dry_run` here.

Add a command here when a unit adds something a person can run or see.

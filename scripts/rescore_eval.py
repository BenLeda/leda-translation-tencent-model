"""词库改了之后重新给已有结果打分，不用把整批重跑一遍。

    python scripts/rescore_eval.py reports/eval_zh_xxx.json eval/eval_zh_200.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.term_forms import is_fixed, term_present  # noqa: E402


def _percent(hit: int, total: int) -> float:
    return round(hit / total * 100, 1) if total else 100.0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("cases", type=Path)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    payload = json.loads(args.report.read_text(encoding="utf-8"))
    cases = {
        case["id"]: case
        for case in json.loads(args.cases.read_text(encoding="utf-8"))["cases"]
    }

    term_total = term_hit = keep_total = keep_hit = passed = human = 0
    latencies: list[int] = []
    for row in payload["rows"]:
        case = cases[row["id"]]
        output = row.get("output") or ""
        terms = case.get("expected_terms") or []
        missing = [
            term["source"]
            for term in terms
            if not term_present(term["translation"], output, is_fixed(term["translation"]))
        ]
        row["missing_terms"] = missing
        term_total += len(terms)
        term_hit += len(terms) - len(missing)

        must_keep = case.get("must_keep") or []
        lost = [token for token in must_keep if token not in output]
        row["missing_must_keep"] = lost
        keep_total += len(must_keep)
        keep_hit += len(must_keep) - len(lost)

        passed += 1 if row.get("review_passed") else 0
        human += 1 if row.get("needs_human") else 0
        latencies.append(int(row.get("latency_ms") or 0))

    latencies.sort()
    count = len(payload["rows"])
    payload["summary"] = {
        "cases": count,
        "term_hit_rate": _percent(term_hit, term_total),
        "terms_total": term_total,
        "entity_keep_rate": _percent(keep_hit, keep_total),
        "entities_total": keep_total,
        "review_pass_rate": _percent(passed, count),
        "needs_human": human,
        "p50_ms": latencies[count // 2] if count else 0,
        "p90_ms": latencies[min(count - 1, int(count * 0.9))] if count else 0,
    }

    out = args.out or args.report
    out.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(payload["summary"], ensure_ascii=False, indent=2))
    print(out)


if __name__ == "__main__":
    main()


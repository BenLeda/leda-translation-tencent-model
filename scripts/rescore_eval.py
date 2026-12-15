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

from app.eval_scoring import score_expected_terms  # noqa: E402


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

    term_total = term_hit = strict_term_hit = terms_covered = 0
    keep_total = keep_hit = passed = runtime_passed = human = 0
    term_failure_cases = entity_failure_cases = runtime_pass_audit_fail = 0
    latencies: list[int] = []
    for row in payload["rows"]:
        case = cases[row["id"]]
        output = row.get("output") or ""
        terms = case.get("expected_terms") or []
        term_score = score_expected_terms(terms, output)
        missing = term_score["missing_terms"]
        row["term_matches"] = term_score["details"]
        row["strict_missing_terms"] = term_score["strict_missing_terms"]
        row["covered_terms"] = term_score["covered_terms"]
        row["missing_terms"] = missing
        term_total += term_score["terms_total"]
        strict_term_hit += term_score["strict_hit_count"]
        terms_covered += term_score["covered_count"]
        term_hit += term_score["hit_count"]

        must_keep = case.get("must_keep") or []
        lost = [token for token in must_keep if token not in output]
        row["missing_must_keep"] = lost
        keep_total += len(must_keep)
        keep_hit += len(must_keep) - len(lost)

        runtime_review_passed = bool(
            row.get("runtime_review_passed", row.get("review_passed"))
        )
        expected_review_passed = (
            runtime_review_passed and not missing and not lost
        )
        term_failure_cases += 1 if missing else 0
        entity_failure_cases += 1 if lost else 0
        runtime_pass_audit_fail += int(
            runtime_review_passed and not expected_review_passed
        )
        row["runtime_review_passed"] = runtime_review_passed
        row["review_passed"] = expected_review_passed
        expected_issues = [
            f"expected_term_missing:{term['source']}" for term in terms
            if term["source"] in missing
        ]
        expected_issues += [
            f"expected_entity_missing:{entity}" for entity in lost
        ]
        runtime_issues = list(row.get("runtime_review_issues") or [])
        if not runtime_issues:
            runtime_issues = [
                item
                for item in (row.get("review_issues") or [])
                if not str(item).startswith("expected_")
            ]
        # 旧报告里 runtime_review_issues 曾混入期望术语审计结果，重打分时剔除，
        # 否则会同时出现线上 review 和审计两条来源不同的重复问题。
        runtime_issues = [
            item for item in runtime_issues if not str(item).startswith("expected_")
        ]
        row["runtime_review_issues"] = runtime_issues
        row["review_issues"] = runtime_issues + expected_issues
        passed += 1 if expected_review_passed else 0
        runtime_passed += 1 if runtime_review_passed else 0
        human += 1 if row.get("needs_human") else 0
        latencies.append(int(row.get("latency_ms") or 0))

    latencies.sort()
    count = len(payload["rows"])
    payload["summary"] = {
        "cases": count,
        "term_hit_rate": _percent(term_hit, term_total),
        "term_strict_hit_rate": _percent(strict_term_hit, term_total),
        "terms_total": term_total,
        "terms_covered_by_longer": terms_covered,
        "entity_keep_rate": _percent(keep_hit, keep_total),
        "entities_total": keep_total,
        "review_pass_rate": _percent(passed, count),
        "runtime_review_pass_rate": _percent(runtime_passed, count),
        "expected_term_failure_cases": term_failure_cases,
        "expected_entity_failure_cases": entity_failure_cases,
        "runtime_pass_audit_fail_cases": runtime_pass_audit_fail,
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


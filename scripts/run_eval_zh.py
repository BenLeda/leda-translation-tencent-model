"""跑中文评测集，出术语命中、实体保留、review 通过率和延迟。

    python scripts/run_eval_zh.py --suite outbound-regression
    python scripts/run_eval_zh.py --suite inbound-real
    python scripts/run_eval_zh.py --limit 20
    python scripts/run_eval_zh.py --cases eval/eval_zh.json

明细写到 reports/<suite>_<时间>.json：每条的译文、耗时、严格/覆盖术语命中、
评测审计结果、线上规则 review 结果和实体保留情况。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.eval_scoring import score_expected_terms  # noqa: E402
from app.glossary_service import GlossaryService  # noqa: E402
from app.protected_entities import load_protected_names  # noqa: E402
from app.review_agent import ReviewAgent  # noqa: E402
from app.translation_provider import build_translation_provider  # noqa: E402
from app.translation_service import TranslationService  # noqa: E402


def _percent(hit: int, total: int) -> float:
    return round(hit / total * 100, 1) if total else 100.0


async def run(cases: list[dict], suite: dict | None = None) -> dict:
    glossary = GlossaryService(settings.glossary_path)
    service = TranslationService(
        glossary,
        0.80,
        build_translation_provider(settings),
        reviewer=ReviewAgent(),
        protected_names=load_protected_names(settings.protected_entities_path),
    )

    rows: list[dict] = []
    term_total = term_hit = strict_term_hit = terms_covered = 0
    keep_total = keep_hit = passed = runtime_passed = needs_human = 0
    term_failure_cases = entity_failure_cases = runtime_pass_audit_fail = 0
    latencies: list[float] = []

    for index, case in enumerate(cases, start=1):
        started = time.perf_counter()
        result = None
        error = None
        for attempt in range(2):
            try:
                result = await service.translate(
                    case["text"],
                    case.get("source_language") or "zh-CN",
                    case["target_language"],
                )
                break
            except Exception as exc:  # noqa: BLE001  网络抖动重试一次再算失败
                error = exc
                if attempt == 0:
                    await asyncio.sleep(1.5)
        if result is None:
            exc = error
            elapsed = time.perf_counter() - started
            term_score = score_expected_terms(
                case.get("expected_terms") or [], ""
            )
            rows.append(
                {
                    "id": case["id"],
                    "origin": case.get("origin"),
                    "scene": case["scene"],
                    "source_language": case.get("source_language") or "zh-CN",
                    "target": case["target_language"],
                    "direction": (
                        f"{case.get('source_language') or 'zh-CN'}->"
                        f"{case['target_language']}"
                    ),
                    "source": case["text"],
                    "output": "",
                    "latency_ms": int(elapsed * 1000),
                    "term_matches": term_score["details"],
                    "strict_missing_terms": term_score["strict_missing_terms"],
                    "covered_terms": term_score["covered_terms"],
                    "missing_terms": term_score["missing_terms"],
                    "missing_must_keep": list(case.get("must_keep") or []),
                    "review_passed": False,
                    "runtime_review_passed": False,
                    "review_issues": [f"error: {exc}"],
                    "runtime_review_issues": [f"error: {exc}"],
                    "needs_human": True,
                    "warnings": ["request_failed"],
                }
            )
            term_total += term_score["terms_total"]
            strict_term_hit += term_score["strict_hit_count"]
            terms_covered += term_score["covered_count"]
            term_hit += term_score["hit_count"]
            keep_total += len(case.get("must_keep") or [])
            needs_human += 1
            latencies.append(elapsed)
            if index % 25 == 0:
                print(f"  ...{index}/{len(cases)}", flush=True)
            continue
        elapsed = time.perf_counter() - started
        latencies.append(elapsed)
        out = result.translation

        term_score = score_expected_terms(case.get("expected_terms") or [], out)
        missing_terms = term_score["missing_terms"]
        missing_keep = [token for token in case.get("must_keep") or [] if token not in out]
        term_total += term_score["terms_total"]
        strict_term_hit += term_score["strict_hit_count"]
        terms_covered += term_score["covered_count"]
        term_hit += term_score["hit_count"]
        keep_total += len(case.get("must_keep") or [])
        keep_hit += len(case.get("must_keep") or []) - len(missing_keep)
        runtime_review_passed = bool((result.review or {}).get("passed", True))
        expected_review_passed = (
            runtime_review_passed and not missing_terms and not missing_keep
        )
        term_failure_cases += 1 if missing_terms else 0
        entity_failure_cases += 1 if missing_keep else 0
        runtime_pass_audit_fail += int(
            runtime_review_passed and not expected_review_passed
        )
        passed += 1 if expected_review_passed else 0
        runtime_passed += 1 if runtime_review_passed else 0
        needs_human += 1 if result.needs_human else 0

        runtime_issues = [
            item.get("code") for item in (result.review or {}).get("issues", [])
        ]
        expected_issues = [f"expected_term_missing:{term}" for term in missing_terms]
        expected_issues += [
            f"expected_entity_missing:{entity}" for entity in missing_keep
        ]

        rows.append(
            {
                "id": case["id"],
                "origin": case.get("origin"),
                "scene": case["scene"],
                "source_language": case.get("source_language") or "zh-CN",
                "target": case["target_language"],
                "direction": (
                    f"{case.get('source_language') or 'zh-CN'}->"
                    f"{case['target_language']}"
                ),
                "source": case["text"],
                "output": out,
                "latency_ms": int(elapsed * 1000),
                "term_matches": term_score["details"],
                "strict_missing_terms": term_score["strict_missing_terms"],
                "covered_terms": term_score["covered_terms"],
                "missing_terms": missing_terms,
                "missing_must_keep": missing_keep,
                "review_passed": expected_review_passed,
                "runtime_review_passed": runtime_review_passed,
                "review_issues": runtime_issues + expected_issues,
                "runtime_review_issues": runtime_issues,
                "needs_human": result.needs_human,
                "warnings": result.warnings,
            }
        )
        if index % 25 == 0:
            print(f"  ...{index}/{len(cases)}", flush=True)

    latencies.sort()
    count = len(rows)
    timed = len(latencies)
    summary = {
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
        "needs_human": needs_human,
        "p50_ms": int(latencies[timed // 2] * 1000) if timed else 0,
        "p90_ms": int(latencies[min(timed - 1, int(timed * 0.9))] * 1000) if timed else 0,
    }
    return {"suite": suite or {}, "summary": summary, "rows": rows}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases")
    parser.add_argument("--suite", help="Suite id from eval/suites.json")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--prefix")
    args = parser.parse_args()

    suite = None
    if args.suite:
        suites_path = ROOT / "eval" / "suites.json"
        suites = json.loads(suites_path.read_text(encoding="utf-8"))["suites"]
        if args.suite not in suites:
            raise SystemExit(f"未知评测集: {args.suite}")
        suite = dict(suites[args.suite])
        path = (ROOT / suite["file"]).resolve()
    else:
        path = (ROOT / (args.cases or "eval/eval_zh_200.json")).resolve()
    document = json.loads(path.read_text(encoding="utf-8"))
    cases = document["cases"]
    if not cases:
        raise SystemExit(f"评测集尚未开始采集: {path}")
    minimum_cases = int((suite or {}).get("minimum_cases") or 0)
    if minimum_cases and len(cases) < minimum_cases:
        raise SystemExit(
            f"评测集至少需要 {minimum_cases} 条才能汇总，当前只有 {len(cases)} 条"
        )
    if args.limit:
        cases = cases[: args.limit]

    if suite is not None:
        suite.update(
            {
                key: document[key]
                for key in (
                    "schema_version",
                    "suite_id",
                    "direction",
                    "purpose",
                    "origin",
                    "status",
                )
                if key in document
            }
        )

    payload = asyncio.run(run(cases, suite))
    payload["run"] = {
        "provider": getattr(settings, "translation_provider", None),
        "model": getattr(settings, "translation_model", None),
    }
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    out_dir = ROOT / "reports"
    out_dir.mkdir(exist_ok=True)
    prefix = args.prefix or (suite or {}).get("report_prefix") or "eval_zh"
    report = out_dir / f"{prefix}_{stamp}.json"
    report.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    summary = payload["summary"]
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"明细：{report}")


if __name__ == "__main__":
    main()

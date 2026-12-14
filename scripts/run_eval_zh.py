"""跑中文评测集，出术语命中、实体保留、review 通过率和延迟。

    python scripts/run_eval_zh.py                       # 200 条全跑
    python scripts/run_eval_zh.py --limit 20            # 先抽 20 条
    python scripts/run_eval_zh.py --cases eval/eval_zh.json

明细写到 reports/eval_zh_<时间>.json：每条的译文、耗时、命中情况、丢的术语和实体。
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
from app.glossary_service import GlossaryService  # noqa: E402
from app.protected_entities import load_protected_names  # noqa: E402
from app.review_agent import ReviewAgent  # noqa: E402
from app.term_forms import is_fixed, term_present  # noqa: E402
from app.translation_provider import build_translation_provider  # noqa: E402
from app.translation_service import TranslationService  # noqa: E402


def _percent(hit: int, total: int) -> float:
    return round(hit / total * 100, 1) if total else 100.0


async def run(cases: list[dict]) -> dict:
    glossary = GlossaryService(settings.glossary_path)
    service = TranslationService(
        glossary,
        0.80,
        build_translation_provider(settings),
        reviewer=ReviewAgent(),
        protected_names=load_protected_names(settings.protected_entities_path),
    )

    rows: list[dict] = []
    term_total = term_hit = keep_total = keep_hit = passed = needs_human = 0
    latencies: list[float] = []

    for index, case in enumerate(cases, start=1):
        started = time.perf_counter()
        result = None
        error = None
        for attempt in range(2):
            try:
                result = await service.translate(
                    case["text"], "zh-CN", case["target_language"]
                )
                break
            except Exception as exc:  # noqa: BLE001  网络抖动重试一次再算失败
                error = exc
                if attempt == 0:
                    await asyncio.sleep(1.5)
        if result is None:
            exc = error
            elapsed = time.perf_counter() - started
            rows.append(
                {
                    "id": case["id"],
                    "scene": case["scene"],
                    "target": case["target_language"],
                    "source": case["text"],
                    "output": "",
                    "latency_ms": int(elapsed * 1000),
                    "missing_terms": [t["source"] for t in case.get("expected_terms") or []],
                    "missing_must_keep": list(case.get("must_keep") or []),
                    "review_passed": False,
                    "review_issues": [f"error: {exc}"],
                    "needs_human": True,
                    "warnings": ["request_failed"],
                }
            )
            term_total += len(case.get("expected_terms") or [])
            keep_total += len(case.get("must_keep") or [])
            needs_human += 1
            latencies.append(elapsed)
            if index % 25 == 0:
                print(f"  ...{index}/{len(cases)}", flush=True)
            continue
        elapsed = time.perf_counter() - started
        latencies.append(elapsed)
        out = result.translation

        missing_terms = [
            term["source"]
            for term in case.get("expected_terms") or []
            if not term_present(term["translation"], out, is_fixed(term["translation"]))
        ]
        missing_keep = [token for token in case.get("must_keep") or [] if token not in out]
        term_total += len(case.get("expected_terms") or [])
        term_hit += len(case.get("expected_terms") or []) - len(missing_terms)
        keep_total += len(case.get("must_keep") or [])
        keep_hit += len(case.get("must_keep") or []) - len(missing_keep)
        review_passed = bool((result.review or {}).get("passed", True))
        passed += 1 if review_passed else 0
        needs_human += 1 if result.needs_human else 0

        rows.append(
            {
                "id": case["id"],
                "scene": case["scene"],
                "target": case["target_language"],
                "source": case["text"],
                "output": out,
                "latency_ms": int(elapsed * 1000),
                "missing_terms": missing_terms,
                "missing_must_keep": missing_keep,
                "review_passed": review_passed,
                "review_issues": [item.get("code") for item in (result.review or {}).get("issues", [])],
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
        "terms_total": term_total,
        "entity_keep_rate": _percent(keep_hit, keep_total),
        "entities_total": keep_total,
        "review_pass_rate": _percent(passed, count),
        "needs_human": needs_human,
        "p50_ms": int(latencies[timed // 2] * 1000) if timed else 0,
        "p90_ms": int(latencies[min(timed - 1, int(timed * 0.9))] * 1000) if timed else 0,
    }
    return {"summary": summary, "rows": rows}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default="eval/eval_zh_200.json")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    path = (ROOT / args.cases).resolve()
    cases = json.loads(path.read_text(encoding="utf-8"))["cases"]
    if args.limit:
        cases = cases[: args.limit]

    payload = asyncio.run(run(cases))
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    out_dir = ROOT / "reports"
    out_dir.mkdir(exist_ok=True)
    report = out_dir / f"eval_zh_{stamp}.json"
    report.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    summary = payload["summary"]
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"明细：{report}")


if __name__ == "__main__":
    main()

"""跑沟通模式（自然聊天 + 明确出稿/翻译）评测。

    python scripts/run_eval_communication.py --suite communication-regression
    python scripts/run_eval_communication.py --limit 5

评测会真实调用沟通模型和既定翻译链路，覆盖自然回答、明确起草和翻译，明细写到
reports/eval_communication_<时间>.json。它只应作为发布前回归，不用于日常巡检。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.communication_agent import CommunicationAgent  # noqa: E402
from app.communication_service import CommunicationService  # noqa: E402
from app.config import settings  # noqa: E402
from app.glossary_service import GlossaryService  # noqa: E402
from app.llm_client import OpenAICompatibleChatClient  # noqa: E402
from app.protected_entities import load_protected_names  # noqa: E402
from app.review_agent import ReviewAgent  # noqa: E402
from app.schemas import CommunicateRequest  # noqa: E402
from app.translation_provider import build_translation_provider  # noqa: E402
from app.translation_service import TranslationService  # noqa: E402


def _percent(hit: int, total: int) -> float:
    return round(hit / total * 100, 1) if total else 100.0


def _norm(value: object) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return " ".join(text.split())


def _include_failures(
    text: str, groups: list[list[str]] | None, field: str
) -> list[str]:
    normalized = _norm(text)
    failures: list[str] = []
    for group in groups or []:
        options = [str(item) for item in group] if isinstance(group, list) else [str(group)]
        if not any(_norm(token) in normalized for token in options if token.strip()):
            failures.append(f"{field}_missing_any:{' / '.join(options)}")
    return failures


def _exclude_failures(
    text: str, tokens: list[str] | None, field: str
) -> list[str]:
    normalized = _norm(text)
    return [
        f"{field}_unexpected:{token}"
        for token in tokens or []
        if token.strip() and _norm(token) in normalized
    ]


def _check_content(case: dict[str, Any], result: Any) -> list[str]:
    failures: list[str] = []
    failures.extend(
        _include_failures(
            result.canonical_zh, case.get("canonical_include_any"), "canonical"
        )
    )
    failures.extend(
        _exclude_failures(
            result.canonical_zh, case.get("canonical_exclude_any"), "canonical"
        )
    )
    failures.extend(
        _include_failures(
            result.translation,
            case.get("translation_include_any"),
            "translation",
        )
    )
    failures.extend(
        _exclude_failures(
            result.translation,
            case.get("translation_exclude_any"),
            "translation",
        )
    )
    failures.extend(
        _include_failures(result.answer, case.get("answer_include_any"), "answer")
    )
    failures.extend(
        _include_failures(
            "\n".join(result.questions),
            case.get("questions_include_any"),
            "questions",
        )
    )
    if case.get("require_change_or_answer"):
        previous = str(case.get("previous_canonical_zh") or "")
        changed = bool(result.canonical_zh.strip()) and (
            _norm(result.canonical_zh) != _norm(previous)
        )
        explained = bool(str(result.answer or "").strip())
        if not changed and not explained:
            failures.append("revision_unchanged_without_explanation")
    if case.get("expect_empty_canonical") and result.canonical_zh.strip():
        failures.append("canonical_expected_empty")
    if case.get("expect_empty_translation") and result.translation.strip():
        failures.append("translation_expected_empty")
    return failures


def _status_failures(case: dict[str, Any], result: Any) -> list[str]:
    expected = case.get("expected_status")
    expected_any = case.get("expected_status_any")
    if expected and result.status != expected:
        return [f"status:{result.status}!=expected:{expected}"]
    if expected_any and result.status not in expected_any:
        return [
            f"status:{result.status} not in {','.join(str(item) for item in expected_any)}"
        ]
    return []


def _target_failures(case: dict[str, Any], result: Any) -> list[str]:
    expected = case.get("expected_target_language")
    if expected and result.target_language != expected:
        return [f"target:{result.target_language}!=expected:{expected}"]
    return []


def _build_service() -> tuple[CommunicationService, GlossaryService]:
    glossary = GlossaryService(settings.glossary_path)
    translator = TranslationService(
        glossary,
        settings.language_confidence_threshold,
        build_translation_provider(settings),
        reviewer=ReviewAgent(),
        protected_names=load_protected_names(settings.protected_entities_path),
    )
    agent = CommunicationAgent(
        OpenAICompatibleChatClient(
            api_url=settings.communication_api_url,
            api_key=settings.communication_api_key,
            model=settings.communication_model,
            timeout_seconds=settings.communication_timeout_seconds,
            temperature=settings.communication_temperature,
            error_prefix="communication",
            reasoning_effort=settings.communication_reasoning_effort,
        ),
        timeout_seconds=settings.communication_timeout_seconds,
        temperature=settings.communication_temperature,
    )
    return CommunicationService(agent, translator, glossary), glossary


async def run(cases: list[dict[str, Any]], suite: dict[str, Any] | None = None) -> dict:
    service, _ = _build_service()
    rows: list[dict[str, Any]] = []
    latencies: list[float] = []

    for index, case in enumerate(cases, start=1):
        operator_message = case.get("message") or case["sales_input"]
        request = CommunicateRequest.model_validate(
            {
                "message": operator_message,
                "target_language": case["target_language"],
                "conversation_context": case.get("conversation_context") or [],
                "context_note": case.get("context_note") or "",
                "history": case.get("history") or [],
                "previous_canonical_zh": case.get("previous_canonical_zh") or "",
                "previous_translation": case.get("previous_translation") or "",
            }
        )
        started = time.perf_counter()
        result = None
        error = ""
        try:
            result = await service.communicate(request)
        except Exception as exc:  # noqa: BLE001 - 单条失败要落进报告，不中断整套
            error = f"{type(exc).__name__}: {exc}"
        elapsed = time.perf_counter() - started
        latencies.append(elapsed)

        if result is None:
            rows.append(
                {
                    "id": case["id"],
                    "scene": case.get("scene"),
                    "status": "error",
                    "status_passed": False,
                    "content_passed": False,
                    "overall_passed": False,
                    "status_issues": [f"request_failed:{error}"],
                    "target_issues": [],
                    "content_issues": [],
                    "message": operator_message,
                    "target_language": case["target_language"],
                    "canonical_zh": "",
                    "translation": "",
                    "answer": "",
                    "questions": [],
                    "glossary_terms": [],
                    "warnings": [],
                    "needs_human": True,
                    "review": None,
                    "latency_ms": int(elapsed * 1000),
                    "notes": case.get("notes") or "",
                }
            )
        else:
            status_issues = _status_failures(case, result)
            target_issues = _target_failures(case, result)
            content_issues = _check_content(case, result)
            status_passed = not status_issues
            content_passed = not target_issues and not content_issues
            rows.append(
                {
                    "id": case["id"],
                    "scene": case.get("scene"),
                    "status": result.status,
                    "status_passed": status_passed,
                    "content_passed": content_passed,
                    "overall_passed": status_passed and content_passed,
                    "status_issues": status_issues,
                    "target_issues": target_issues,
                    "content_issues": content_issues,
                    "message": operator_message,
                    "target_language": case["target_language"],
                    "resolved_target_language": result.target_language,
                    "canonical_zh": result.canonical_zh,
                    "translation": result.translation,
                    "answer": result.answer,
                    "questions": result.questions,
                    "glossary_terms": result.glossary_terms,
                    "warnings": result.warnings,
                    "needs_human": result.needs_human,
                    "review": result.review,
                    "latency_ms": int(elapsed * 1000),
                    "notes": case.get("notes") or "",
                }
            )
        if index % 5 == 0:
            print(f"  ...{index}/{len(cases)}", flush=True)

    latencies.sort()
    count = len(rows)
    status_hits = sum(1 for row in rows if row["status_passed"])
    content_hits = sum(1 for row in rows if row["content_passed"])
    overall_hits = sum(1 for row in rows if row["overall_passed"])
    summary = {
        "cases": count,
        "status_pass_rate": _percent(status_hits, count),
        "content_pass_rate": _percent(content_hits, count),
        "overall_pass_rate": _percent(overall_hits, count),
        "failed_cases": [row["id"] for row in rows if not row["overall_passed"]],
        "p50_ms": (
            int(latencies[count // 2] * 1000) if latencies else 0
        ),
        "p90_ms": (
            int(latencies[min(count - 1, int(count * 0.9))] * 1000)
            if latencies
            else 0
        ),
    }
    return {"suite": suite or {}, "summary": summary, "rows": rows}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases")
    parser.add_argument("--suite", default="communication-regression")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--prefix")
    args = parser.parse_args()

    if args.suite:
        suites_path = ROOT / "eval" / "suites.json"
        suites = json.loads(suites_path.read_text(encoding="utf-8"))["suites"]
        if args.suite not in suites:
            raise SystemExit(f"未知评测集: {args.suite}")
        suite = dict(suites[args.suite])
        path = (ROOT / suite["file"]).resolve()
    else:
        suite = None
        path = (ROOT / (args.cases or "eval/eval_communication.json")).resolve()

    document = json.loads(path.read_text(encoding="utf-8"))
    cases = document["cases"]
    if not cases:
        raise SystemExit(f"评测集为空: {path}")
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
        "communication_model": getattr(settings, "communication_model", None),
        "translation_provider": getattr(settings, "translation_provider", None),
        "translation_model": getattr(settings, "translation_model", None),
    }
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    out_dir = ROOT / "reports"
    out_dir.mkdir(exist_ok=True)
    prefix = args.prefix or (suite or {}).get("report_prefix") or "eval_communication"
    report = out_dir / f"{prefix}_{stamp}.json"
    report.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(json.dumps(payload["summary"], ensure_ascii=False, indent=2))
    print(f"明细：{report}")


if __name__ == "__main__":
    main()

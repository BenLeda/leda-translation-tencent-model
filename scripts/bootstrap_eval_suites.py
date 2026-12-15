"""Create the versioned evaluation suites from the legacy 114-case export.

This is a one-time bootstrap. It refuses to overwrite human labels; use
--force only when replacing the generated baseline on purpose.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "eval"
VERSION_DATE = date(2026, 12, 14).isoformat()


def _write_json(path: Path, value: dict, *, force: bool) -> None:
    if path.exists() and not force:
        raise SystemExit(f"拒绝覆盖已有评测文件: {path}")
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _cases_hash(cases: list[dict]) -> str:
    raw = json.dumps(cases, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    legacy_path = EVAL / "eval_set.json"
    legacy = json.loads(legacy_path.read_text(encoding="utf-8"))
    real_cases = [
        copy.deepcopy(case)
        for case in legacy["cases"]
        if case.get("origin") == "real"
    ]
    if len(real_cases) != 99:
        raise SystemExit(f"预期 99 条真实入站消息，实际 {len(real_cases)}")
    if any(
        case.get("source_language") not in {"en", "es", "fr"}
        or case.get("target_language") != "zh-CN"
        for case in real_cases
    ):
        raise SystemExit("真实入站集应只包含 en/es/fr -> zh-CN")

    source_hash = _cases_hash(real_cases)
    for case in real_cases:
        case["legacy_suite"] = "eval-set-114-20261211"
        case["human_review"] = {
            "gold_translation": "",
            "verdict": "",
            "reviewer": "",
            "reviewed_at": "",
            "notes": "",
        }
        for term in case.get("expected_terms") or []:
            # Empty means the glossary variants are the only accepted forms.
            # A domain reviewer may add a semantically equivalent Chinese form.
            term["accepted_variants"] = []

    inbound = {
        "schema_version": 2,
        "suite_id": "inbound-real-20261214",
        "version_date": VERSION_DATE,
        "direction": "en/es/fr -> zh-CN",
        "purpose": "real_customer_comprehension",
        "origin": "real",
        "status": "official_pending_human_labels",
        "source": {
            "system": "b2bcs",
            "legacy_suite": "eval-set-114-20261211",
            "description": "99 条脱敏后的真实客户来信；原 114 条中的 15 条合成用例不进入本集",
            "source_cases_sha256": source_hash,
        },
        "privacy": "入库版本已脱敏邮箱、电话和长订单号；原始消息仍只在 .local",
        "review_policy": {
            "strict_terms": "只接受词库 variants 与人工 accepted_variants",
            "longer_term_cover": "短术语被已命中的长术语覆盖时只算有效覆盖，不重复算命中",
            "runtime_review": "流水线规则 review 单独统计",
            "acceptance_review": "规则 review + 预期术语 + 实体全部通过；最终仍需人工判定",
        },
        "cases": real_cases,
    }

    outbound_acceptance = {
        "schema_version": 1,
        "suite_id": "outbound-real-acceptance-20261214",
        "version_date": VERSION_DATE,
        "direction": "zh-CN -> en/es/de",
        "purpose": "real_business_acceptance",
        "origin": "real",
        "status": "collecting",
        "target_cases": "30-50",
        "minimum_cases": 30,
        "maximum_cases": 50,
        "collection_rule": "每条必须同时有中文原稿、实际发送外语译文、目标语种和真实会话标识；不能从外语译文反推中文原稿充数。",
        "privacy": "只把脱敏后的最小字段提交到仓库；原始映射留在本地安全目录。",
        "required_case_fields": [
            "id",
            "conversation_id",
            "captured_at",
            "scene",
            "tone",
            "source_language",
            "target_language",
            "source_text",
            "sent_text",
            "human_review",
        ],
        "human_review_fields": [
            "send_ready",
            "critical_error",
            "reviewer",
            "reviewed_at",
            "notes",
        ],
        "cases": [],
    }

    suites = {
        "schema_version": 1,
        "updated_at": VERSION_DATE,
        "suites": {
            "inbound-real": {
                "file": "eval/eval_inbound_real.json",
                "cases": 99,
                "direction": "en/es/fr -> zh-CN",
                "purpose": "real_customer_comprehension",
                "origin": "real",
                "status": "official_pending_human_labels",
                "report_prefix": "eval_inbound_real",
            },
            "outbound-regression": {
                "file": "eval/eval_zh_200.json",
                "cases": 200,
                "direction": "zh-CN -> en/es/de",
                "purpose": "synthetic_regression_only",
                "origin": "synthetic",
                "status": "ready_for_regression",
                "report_prefix": "eval_outbound_regression",
            },
            "outbound-acceptance": {
                "file": "eval/eval_outbound_acceptance.json",
                "cases": 0,
                "target_cases": "30-50",
                "minimum_cases": 30,
                "maximum_cases": 50,
                "direction": "zh-CN -> en/es/de",
                "purpose": "real_business_acceptance",
                "origin": "real",
                "status": "collecting",
                "report_prefix": "eval_outbound_acceptance",
            },
        },
    }

    _write_json(EVAL / "eval_inbound_real.json", inbound, force=args.force)
    _write_json(
        EVAL / "eval_outbound_acceptance.json",
        outbound_acceptance,
        force=args.force,
    )
    _write_json(EVAL / "suites.json", suites, force=args.force)
    print(f"inbound={len(real_cases)} sha256={source_hash}")
    print("outbound acceptance is collecting; no cases were fabricated")


if __name__ == "__main__":
    main()

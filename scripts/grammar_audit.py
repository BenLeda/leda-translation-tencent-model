"""逐条抄检译文：语法、词序、内容偏差。

用单独的审计模型（AUDIT_API_URL / AUDIT_API_KEY / AUDIT_MODEL），
跟线上翻译不是同一个模型，避免「自己批自己」。

    python scripts/grammar_audit.py                    # 最新一份 reports/eval_zh_*.json
    python scripts/grammar_audit.py reports/xxx.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.llm_client import OpenAICompatibleChatClient  # noqa: E402


LANGUAGE_NAMES = {"en": "English", "es": "Spanish", "de": "German"}

SYSTEM = """You are a native {language} copy editor at a company that exports wigs
and hair products. You are given a Chinese message written by a sales agent and
the {language} translation that will be sent to the customer.

Report ONLY objective defects:
- grammar: case, gender, number, article, verb agreement, tense, word order
- a sentence a native speaker would call wrong or ungrammatical
- content that is missing, added, or contradicted compared with the source

Do not comment on tone, politeness, style preferences or synonym choice.
Ignore the terminology register as long as the meaning is right.

Answer with strict JSON only, no prose, no code fences:
{{"ok": true, "errors": []}}
or
{{"ok": false, "errors": [{{"span": "the exact wrong fragment", "problem": "what is wrong", "suggest": "corrected fragment"}}]}}"""


def _parse(raw: str) -> dict:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
    if text.endswith("```"):
        text = text.rsplit("```", 1)[0]
    text = text.strip()
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < 0:
        return {"ok": False, "errors": [{"span": "", "problem": "unparsable audit answer", "suggest": ""}]}
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return {"ok": False, "errors": [{"span": "", "problem": "unparsable audit answer", "suggest": ""}]}
    errors = data.get("errors") or []
    return {"ok": bool(data.get("ok", not errors)), "errors": errors}


async def audit(rows: list[dict], concurrency: int) -> list[dict]:
    client = OpenAICompatibleChatClient(
        api_url=os.getenv("AUDIT_API_URL", ""),
        api_key=os.getenv("AUDIT_API_KEY", ""),
        model=os.getenv("AUDIT_MODEL", ""),
        # 离线跑，等得起。
        timeout_seconds=60.0,
        temperature=0.0,
        error_prefix="grammar_audit",
    )
    limiter = asyncio.Semaphore(concurrency)
    results: list[dict] = []

    async def one(row: dict) -> None:
        language = LANGUAGE_NAMES.get(row["target"], row["target"])
        user = (
            f"Source (Chinese): {row['source']}\n"
            f"Translation ({language}): {row['output']}"
        )
        async with limiter:
            try:
                raw = await client.complete(SYSTEM.format(language=language), user)
                verdict = _parse(raw)
            except Exception as exc:  # noqa: BLE001
                verdict = {"ok": False, "errors": [{"span": "", "problem": f"audit failed: {exc}", "suggest": ""}]}
        results.append({"id": row["id"], "target": row["target"], **verdict})

    await asyncio.gather(*(one(row) for row in rows))
    results.sort(key=lambda item: item["id"])
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("report", nargs="?", type=Path, default=None)
    parser.add_argument("--concurrency", type=int, default=4)
    args = parser.parse_args()

    source = args.report or sorted((ROOT / "reports").glob("eval_zh_*.json"))[-1]
    payload = json.loads(source.read_text(encoding="utf-8"))
    rows = payload["rows"]
    print(f"审查 {len(rows)} 条：{source.name}", flush=True)

    results = asyncio.run(audit(rows, args.concurrency))
    bad = [item for item in results if not item["ok"]]
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    out = ROOT / "reports" / f"grammar_audit_{stamp}.json"
    out.write_text(
        json.dumps({"source": source.name, "rows": results}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"有问题的 {len(bad)}/{len(results)} 条 -> {out}")
    for item in bad[:20]:
        first = (item["errors"] or [{}])[0]
        print(f"  {item['id']} [{item['target']}] {first.get('problem', '')} | {first.get('span', '')} -> {first.get('suggest', '')}")


if __name__ == "__main__":
    main()


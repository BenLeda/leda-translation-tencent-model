"""Compare polish and terminology models on real business sentences.

Runs the same inputs through both candidate models and records latency,
tokens, estimated cost and rule-based quality checks. Output is JSON plus a
Markdown table so the numbers can be pasted into a decision note.

Usage (from wig-translation-api/):
    ./.venv/Scripts/python.exe scripts/bench_polish_models.py
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from app.config import settings
from app.translation_provider import ProviderTranslationRequest, build_translation_provider


BASE_URL = os.getenv("BENCH_BASE_URL", "https://router.requesty.ai/v1")
API_KEY = os.getenv("BENCH_API_KEY", "")

MODELS = ["openai/gpt-5.4-mini", "openai/gpt-6-luna"]

# USD per token, from GET /v1/models on 2026-12-11.
PRICE = {
    "openai/gpt-5.4-mini": (7.5e-7, 4.5e-6),
    "openai/gpt-6-luna": (1e-7, 5e-7),
}
USD_TO_CNY = 7.15

CONCURRENCY = 4


@dataclass
class Case:
    id: str
    tone: str
    zh: str
    target: str = "en"
    must_keep: list[str] = field(default_factory=list)


POLISH_CASES = [
    Case("complaint-cap", "apologetic", "抱歉，这批货的发帽确实偏紧，我们给你补发两顶，你看可以吗？", must_keep=["两"]),
    Case("quote-price", "neutral-business", "这款13x4的蕾丝网帽单价120美元，含运费，5到7天到货。", must_keep=["13x4", "120", "5", "7"]),
    Case("stock", "direct", "这个款我们仓库有现货，今天下单今天发出。"),
    Case("delay", "apologetic", "物流那边说你的包裹晚了两天，我们已经催了。", must_keep=["两"]),
    Case("wholesale", "neutral-business", "我们只做批发，主要供货给专业沙龙和美发店。"),
    Case("wrong-brand", "apologetic", "你好，我们不是 Cynosure Hair，我们是 Newtimes Hair。"),
    Case("size-guide", "neutral-business", "你可以量一下头围，54到56厘米选M码。", must_keep=["54", "56", "M"]),
    Case("sample", "neutral-business", "样品可以寄，运费你那边付，下单后我们扣掉。"),
    Case("return", "apologetic", "退货我们收到后3个工作日内退款。", must_keep=["3"]),
    Case("greeting", "direct", "在的，请问有什么可以帮你？"),
]

TERM_CASES = [
    ("cap", "这个发帽是13x4的，可以调节大小。", "cap", ["发帽"]),
    ("lace-frontal", "这是蕾丝前网的款式，戴起来更自然。", "lace frontal", ["蕾丝前网"]),
    ("closure", "前额发块和发帘我们都有现货。", "closure", ["前额发块"]),
    ("unit", "这个月我们出了500顶。", "unit", ["顶"]),
    ("hd-lace", "这款用的是高清蕾丝，很透。", "HD lace", ["高清蕾丝"]),
    ("bundle", "一顶假发需要三束发帘。", "bundle", ["发帘"]),
    ("topper", "头顶发片适合发量少的人。", "topper", ["头顶发片"]),
    ("glueless", "这是免胶款，自己就能戴。", "glueless", ["免胶"]),
]

POLISH_PROMPT = (
    "You are editing a customer-service message for a wig wholesale company.\n"
    "Rewrite it so it sounds natural and {tone} to the customer.\n"
    "Rules: keep every number, size, price and product term exactly as written; "
    "do not add promises, discounts or information the original did not contain; "
    "return only the rewritten sentence."
)

TERM_PROMPT = (
    "You translate Chinese customer-service text into English for a wig factory.\n"
    "Use these industry terms exactly:\n{glossary}\n"
    "Return only the translation."
)


async def chat(client: httpx.AsyncClient, model: str, system: str, user: str, reasoning: str | None):
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    if reasoning:
        body["reasoning_effort"] = reasoning
    started = time.perf_counter()
    response = await client.post(
        f"{BASE_URL.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {API_KEY}"},
        json=body,
        timeout=90,
    )
    elapsed = time.perf_counter() - started
    response.raise_for_status()
    payload = response.json()
    usage = payload.get("usage", {})
    text = (payload["choices"][0]["message"].get("content") or "").strip()
    return {
        "text": text,
        "latency": elapsed,
        "in_tokens": usage.get("prompt_tokens", 0),
        "out_tokens": usage.get("completion_tokens", 0),
    }


_PROMISE_WORDS = re.compile(
    r"\b(guarantee|guaranteed|free|refund you|discount|always|never|promise|compensat\w*)\b",
    re.IGNORECASE,
)


def entity_ok(case: Case, text: str) -> bool:
    return all(item in text for item in case.must_keep)


def check_polish(case: Case, output: str, source_mt: str) -> dict:
    added_promises = [
        word
        for word in _PROMISE_WORDS.findall(output)
        if word.lower() not in source_mt.lower()
    ]
    growth = len(output) / max(len(source_mt), 1)
    return {
        "entities_kept": entity_ok(case, output),
        "added_promises": sorted(set(added_promises)),
        "length_ratio": round(growth, 2),
        "length_ok": growth <= 1.35,
        "empty": not output,
    }


async def run_polish(client, model, reasoning, mt_provider, semaphore) -> list[dict]:
    rows = []
    for case in POLISH_CASES:
        async with semaphore:
            mt = await mt_provider.translate(
                ProviderTranslationRequest(case.zh, "zh-CN", case.target, [], [])
            )
            try:
                result = await chat(
                    client, model, POLISH_PROMPT.format(tone=case.tone), mt, reasoning
                )
                checks = check_polish(case, result["text"], mt)
            except Exception as exc:  # noqa: BLE001
                rows.append({"id": case.id, "error": f"{type(exc).__name__}: {exc}"[:200]})
                continue
        rows.append({"id": case.id, "tone": case.tone, "mt": mt, **result, **checks})
    return rows


async def run_terms(client, model, reasoning, semaphore) -> list[dict]:
    rows = []
    for case_id, zh, term, expect in TERM_CASES:
        glossary = f"- {term}"
        async with semaphore:
            try:
                result = await chat(
                    client, model, TERM_PROMPT.format(glossary=glossary), zh, reasoning
                )
            except Exception as exc:  # noqa: BLE001
                rows.append({"id": case_id, "error": f"{type(exc).__name__}: {exc}"[:200]})
                continue
        text = result["text"]
        rows.append(
            {
                "id": case_id,
                "zh": zh,
                "term": term,
                "expect": expect,
                **result,
                "term_kept": term.lower() in text.lower(),
                "empty": not text,
            }
        )
    return rows


def summarize(rows: list[dict], model: str) -> dict:
    ok = [r for r in rows if "error" not in r]
    if not ok:
        return {"model": model, "errors": len(rows)}
    latencies = [r["latency"] for r in ok]
    cost = sum(
        r["in_tokens"] * PRICE[model][0] + r["out_tokens"] * PRICE[model][1] for r in ok
    ) / len(ok)
    return {
        "model": model,
        "n": len(ok),
        "errors": len(rows) - len(ok),
        "p50_s": round(statistics.median(latencies), 2),
        "p95_s": round(sorted(latencies)[max(int(len(latencies) * 0.95) - 1, 0)], 2),
        "max_s": round(max(latencies), 2),
        "avg_in": round(statistics.mean(r["in_tokens"] for r in ok)),
        "avg_out": round(statistics.mean(r["out_tokens"] for r in ok)),
        "usd_per_call": round(cost, 6),
        "cny_per_call": round(cost * USD_TO_CNY, 6),
        "cny_per_10k": round(cost * USD_TO_CNY * 10_000, 1),
    }


async def main():
    if not API_KEY:
        raise SystemExit("BENCH_API_KEY is empty; export a gateway key first.")

    mt_provider = build_translation_provider(settings)
    semaphore = asyncio.Semaphore(CONCURRENCY)
    out: dict = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "polish": {}, "terms": {}}

    async with httpx.AsyncClient(timeout=90) as client:
        # Default reasoning settings, as production would call them.
        tasks = {}
        for model in MODELS:
            tasks[("polish", model)] = run_polish(client, model, None, mt_provider, semaphore)
            tasks[("terms", model)] = run_terms(client, model, None, semaphore)
        # Reasoning off is worth measuring: it changes latency a lot.
        for model in MODELS:
            tasks[("polish-none", model)] = run_polish(client, model, "none", mt_provider, semaphore)

        results = {key: await value for key, value in tasks.items()}

    for (scenario, model), rows in results.items():
        bucket = scenario.replace("-none", "")
        label = model + (" (reasoning=none)" if scenario.endswith("-none") else "")
        out["polish" if bucket == "polish" else "terms"].setdefault(label, {})
        out["polish" if bucket == "polish" else "terms"][label] = {
            "summary": summarize(rows, model),
            "rows": rows,
        }

    target = Path(__file__).resolve().parents[1] / "eval" / "model_bench.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    for section in ("polish", "terms"):
        print(f"== {section} ==")
        for label, payload in out[section].items():
            print(label, json.dumps(payload["summary"], ensure_ascii=False))
    print("written", target)


asyncio.run(main())

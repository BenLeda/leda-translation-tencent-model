"""Run the same eval set through several translation pipelines and score them.

Arms:
  aliyun_plain    Aliyun MT, no term locking, no polish. Baseline.
  aliyun_locked   Aliyun MT with placeholder term locking and entity protection.
  aliyun_polish   aliyun_locked plus tone polish (zh -> en/es only).
  tencent_single  Tencent Hy-MT, translation and tone in one prompt.

Usage (from wig-translation-api/):
    ./.venv/Scripts/python.exe scripts/cross_eval.py --arms aliyun_plain,aliyun_locked
    TENCENT_API_KEY=... TENCENT_MODEL=... ./.venv/Scripts/python.exe scripts/cross_eval.py --arms tencent_single
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import statistics
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.config import settings
from app.glossary_service import GlossaryService
from app.llm_client import OpenAICompatibleChatClient
from app.polish_agent import PolishAgent
from app.protected_entities import load_protected_names
from app.text_protector import (
    entity_present,
    primary_variant,
    protect_pipeline,
    protect_text,
)
from app.translation_provider import ProviderTranslationRequest, build_translation_provider


ROOT = Path(__file__).resolve().parents[1]
EVAL_PATH = ROOT / "eval" / "eval_set.json"

# Aliyun general MT: 58 CNY per million characters.
ALIYUN_CNY_PER_CHAR = 58 / 1_000_000
# Tencent Hy-MT via TokenHub, CNY per million tokens.
TENCENT_PRICE = (0.5, 2.0)
USD_TO_CNY = 7.15
MODEL_PRICE = {
    "openai/gpt-5.4-mini": (7.5e-7, 4.5e-6),
    "openai/gpt-6-luna": (1e-7, 5e-7),
}

CONCURRENCY = 3


def load_cases(path: Path | None = None) -> list[dict]:
    data = json.loads((path or EVAL_PATH).read_text(encoding="utf-8"))
    return data if isinstance(data, list) else data.get("cases", [])


def detect_lang(text: str) -> str:
    if re.search(r"[\u4e00-\u9fff]", text):
        return "zh"
    return "latin"


@dataclass
class Outcome:
    text: str
    latency: float
    tokens_in: int = 0
    tokens_out: int = 0
    chars: int = 0
    polished: bool = False
    polish_latency: float = 0.0


class Locking:
    """Our production term pipeline, minus the translate step."""

    def __init__(self, glossary: GlossaryService, names: list[str], enabled: bool):
        self.glossary = glossary
        self.names = names
        self.enabled = enabled

    def prepare(self, text: str, source: str, target: str):
        terms = self.glossary.find_terms(text, source, target)
        if not self.enabled:
            return protect_text(text), terms
        protected, locked, remaining = protect_pipeline(text, self.names, terms)
        return protected, locked + remaining


async def run_aliyun(text, source, target, locking: Locking, provider):
    protected, terms = locking.prepare(text, source, target)
    started = time.perf_counter()
    out = await provider.translate(
        ProviderTranslationRequest(
            protected.text, source, target, [], protected.placeholders
        )
    )
    elapsed = time.perf_counter() - started
    restored, missing = protected.restore(out)
    if missing:
        # 线上逻辑：占位符被引擎吞掉就用原文重译一次，别把 [T0] 留给客户。
        # 评测必须复用这条兜底，否则会低估线上结果、高估漏洞。
        started = time.perf_counter()
        raw = await provider.translate(
            ProviderTranslationRequest(text, source, target, [], [])
        )
        restored = raw
        elapsed += time.perf_counter() - started
    return Outcome(restored, elapsed, chars=len(text)), terms


TENCENT_PROMPT = (
    "Translate the message for a wig and hair-product export business into {target}.\n"
    "Tone baseline: {tone}.\n"
    "Rules: keep every number, size, SKU, price and placeholder exactly as written; "
    "use the approved industry terms; do not add information the source does not contain; "
    "return only the translation."
)


async def run_tencent(client, model, text, source, target, tone, locking: Locking):
    protected, terms = locking.prepare(text, source, target)
    glossary = "\n".join(f"- {t['source']} => {t['translation']}" for t in terms[:20])
    prompt = TENCENT_PROMPT.format(target=target, tone=tone or "neutral-business")
    if glossary:
        prompt += "\nApproved terms:\n" + glossary
    started = time.perf_counter()
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": protected.text},
        ],
    }
    response = await client.post(
        f"{os.environ['TENCENT_BASE_URL'].rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {os.environ['TENCENT_API_KEY']}"},
        json=payload,
        timeout=60,
    )
    response.raise_for_status()
    data = response.json()
    elapsed = time.perf_counter() - started
    raw = (data["choices"][0]["message"].get("content") or "").strip()
    restored, _ = protected.restore(raw)
    usage = data.get("usage", {})
    return Outcome(
        restored,
        elapsed,
        usage.get("prompt_tokens", 0),
        usage.get("completion_tokens", 0),
        len(text),
    )


def score(case: dict, out: Outcome) -> dict:
    text = out.text
    # 译文的术语大小写由句首位置决定（hairline / Hairline），评术语时不该算错。
    haystack = text.casefold()
    # entity_present tolerates harmless reformatting (25x18 vs 25 × 18) while
    # still catching a dropped number, matching what the service enforces.
    missing_entities = [
        e for e in case.get("must_keep", []) if not entity_present(e, text)
    ]
    missing_terms = [
        t
        for t in case.get("expected_terms", [])
        if primary_variant(t.get("translation") or "").casefold() not in haystack
    ]
    target = case["target_language"]
    want_zh = target.startswith("zh")
    got_cjk = detect_lang(text) == "zh"
    return {
        "entity_ok": not missing_entities,
        "missing_entities": missing_entities,
        "terms_total": len(case.get("expected_terms", [])),
        "terms_hit": len(case.get("expected_terms", [])) - len(missing_terms),
        "missing_terms": [t["source"] for t in missing_terms],
        "language_ok": got_cjk == want_zh,
        "length_ratio": round(len(text) / max(len(case["text"]), 1), 2),
        "empty": not text,
    }


def summarize(rows: list[dict], cost_fn) -> dict:
    ok = [r for r in rows if not r.get("error")]
    if not ok:
        return {"n": 0, "errors": len(rows)}
    lat = [r["latency"] for r in ok]
    terms_total = sum(r["terms_total"] for r in ok)
    terms_hit = sum(r["terms_hit"] for r in ok)
    return {
        "n": len(ok),
        "errors": len(rows) - len(ok),
        "entity_ok_rate": round(sum(1 for r in ok if r["entity_ok"]) / len(ok), 3),
        "term_accuracy": round(terms_hit / terms_total, 3) if terms_total else None,
        "terms_total": terms_total,
        "language_ok_rate": round(sum(1 for r in ok if r["language_ok"]) / len(ok), 3),
        "p50_s": round(statistics.median(lat), 2),
        "p95_s": round(sorted(lat)[max(int(len(lat) * 0.95) - 1, 0)], 2),
        "polished_rate": round(sum(1 for r in ok if r.get("polished")) / len(ok), 3),
        "cny_per_1k": round(sum(cost_fn(r) for r in ok) / len(ok) * 1000, 2),
    }


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--arms", default="aliyun_plain,aliyun_locked")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument(
        "--cases", default="", help="换一份用例文件，默认 eval/eval_set.json"
    )
    args = parser.parse_args()

    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    cases = load_cases(Path(args.cases) if args.cases else None)
    if args.limit:
        cases = cases[: args.limit]

    glossary = GlossaryService(settings.glossary_path)
    names = load_protected_names(settings.protected_entities_path)
    provider = build_translation_provider(settings)
    semaphore = asyncio.Semaphore(CONCURRENCY)

    polish_client = None
    if os.getenv("BENCH_API_KEY"):
        polish_client = OpenAICompatibleChatClient(
            api_url=os.getenv("BENCH_BASE_URL", "https://router.requesty.ai/v1"),
            api_key=os.getenv("BENCH_API_KEY", ""),
            model=os.getenv("POLISH_MODEL", "openai/gpt-6-luna"),
            timeout_seconds=3.5,
            error_prefix="bench",
            reasoning_effort="none",
        )
    polisher = PolishAgent(
        polish_client,
        enabled=polish_client is not None,
        timeout_seconds=3.5,
        max_chars=400,
        max_growth=1.6,
    )

    tencent_ready = bool(os.getenv("TENCENT_API_KEY") and os.getenv("TENCENT_BASE_URL"))
    tencent_model = os.getenv("TENCENT_MODEL", "")

    results: dict[str, dict] = {}
    async with httpx.AsyncClient(timeout=60) as http:
        for arm in arms:
            if arm == "tencent_single" and not (tencent_ready and tencent_model):
                results[arm] = {"skipped": "TENCENT_API_KEY / TENCENT_BASE_URL / TENCENT_MODEL 未配置"}
                continue
            locking = Locking(glossary, names, enabled=arm != "aliyun_plain")
            rows = []
            for case in cases:
                async with semaphore:
                    try:
                        if arm == "tencent_single":
                            out = await run_tencent(
                                http, tencent_model, case["text"],
                                case["source_language"], case["target_language"],
                                case.get("tone"), locking,
                            )
                        else:
                            out, arm_terms = await run_aliyun(
                                case["text"], case["source_language"],
                                case["target_language"], locking, provider,
                            )
                            if arm == "aliyun_polish":
                                polish_started = time.perf_counter()
                                polished = await polisher.polish(
                                    source_text=case["text"],
                                    translated_text=out.text,
                                    source_language=case["source_language"],
                                    target_language=case["target_language"],
                                    tone=case.get("tone") or "neutral-business",
                                    glossary_terms=arm_terms,
                                )
                                # 端到端延迟必须含润色，否则润色看起来是免费的。
                                out.polish_latency = time.perf_counter() - polish_started
                                out.latency += out.polish_latency
                                out.polished = polished.applied
                                if polished.applied:
                                    out.text = polished.text
                    except Exception as exc:  # noqa: BLE001
                        rows.append({"id": case["id"], "error": f"{type(exc).__name__}: {exc}"[:200]})
                        continue
                # source 是原文、output 是译文；早期版本把译文写在 text 里，读结果时容易搞反。
                rows.append({"id": case["id"], "scene": case["scene"],
                             "source": case["text"], "output": out.text,
                             "latency": out.latency, "chars": out.chars,
                             "tokens_in": out.tokens_in, "tokens_out": out.tokens_out,
                             "polished": out.polished,
                             **score(case, out)})

            if arm.startswith("aliyun"):
                cost_fn = lambda r: r["chars"] * ALIYUN_CNY_PER_CHAR  # noqa: E731
            else:
                cost_fn = lambda r: (  # noqa: E731
                    r["tokens_in"] * TENCENT_PRICE[0] + r["tokens_out"] * TENCENT_PRICE[1]
                ) / 1_000_000
            results[arm] = {"summary": summarize(rows, cost_fn), "rows": rows}
            print(arm, json.dumps(results[arm]["summary"], ensure_ascii=False))

    target = ROOT / "eval" / f"cross_eval_{time.strftime('%Y%m%d_%H%M')}.json"
    target.write_text(json.dumps({"arms": results, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S")},
                                ensure_ascii=False, indent=2), encoding="utf-8")
    print("written", target)


asyncio.run(main())

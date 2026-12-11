"""Build the regression set for the wig translation agent.

Real customer messages come from the b2bcs export kept outside the repo
(``.local/messages.jsonl``). Only the derived evaluation cases are committed.

Run from the project root:

    ./.venv/Scripts/python.exe scripts/build_eval_set.py
"""
from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.glossary_service import GlossaryService  # noqa: E402
from app.language_detector import LanguageDetector  # noqa: E402
from app.text_protector import protect_text  # noqa: E402


SOURCE_MESSAGES = [
    ROOT.parent / ".local" / "messages.jsonl",
    # 后续增量拉的会话放这里，存在才读。
    ROOT.parent / ".local" / "messages_extra.jsonl",
]
GLOSSARY_PATH = ROOT / "resources" / "cleaned" / "glossary.json"
OUTPUT_PATH = ROOT / "eval" / "eval_set.json"

# Deterministic build: same input always produces the same set.
RANDOM_SEED = 20261211

MIN_CHARS = 40
MAX_CHARS = 700

# 评测集会进仓库，真实会话里的客户联系方式必须先脱敏。
EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
LONG_ID_PATTERN = re.compile(r"(?<!\d)\d{11,}(?!\d)")
PHONE_PATTERN = re.compile(r"(?<![\d.+/-])\+?\d[\d\s().-]{7,}\d(?![\d.])")


def _mask_phone(match: re.Match[str]) -> str:
    digits = sum(ch.isdigit() for ch in match.group(0))
    # 日期 2026-12-11、尺寸 20 x 25 这类短数字串不动，只遮真正的电话号码。
    return "<phone>" if digits >= 9 else match.group(0)


def redact(text: str) -> str:
    text = EMAIL_PATTERN.sub("<email>", text)
    text = LONG_ID_PATTERN.sub("<order-id>", text)
    return PHONE_PATTERN.sub(_mask_phone, text)

# Quotas per scene. Maintenance is tiny in the source data (6 usable
# conversations) so it is taken in full; the synthetic block below tops it up.
QUOTAS = {
    "sales": 50,
    "expansion": 34,
    "maintenance": 12,
    "other": 34,
}

LONG_CASE_LIMIT = 3

# Spanish is roughly a fifth of inbound traffic, but it is the direction the
# glossary is thinnest on, so the set over-samples it slightly.
SPANISH_SHARE = 0.30

MAINTENANCE_SIGNALS = [
    "tracking",
    "last order",
    "not received",
    "never received",
    "refund",
    "return",
    "exchange",
    "broken",
    "damaged",
    "defective",
    "shedding",
    "tangled",
    "peeling",
    "frayed",
    "repair",
    "complaint",
    "wrong item",
    "missing",
    "problema",
    "devoluci",
    "reembolso",
    "dañado",
    "queja",
    "reclamo",
    "roto",
]

EXPANSION_SIGNALS = [
    "wholesale",
    "wholesaler",
    "distributor",
    "distribuidor",
    "mayorista",
    "reseller",
    "dealer",
    "reventa",
    "private label",
    "oem",
    "custom logo",
    "moq",
    "bulk",
    "business license",
    "tiktok",
    "creator",
    "influencer",
    "gifted",
    "collaboration",
    "partnership",
    "showcase",
    "affiliate",
    "commission",
    "colaboraci",
    "socio",
    "al por mayor",
]

SALES_SIGNALS = [
    "size",
    "price",
    "quote",
    "how much",
    "inch",
    "density",
    "color",
    "stock",
    "available",
    "sample",
    "catalog",
    "precio",
    "cuánto",
    "cuanto",
    "talla",
    "muestra",
    "catálog",
    "catalog",
]

# Words that show up in almost every message. Matching them proves nothing
# about terminology, so they are not recorded as expected terms.
GENERIC_TERMS = {
    "hair",
    "price",
    "color",
    "size",
    "stock",
    "order",
    "sample",
    "standard",
    "natural",
    "available",
    "inch",
    "length",
    "quality",
    "brand",
    "product",
    "products",
    "experience",
    "user",
    "professional",
    "factory",
    "manufacturer",
    "specialist",
    "center",
    "styling",
    "expectations",
    "cost",
    "application",
    "care",
}

# 语言检测器只认 en / es / zh，法语、意大利语、葡萄牙语会被判成 es。
# 这些标记词足够把它们挑出来。
NON_TARGET_MARKERS = {
    "fr": ("bonjour", "merci", "je ", "vous", "nous", "votre", "suis", " avec ", " c'est ", " pour "),
    "it": ("buongiorno", "ho visto", "calotta", "sono ", "anche ", "grazie", "per favore"),
    "pt": ("obrigad", "você", "voce ", "não ", "nao ", "também", "tambem", "olá "),
}

# 同一场景里最多保留几条“同一个术语打头”的样本，避免一堆只问 precio 的重复。
MAX_PER_TERM_SIGNATURE = 3


SCENE_TONE = {
    "maintenance": "apologetic",
    "expansion": "neutral-business",
    "sales": "direct",
    "other": "direct",
}


# 手写的中文用例。真实语料里没有中文原文，客服是直接用英文/西语写的，
# 所以中文出发的方向只能靠合成数据，语气按真实客服的说法写。
SYNTHETIC_CASES = [
    (
        "这款13x4的蕾丝前网我们有现货，今天下单今天可以发出。",
        "en",
        "sales",
        "direct",
        "报价+尺寸，验证 13x4 与蕾丝前网",
    ),
    (
        "抱歉，这批货的发网偏紧，我们可以给你补发两顶，你看行吗？",
        "en",
        "maintenance",
        "apologetic",
        "投诉补发，验证致歉语气与 cap/顶",
    ),
    (
        "您好，我们是Newtimes Hair，请问您是批发商还是个人客户？",
        "es",
        "other",
        "neutral-business",
        "开场判断身份，验证品牌不翻译",
    ),
    (
        "我们只做批发，主要供货给专业沙龙和专卖店，暂时不零售。",
        "es",
        "expansion",
        "neutral-business",
        "拒零售话术，西语常见固定回复",
    ),
    (
        "批发账号已经给您开通了，登录官网就能看到批发价。",
        "en",
        "expansion",
        "neutral-business",
        "开通账号流程",
    ),
    (
        "您的订单我们已经查到了，物流显示明天派送。",
        "es",
        "maintenance",
        "neutral-business",
        "查单进度回复",
    ),
    (
        "起订量是每款20顶，可以混色混长。",
        "es",
        "expansion",
        "neutral-business",
        "起订量，验证 unit→顶",
    ),
    (
        "整头递针工艺，发际线很自然，可以随意分缝。",
        "en",
        "sales",
        "direct",
        "工艺卖点，验证递针等术语",
    ),
    (
        "很抱歉给您带来困扰，我们核实后会全额退款。",
        "en",
        "maintenance",
        "apologetic",
        "退款承诺，验证不得新增承诺",
    ),
    (
        "样品可以寄，运费需要您承担，确认合作后从大货款里扣。",
        "en",
        "expansion",
        "neutral-business",
        "寄样政策，达人/批发高频",
    ),
    (
        "这款是真人发，130%密度，22英寸，自然黑。",
        "es",
        "sales",
        "direct",
        "规格四件套，数字必须原样保留",
    ),
    (
        "您方便提供一下下单邮箱和订单号吗？我们帮您查。",
        "en",
        "maintenance",
        "neutral-business",
        "核验身份话术",
    ),
    (
        "补发已经安排，单号稍后发您。",
        "es",
        "maintenance",
        "neutral-business",
        "短句售后通知",
    ),
    (
        "达人的话我们提供免费寄样，需要看下您的账号数据和内容计划。",
        "en",
        "expansion",
        "neutral-business",
        "达人合作，拓展侧常被漏判",
    ),
    (
        "这批货是手工钩织的，网底是HD蕾丝，透气不闷。",
        "es",
        "sales",
        "direct",
        "网底材质卖点",
    ),
]


def classify_scene(text: str) -> str:
    lowered = text.lower()
    maintenance = sum(signal in lowered for signal in MAINTENANCE_SIGNALS)
    expansion = sum(signal in lowered for signal in EXPANSION_SIGNALS)
    sales = sum(signal in lowered for signal in SALES_SIGNALS)

    if maintenance >= 2:
        return "maintenance"
    if expansion >= 2:
        return "expansion"
    if sales >= 1:
        return "sales"
    return "other"


def scene_evidence(text: str) -> list[str]:
    """Signals that fired, so each case can explain its own label."""
    lowered = text.lower()
    hits = [
        signal
        for signal in (*MAINTENANCE_SIGNALS, *EXPANSION_SIGNALS, *SALES_SIGNALS)
        if signal in lowered
    ]
    return hits[:4]


def other_language(text: str) -> str | None:
    """Catch French/Italian/Portuguese, which the detector folds into Spanish."""
    padded = f" {text.lower()} "
    scores = {
        language: sum(1 for marker in markers if marker in padded)
        for language, markers in NON_TARGET_MARKERS.items()
    }
    best = max(scores, key=scores.get)
    return best if scores[best] >= 2 else None


def normalise_for_match(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def unprotected_numbers(text: str, entities: list[str]) -> list[str]:
    """Numbers the protector missed.

    `(?<!\\w)` counts CJK characters as word characters, so a number glued to
    Chinese text ("这款13x4", "20顶", "22英寸") never matches the pattern and
    never becomes a placeholder. Recorded per case so the gap stays visible
    without changing what must_keep means.
    """
    covered = " ".join(entities)
    missing: list[str] = []
    for match in re.finditer(r"\d+(?:[.,]\d+)*", text):
        token = match.group(0)
        if token not in covered and token not in missing:
            missing.append(token)
    return missing


def meaningful_terms(terms: list[dict]) -> list[dict]:
    kept: list[dict] = []
    for term in terms:
        source = (term.get("source") or "").strip()
        if len(source) < 3:
            continue
        if source.lower() in GENERIC_TERMS:
            continue
        translation = term["translation"]
        variants = [part.strip() for part in translation.split(" / ") if part.strip()]
        kept.append(
            {
                "source": term["source"],
                "translation": translation,
                # 词库有多个可选译法；评分时命中任意一个都算对。
                "variants": variants or [translation],
            }
        )
    return kept


def dedupe(values: list[str]) -> list[str]:
    kept: list[str] = []
    for value in values:
        if value not in kept:
            kept.append(value)
    return kept


def load_real_cases(glossary: GlossaryService, detector: LanguageDetector) -> tuple[list[dict], dict]:
    raw = []
    for path in SOURCE_MESSAGES:
        if not path.exists():
            continue
        raw.extend(
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    inbound = [item for item in raw if item.get("direction") == "in"]

    # 客户经常把客服发过的话原样贴回来。这种句子测不出翻译能力，去掉。
    outbound_bodies = {
        normalise_for_match(item.get("body") or "")
        for item in raw
        if item.get("direction") == "out"
    }

    seen: set[str] = set()
    candidates: list[dict] = []
    dropped = Counter()
    for item in inbound:
        text = redact((item.get("body") or "").strip())
        if len(text) < MIN_CHARS:
            dropped["too_short"] += 1
            continue
        if not re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", text):
            dropped["no_latin_letters"] += 1
            continue
        if text in seen:
            dropped["duplicate"] += 1
            continue
        seen.add(text)
        if normalise_for_match(text) in outbound_bodies:
            dropped["quoted_agent_text"] += 1
            continue
        language = detector.detect(text).language
        if language not in ("en", "es"):
            dropped[f"language_{language}"] += 1
            continue
        if language == "es":
            foreign = other_language(text)
            if foreign:
                dropped[f"language_{foreign}"] += 1
                continue
        candidates.append(
            {
                "text": text,
                "source_language": language,
                "scene": classify_scene(text),
                "evidence": scene_evidence(text),
                "terms": meaningful_terms(glossary.find_terms(text, language, "zh-CN")),
                "entities": dedupe(list(protect_text(text).tokens.values())),
                "conversation_id": item.get("conversation_id"),
                "created_at": item.get("created_at"),
            }
        )

    rng = random.Random(RANDOM_SEED)
    selected: list[dict] = []
    for scene, quota in QUOTAS.items():
        pool = [case for case in candidates if case["scene"] == scene and len(case["text"]) <= MAX_CHARS]
        spanish = [case for case in pool if case["source_language"] == "es"]
        english = [case for case in pool if case["source_language"] == "en"]

        spanish_target = min(len(spanish), max(1, round(quota * SPANISH_SHARE)))
        selected.extend(_pick(english, quota - spanish_target, rng))
        selected.extend(_pick(spanish, spanish_target, rng))

    selected = _dedupe_by_term_signature(selected)

    # A few long messages on purpose: chunking and length guards only break
    # once the input is long.
    long_pool = [
        case
        for case in candidates
        if len(case["text"]) > MAX_CHARS and case["entities"]
    ]
    long_pool.sort(key=lambda case: case["text"])
    for case in long_pool[:LONG_CASE_LIMIT]:
        case = dict(case)
        case["scene"] = classify_scene(case["text"])
        case["long"] = True
        selected.append(case)

    return selected, {
        "inbound_total": len(inbound),
        "candidates": len(candidates),
        "dropped": dict(dropped),
    }


def _pick(pool: list[dict], count: int, rng: random.Random) -> list[dict]:
    """Take up to ``count`` cases, preferring ones that carry a term or entity."""
    if count <= 0 or not pool:
        return []
    rng.shuffle(pool)
    # Stable sort keeps the shuffled order inside each priority tier.
    ordered = sorted(pool, key=lambda case: (not case["terms"], not case["entities"]))
    return ordered[:count]


def _dedupe_by_term_signature(cases: list[dict]) -> list[dict]:
    """Keep the set from filling up with near-identical 'precio' questions."""
    counts: Counter = Counter()
    kept: list[dict] = []
    for case in cases:
        if not case["terms"]:
            kept.append(case)
            continue
        key = (case["scene"], case["source_language"], case["terms"][0]["source"].lower())
        if counts[key] >= MAX_PER_TERM_SIGNATURE:
            continue
        counts[key] += 1
        kept.append(case)
    return kept


def build_cases(real_cases: list[dict], glossary: GlossaryService) -> list[dict]:
    cases: list[dict] = []

    for case in real_cases:
        notes = []
        if case.get("evidence"):
            notes.append("场景信号：" + "、".join(case["evidence"]))
        if case["terms"]:
            notes.append("命中术语：" + "、".join(term["source"] for term in case["terms"][:4]))
        if case["entities"]:
            notes.append("含实体：" + "、".join(case["entities"][:4]))
        if not notes:
            notes.append("纯自然语句，无术语与实体")
        if case.get("long"):
            notes.append("超长文本，用于切片与长度守卫")
        cases.append(
            {
                "id": "",
                "origin": "real",
                "scene": case["scene"],
                "tone": SCENE_TONE[case["scene"]],
                "source_language": case["source_language"],
                "target_language": "zh-CN",
                "text": case["text"],
                "expected_terms": case["terms"],
                "must_keep": case["entities"],
                "notes": "；".join(notes),
            }
        )

    for text, target, scene, tone, note in SYNTHETIC_CASES:
        terms = meaningful_terms(glossary.find_terms(text, "zh-CN", target))
        entities = dedupe(list(protect_text(text).tokens.values()))
        missing_numbers = unprotected_numbers(text, entities)
        if missing_numbers:
            note = (
                note
                + "；⚠️ 中文语境下的数字未被占位符保护（产品缺陷，待修）："
                + "、".join(missing_numbers)
            )
        cases.append(
            {
                "id": "",
                "origin": "synthetic",
                "scene": scene,
                "tone": tone,
                "source_language": "zh-CN",
                "target_language": target,
                "text": text,
                "expected_terms": terms,
                "must_keep": entities,
                "notes": note,
            }
        )

    # Real cases first, synthetic last, but ids are assigned over the final
    # order so the file is easy to read and stable across rebuilds.
    for index, case in enumerate(cases, start=1):
        case["id"] = f"ev-{index:04d}"
    return cases


def summarize(cases: list[dict], source_stats: dict) -> dict:
    return {
        "total": len(cases),
        "origin": dict(Counter(case["origin"] for case in cases)),
        "scene": dict(Counter(case["scene"] for case in cases)),
        "source_language": dict(Counter(case["source_language"] for case in cases)),
        "target_language": dict(Counter(case["target_language"] for case in cases)),
        "with_terms": sum(1 for case in cases if case["expected_terms"]),
        "with_entities": sum(1 for case in cases if case["must_keep"]),
        "source": source_stats,
    }


def main() -> None:
    if not any(path.exists() for path in SOURCE_MESSAGES):
        raise SystemExit(
            "找不到原始会话：\n  " + "\n  ".join(str(p) for p in SOURCE_MESSAGES) + "\n"
            "这个文件含客户原文，不入库，需要先从 b2bcs 导出。"
        )

    glossary = GlossaryService(GLOSSARY_PATH)
    detector = LanguageDetector()
    real_cases, source_stats = load_real_cases(glossary, detector)
    cases = build_cases(real_cases, glossary)
    stats = summarize(cases, source_stats)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": 1, "seed": RANDOM_SEED, "stats": stats, "cases": cases}
    OUTPUT_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(f"wrote {OUTPUT_PATH}")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

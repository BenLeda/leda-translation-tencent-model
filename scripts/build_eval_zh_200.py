"""生成 200 条中文客服话术评测集（中文 -> 英 / 西 / 德）。

真实的中文原文还没有：现在各语种销售各写各的语言，历史对话里捞不到中文。
所以先用模板拼——术语全部取自词库真值，场景和规格按业务真实情况写。

生成是确定的：同一个词库、同一个种子，两次跑出来的文件一样。

    python scripts/build_eval_zh_200.py
"""
from __future__ import annotations

import json
import random
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
GLOSSARY = ROOT / "resources" / "cleaned" / "glossary.json"
OUT = ROOT / "eval" / "eval_zh_200.json"
SEED = 20261213

# 只取真正按顶卖的东西：形容词、工艺、配件、安装方式塞进「这款……」里读不通。
NOUN_CATEGORIES = (
    "基底类型",
    "主要产品类型",
    "原材料",
    "头发颜色",
    "头发类型",
    "产品类型",
    "颜色与纹理",
)

# 这些词尾多半是描述性词（伦理采购的、全头用量、透气性），塞进「这款……」里读不通；
# 环、线这类是部件或颜色工具，也不是按顶卖的货。
BAD_SUFFIXES = ("的", "量", "率", "度", "性", "力", "环", "线", "型", "感")

TARGETS = ("en", "es", "de")
SCENES = ("sales", "maintenance", "expansion", "other")

TEMPLATES: dict[str, list[str]] = {
    "sales": [
        "这款{term}我们现在有现货，单价${price}，满{n}顶可以走批发价。",
        "{term}的起订量是每款{n}顶，混色混长度都可以做，交期{days}天。",
        "这批{term}要{days}天出货，运费另外算，走空运还是海运您定。",
        "{term}现在只剩{n}顶库存，其他颜色要等{days}天。",
        "给您报个价：{term}{n}顶以内单价${price}，{n2}顶以上${price2}。",
        "这款{term}用的是{term2}，手感比上一批更自然。",
        "{term}可以做定制，长度和颜色都能改，加价${price}。",
        "样品已经寄出，是{term}，单号稍后发您。",
        "{term}的批发价是${price}一顶，{n}顶起订。",
        "这个月{term}有活动，{n}顶以上打{pct}%折扣。",
        "您上次问的{term}到货了，需要给您留{n}顶吗？",
    ],
    "maintenance": [
        "抱歉，您反馈的{term}确实有问题，我们安排补发{n}顶。",
        "关于{term}的色差，我们核对过批次，可以给您换一批。",
        "{term}掉发的问题已经反馈工厂，会给您补偿${price}。",
        "这批{term}的发网偏紧，建议先用护理液软化一下。",
        "您说的{term}破损，麻烦拍张照片，我们走售后流程。",
        "退款已经提交，{days}个工作日内到账，抱歉给您添麻烦。",
        "上次补发的{term}收到了吗？还有问题随时告诉我。",
        "{term}的接缝处开线，是我们工艺问题，免费返修。",
        "理解您的着急，{term}今天安排优先处理。",
        "订单号{order}的{term}我们查到了，确实少发{n}顶。",
        "抱歉让您等这么久，{term}的回复我们下午一定给您。",
    ],
    "expansion": [
        "我们是做{term}的工厂，支持定制，可以先寄样品。",
        "{term}我们出口{n}个国家，可以给您发一份报价单。",
        "第一次合作可以小批量试单，{term}{n}顶起。",
        "您那边{term}的市场价大概多少？我们可以按量给价。",
        "我们主做{term}，也做配套的{term2}。",
        "如果做代理，{term}可以给您区域保护价。",
        "加个微信方便沟通，{term}的细节我发图片给您。",
        "{term}的样品费可以退，下单后从货款里扣。",
        "您主要做线上还是门店？{term}的款式我按渠道推荐。",
        "我们工厂在青岛，{term}月产能{n}顶。",
        "可以先看看我们的{term}目录，有喜欢的我寄实物。",
    ],
    "other": [
        "包裹已经清关，预计{days}天派送到您手上。",
        "{term}的付款方式支持电汇和信用卡，定金{pct}%。",
        "您的{term}订单已经安排生产，进度我每周同步。",
        "尺码按头围选，{term}这款偏大，建议选小一号。",
        "{term}的洗护说明我发您，用凉水手洗，别拧干。",
        "地址有变动吗？{term}明天出库。",
        "发票和装箱单会随{term}一起寄出。",
        "这批{term}的缸号是{code}，同缸号颜色一致。",
        "您要的{term}图片我整理好了，稍后发邮件。",
        "物流显示{term}的包裹在转运中心，明天更新。",
        "月底前下单的{term}都可以赶上{date}的船期。",
    ],
}

PRICES = (59, 79, 89, 99, 129, 159, 189, 219, 259)
QUANTITIES = (10, 20, 30, 50, 100, 200)
DAYS = (7, 10, 15, 20, 25, 30)
PERCENTS = (5, 10, 15, 20)
CODES = ("A-17", "B-08", "C-23", "D-31")
DATES = ("12月28日", "1月5日", "1月12日")

TONE_BY_SCENE = {
    "sales": "direct",
    "maintenance": "apologetic",
    "expansion": "neutral-business",
    "other": "neutral-business",
}


def _usable_terms(entries: list[dict]) -> list[dict]:
    pool: list[dict] = []
    for entry in entries:
        if entry.get("status") != "ready":
            continue
        variants = entry.get("variants") or []
        category = str(variants[0].get("category") or "") if variants else ""
        if not any(key in category for key in NOUN_CATEGORIES):
            continue
        term = str(entry.get("zh-CN") or "").strip()
        if not term or "/" in term or re.search(r"[0-9A-Za-z]", term):
            continue
        if not (2 <= len(term) <= 8):
            continue
        if term.endswith(BAD_SUFFIXES):
            continue
        if not all(str(entry.get(target) or "").strip() for target in TARGETS):
            continue
        pool.append(entry)
    return pool


def _pick(rng: random.Random, items, index: int):
    return items[index % len(items)]


def build() -> dict:
    rng = random.Random(SEED)
    entries = json.loads(GLOSSARY.read_text(encoding="utf-8"))
    pool = _usable_terms(entries)
    if len(pool) < 40:
        raise SystemExit(f"词库可用术语太少：{len(pool)}")
    rng.shuffle(pool)

    quotas = [(scene, count) for scene, count in (
        ("sales", 70), ("maintenance", 55), ("expansion", 45), ("other", 30)
    )]
    targets: list[str] = []
    for target, count in (("en", 70), ("es", 65), ("de", 65)):
        targets.extend([target] * count)
    rng.shuffle(targets)

    cases: list[dict] = []
    seen: set[str] = set()
    term_index = 0
    target_pool = targets[:]

    for scene, count in quotas:
        made = 0
        template_index = 0
        while made < count:
            template = TEMPLATES[scene][template_index % len(TEMPLATES[scene])]
            template_index += 1
            term = _pick(rng, pool, term_index)
            term_index += 1
            other_term = _pick(rng, pool, term_index + 37)
            price, price2 = rng.choice(PRICES), rng.choice(PRICES)
            quantity, quantity2 = rng.choice(QUANTITIES), rng.choice(QUANTITIES)
            values = {
                "term": str(term["zh-CN"]).strip(),
                "term2": str(other_term["zh-CN"]).strip(),
                "price": price,
                "price2": price2,
                "n": quantity,
                "n2": quantity2,
                "days": rng.choice(DAYS),
                "pct": rng.choice(PERCENTS),
                "code": rng.choice(CODES),
                "order": f"SO20261213-{rng.randint(1000, 9999)}",
                "date": rng.choice(DATES),
            }
            text = template.format(**values)
            if text in seen:
                continue
            seen.add(text)
            target = target_pool[(len(cases)) % len(target_pool)] if target_pool else "en"
            expected = []
            if "{term}" in template:
                expected.append(
                    {
                        "source": values["term"],
                        "translation": str(term[target]).strip(),
                        "variants": [str(term[target]).strip()],
                    }
                )
            if "{term2}" in template:
                expected.append(
                    {
                        "source": values["term2"],
                        "translation": str(other_term[target]).strip(),
                        "variants": [str(other_term[target]).strip()],
                    }
                )
            must_keep = sorted(
                {
                    token
                    for token in (
                        f"${price}" if "{price}" in template else "",
                        f"${price2}" if "{price2}" in template else "",
                        str(quantity) if "{n}" in template else "",
                        str(quantity2) if "{n2}" in template else "",
                        str(values["days"]) if "{days}" in template else "",
                        f"{values['pct']}%" if "{pct}" in template else "",
                        values["code"] if "{code}" in template else "",
                        values["order"] if "{order}" in template else "",
                    )
                    if token
                }
            )
            cases.append(
                {
                    "id": f"zh2-{len(cases) + 1:04d}",
                    "origin": "synthetic",
                    "scene": scene,
                    "tone": TONE_BY_SCENE[scene],
                    "source_language": "zh-CN",
                    "target_language": target,
                    "text": text,
                    "expected_terms": expected,
                    "must_keep": must_keep,
                    "notes": (
                        f"模板生成；术语 {values['term']}" if expected else "模板生成；无术语"
                    ),
                }
            )
            made += 1

    return {
        "version": 1,
        "note": "中文客服话术用例，模板生成，术语取自词库真值",
        "cases": cases,
    }


def main() -> None:
    payload = build()
    OUT.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    cases = payload["cases"]
    by_target: dict[str, int] = {}
    by_scene: dict[str, int] = {}
    terms = 0
    with_keep = 0
    for case in cases:
        by_target[case["target_language"]] = by_target.get(case["target_language"], 0) + 1
        by_scene[case["scene"]] = by_scene.get(case["scene"], 0) + 1
        terms += len(case["expected_terms"])
        with_keep += 1 if case["must_keep"] else 0
    print(f"写入 {OUT}：{len(cases)} 条")
    print("语种：", by_target)
    print("场景：", by_scene)
    print(f"术语 {terms} 条，带 must_keep 的 {with_keep} 条")


if __name__ == "__main__":
    main()

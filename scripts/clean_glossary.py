"""术语库清洗：去掉标记、修掉串进译文的中文、统一空格，并生成待确认清单。

数据是脚本拼出来的（markdown 表格 + 飞书表 + 模型补语种），每次重建都可能
把脏东西带回来，所以清洗单独成一步，重建完跑一遍即可：

    python scripts/clean_glossary.py          # 改写 glossary.json
    python scripts/clean_glossary.py --check  # 只报告，不改文件
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GLOSSARY = PROJECT_ROOT / "resources" / "cleaned" / "glossary.json"
REPORT = PROJECT_ROOT / "docs" / "glossary-review.md"
LANGUAGES = ("zh-CN", "en", "es", "de")

MARKER = re.compile(r"\s*\[(?:N|n|\d{1,3})\]")
SPACES = re.compile(r"\s{2,}")
SPACE_BEFORE_PUNCT = re.compile(r"\s+([,.;:!?])")
CJK = re.compile(r"[\u3400-\u9fff]")
PURE_ASCII_TERM = re.compile(r"^[A-Za-z][A-Za-z0-9 &'.-]*$")

# 明确的错值：只放能一句话说清为什么错的，拿不准的一律进待确认清单。
FIXED_VALUES = {
    ("内层发区", "es"): ("Capa内层", "Capa interna"),
    ("穿戴式假发", "de"): ("Wear-&-Go-Perücke", "Wear-and-Go-Perücke"),
}

# 西语里原样使用的借词，不用翻。
LOANWORDS = {
    "lace", "balayage", "closure", "frontal", "ombre", "keratin", "tutorial",
    "base", "color", "reversible", "standard", "body wave", "deep wave",
    "kinky curly", "ocean wave", "kosher wig", "freestyle", "welded",
    "v-looped", "monofilament", "micropoint", "implantation", "integration",
    "lowlight", "oxidation", "styling", "transformation", "design", "studio",
    "degradation", "feedback", "shampoo", "conditioner", "genius weft",
    "full lace", "360 lace", "off black", "salon-finish",
    "soft bond", "track safe", "great white",
    "hi leave-in", "hi-conditioner", "hi-peeling", "hi-protector",
    "hi-shampoo", "hi-sport", "hi-track safe", "hair inspira", "adam afro",
    "adam thin", "uts three", "uts two",
}

# 只给少数一眼就能定的，其余留给业务确认。
SUGGEST_ES = {
    "隐形结": "Nudo oculto",
    "德国网底": "Red alemana",
    "皮肤丝绸底": "Base de piel con seda",
}


def clean_value(value: str) -> str:
    text = MARKER.sub("", str(value or ""))
    text = text.replace("\u00a0", " ")
    text = SPACES.sub(" ", text)
    text = SPACE_BEFORE_PUNCT.sub(r"\1", text)
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r"\s+\)", ")", text)
    return text.strip(" /").strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="只报告，不写文件")
    args = parser.parse_args()

    entries = json.loads(GLOSSARY.read_text(encoding="utf-8"))
    changes: list[tuple[str, str, str, str]] = []

    for entry in entries:
        for language in LANGUAGES:
            before = str(entry.get(language) or "")
            after = clean_value(before)
            fixed = FIXED_VALUES.get((str(entry.get("zh-CN") or "").strip(), language))
            if fixed and before == fixed[0]:
                after = fixed[1]
            if after != before:
                changes.append((language, str(entry.get("zh-CN") or ""), before, after))
                if not args.check:
                    entry[language] = after
        for variant in entry.get("variants") or []:
            for language in LANGUAGES:
                before = str(variant.get(language) or "")
                after = clean_value(before)
                if after != before and not args.check:
                    variant[language] = after

    if changes:
        print(f"改动 {len(changes)} 处")
        for language, zh, before, after in changes[:200]:
            print(f"  [{language}] {zh}: {before!r} -> {after!r}")
    else:
        print("没有需要清洗的值")

    if not args.check:
        GLOSSARY.write_text(
            json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    write_report(entries)


def write_report(entries: list[dict]) -> None:
    lines = ["# 术语库待确认清单", ""]
    lines.append("由 scripts/clean_glossary.py 生成，改词库后重跑即可。")
    lines.append("")

    leaked = [
        (entry, language)
        for entry in entries
        for language in ("en", "es", "de")
        if CJK.search(str(entry.get(language) or ""))
    ]
    lines.append(f"## 一、译文里还是中文（{len(leaked)} 条）")
    lines.append("")
    if leaked:
        lines.append("| 中文 | 语种 | 当前值 |")
        lines.append("| --- | --- | --- |")
        for entry, language in leaked:
            lines.append(f"| {entry.get('zh-CN')} | {language} | {entry.get(language)} |")
    else:
        lines.append("无。")
    lines.append("")

    english_es = [
        entry
        for entry in entries
        if PURE_ASCII_TERM.match(str(entry.get("es") or ""))
        and str(entry.get("es") or "").casefold() == str(entry.get("en") or "").casefold()
        and str(entry.get("es") or "").casefold() not in LOANWORDS
    ]
    lines.append(f"## 二、西语列和英语一模一样（{len(english_es)} 条）")
    lines.append("")
    lines.append("品牌名和行业借词（lace、balayage、closure 等）不用改，剩下的是漏翻。")
    lines.append("")
    if english_es:
        lines.append("| 中文 | 当前西语 | 建议 |")
        lines.append("| --- | --- | --- |")
        for entry in english_es:
            zh = str(entry.get("zh-CN"))
            lines.append(f"| {zh} | {entry.get('es')} | {SUGGEST_ES.get(zh, '待同事确认')} |")
    lines.append("")

    groups: dict[str, list[dict]] = {}
    for entry in entries:
        groups.setdefault(str(entry.get("zh-CN") or "").strip(), []).append(entry)
    clashing = {zh: items for zh, items in groups.items() if len(items) > 1}
    lines.append(f"## 三、同一个中文对应多条（{len(clashing)} 组）")
    lines.append("")
    lines.append("完全同名的条目取最后一条；带 / 的格子会拆成各自可锁的词，两边都会生效。")
    lines.append("含义不同的建议给次要条目加限定词，比如「打结（缠结）」，避免锁成错误的义项。")
    lines.append("")
    lines.append("| 中文 | 候选（英文 = 德语） | 完全同名时生效 |")
    lines.append("| --- | --- | --- |")
    for zh, items in clashing.items():
        options = "；".join(f"{item.get('en')} = {item.get('de')}" for item in items)
        lines.append(f"| {zh} | {options} | {items[-1].get('en')} |")
    lines.append("")

    lines.append("## 四、拆格子的边界")
    lines.append("")
    lines.append("「掉发 / 脱发」这种一格两个说法、但只有一个译文的，拆开后两个说法都能锁到同一个译文，没问题。")
    lines.append("英文也给了两个译文的格子（比如「化疗/医疗专用假发」），两边共用第一个译文：")
    lines.append("单说「化疗」会锁成 Oncology wig。这类格子建议在表格里拆成两行，各写自己的译法。")
    lines.append("")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"清单写入 {REPORT.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()

"""看一句话会被锁住哪些术语：python scripts/check_locks.py "客户说最近掉发很多" de

不带参数时跑一组固定样例，用来确认改词库后的实际效果。
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.glossary_service import GlossaryService  # noqa: E402


GLOSSARY = PROJECT_ROOT / "resources" / "cleaned" / "glossary.json"
SOURCE = "zh-CN"
SAMPLES = [
    "客户说最近掉发很严重",
    "脱发问题怎么解决",
    "这款是定制假发，起订量20顶",
    "网底很薄，戴着透气",
    "蕾丝前头有点翘",
    "头发老是打结",
    "内层发区需要修剪",
    "这个密度板我看不懂",
    "洗完以后光泽感不错",
    "抗真菌剂要另外买吗",
]


def main() -> None:
    glossary = GlossaryService(GLOSSARY)
    args = sys.argv[1:]
    if args:
        text = args[0]
        targets = args[1:] or ["en", "es", "de"]
        for target in targets:
            terms = glossary.find_terms(text, SOURCE, target)
            print(f"{text} -> {target}")
            for term in terms:
                print(f"  {term['source']} = {term['translation']}")
        return

    for text in SAMPLES:
        terms = glossary.find_terms(text, SOURCE, "de")
        joined = "；".join(f"{term['source']}={term['translation']}" for term in terms)
        print(f"{text}\n  {joined or '（没锁到词）'}")


if __name__ == "__main__":
    main()

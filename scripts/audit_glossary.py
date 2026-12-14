"""术语库体检：重复、脏字符、缺列、可疑值。只读，不改数据。"""

from __future__ import annotations

import collections
import json
import re
import sys
import unicodedata
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GLOSSARY = PROJECT_ROOT / "resources" / "cleaned" / "glossary.json"
LANGUAGES = ["zh-CN", "en", "es", "de"]
CJK = re.compile(r"[\u4e00-\u9fff]")
MARKER = re.compile(r"\[(?:N|n|\d+)\]")
SPACES = re.compile(r"\s{2,}")


def norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(re.sub(r"[^0-9a-z\u4e00-\u9fff]+", " ", value.casefold()).split())


def main() -> None:
    entries = json.loads(GLOSSARY.read_text(encoding="utf-8"))
    problems = 0

    print(f"总条数 {len(entries)}")
    for language in LANGUAGES:
        empty = [entry for entry in entries if not str(entry.get(language) or "").strip()]
        print(f"  {language} 空值 {len(empty)}")
        problems += len(empty)

    statuses = collections.Counter(entry.get("status") for entry in entries)
    print(f"状态 {dict(statuses)}")

    print("\n[1] 脏字符")
    for language in LANGUAGES:
        for entry in entries:
            value = str(entry.get(language) or "")
            if MARKER.search(value) or SPACES.search(value) or value != value.strip():
                print(f"  {language}: {entry.get('zh-CN')} -> {value!r}")
                problems += 1

    print("\n[2] 译文里混进中文（德语/英语/西语列）")
    for language in ("en", "es", "de"):
        for entry in entries:
            value = str(entry.get(language) or "")
            if CJK.search(value):
                print(f"  {language}: {entry.get('zh-CN')} -> {value}")
                problems += 1

    print("\n[3] 同一个中文对应多条")
    groups: dict[str, list[dict]] = collections.defaultdict(list)
    for entry in entries:
        groups[str(entry.get("zh-CN") or "").strip()].append(entry)
    same = different = 0
    for zh, items in groups.items():
        if len(items) < 2:
            continue
        german = {norm(item.get("de")) for item in items}
        if len(german) == 1:
            same += 1
            print(f"  [同译法可合并] {zh}: {[item.get('en') for item in items]}")
        else:
            different += 1
            print(f"  [含义不同需区分] {zh}: " + " | ".join(
                f"{item.get('en')}={item.get('de')}" for item in items
            ))
    print(f"  可合并 {same} 组，含义不同 {different} 组")
    problems += same + different

    print("\n[4] 同一个英文对应多个中文（可能的重复概念）")
    by_en: dict[str, list[str]] = collections.defaultdict(list)
    for entry in entries:
        for part in str(entry.get("en") or "").split("/"):
            key = norm(part)
            if key:
                by_en[key].append(str(entry.get("zh-CN") or ""))
    dupes = {key: value for key, value in by_en.items() if len(set(value)) > 1}
    for key, value in list(dupes.items())[:15]:
        print(f"  {key}: {sorted(set(value))}")
    print(f"  共 {len(dupes)} 个英文对应了不同中文")

    print(f"\n问题项合计 {problems}")
    sys.exit(0)


if __name__ == "__main__":
    main()

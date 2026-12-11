"""把审校提出的疑点拿到公开网页上核一遍：搜德文原词，看真实网站怎么用。"""

from __future__ import annotations

import csv
import html
import json
import re
import sys
import time
from pathlib import Path

import httpx


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SNIPPET_RE = re.compile(r'result__snippet[^>]*>(.*?)</a>', re.S)
TAG_RE = re.compile(r"<[^>]+>")


def search(client: httpx.Client, query: str, limit: int = 4) -> list[str]:
    try:
        response = client.get(
            "https://html.duckduckgo.com/html/",
            params={"q": query},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        )
        response.raise_for_status()
    except Exception as exc:  # noqa: BLE001 - 搜不到就记下来，不影响后面几条
        return [f"[检索失败] {exc}"]
    text = response.text
    snippets = []
    for match in SNIPPET_RE.finditer(text):
        clean = html.unescape(TAG_RE.sub("", match.group(1))).strip()
        clean = " ".join(clean.split())
        if clean:
            snippets.append(clean[:220])
        if len(snippets) >= limit:
            break
    return snippets


def main() -> None:
    report = Path(sys.argv[1]) if len(sys.argv) > 1 else (
        PROJECT_ROOT / "resources" / "cleaned" / "glossary_de_verify.csv"
    )
    out = PROJECT_ROOT / "resources" / "cleaned" / "glossary_de_online.md"
    rows = list(csv.DictReader(report.open(encoding="utf-8-sig")))

    lines: list[str] = []
    with httpx.Client(timeout=25, follow_redirects=True) as client:
        for row in rows:
            ours = row["ours"].strip()
            suggest = (row["suggest"] or "").strip()
            header = f"## {row['zh']} / {row['en']}\nours={ours}  suggest={suggest}"
            lines.append(header)
            for label, term in (("ours", ours), ("suggest", suggest)):
                if not term:
                    continue
                query = f'"{term}" Perücke'
                snips = search(client, query)
                lines.append(f"- [{label}] {query}")
                for snip in snips:
                    lines.append(f"    · {snip}")
                time.sleep(0.8)
            lines.append("")
            print(f"done: {row['zh']}", flush=True)

    out.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"rows": len(rows), "out": str(out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

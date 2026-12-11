"""拿在线翻译（Google EN→DE）给审校疑点做第三方裁决。"""

from __future__ import annotations

import csv
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

import httpx


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", value.casefold()).split())


def translate(client: httpx.Client, text: str) -> str:
    """在线翻译结果。MyMemory 有 IATE 欧盟术语库命中，比纯机翻更适合作证据。"""
    try:
        response = client.get(
            "https://api.mymemory.translated.net/get",
            params={"q": text, "langpair": "en|de"},
        )
        if response.status_code == 200:
            data = response.json()
            parts = [str(data.get("responseData", {}).get("translatedText", ""))]
            for match in data.get("matches", [])[:5]:
                if (match.get("reference") or "").startswith("IATE") or match.get("subject"):
                    parts.append(str(match.get("translation", "")))
            joined = " | ".join(part for part in parts if part)
            if joined:
                return joined
    except Exception:  # noqa: BLE001
        pass
    try:
        response = client.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "en", "tl": "de", "dt": "t", "q": text},
        )
        if response.status_code == 200:
            return "".join(part[0] for part in response.json()[0] if part and part[0])
    except Exception:  # noqa: BLE001
        pass
    return ""


def main() -> None:
    source = Path(sys.argv[1])
    rows = list(csv.DictReader(source.open(encoding="utf-8-sig")))
    result = []
    with httpx.Client(timeout=25, headers={"User-Agent": "Mozilla/5.0"}) as client:
        for row in rows:
            online = translate(client, row["en"]) if row["en"] else ""
            ours, suggest = norm(row["ours"]), norm(row["suggest"])
            online_norm = norm(online)
            verdict = "ours" if ours and ours in online_norm else (
                "suggest" if suggest and suggest in online_norm else "unclear"
            )
            print(f"{row['zh']} | ours={row['ours']} | sugg={row['suggest'] or '-'} | google={online} | {verdict}", flush=True)
            result.append({**row, "google": online, "verdict": verdict})
            time.sleep(1.2)
    out = PROJECT_ROOT / "resources" / "cleaned" / "glossary_de_verify_google.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"rows": len(result), "out": str(out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

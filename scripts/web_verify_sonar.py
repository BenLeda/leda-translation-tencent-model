"""用带联网检索的模型逐条核德语术语：它自己去搜德语网页，给出判定和原文依据。

断点续跑：已写进 CSV 的条目会跳过。
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import time
from pathlib import Path

import httpx


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GLOSSARY = PROJECT_ROOT / "resources" / "cleaned" / "glossary.json"
REPORT = PROJECT_ROOT / "resources" / "cleaned" / "glossary_de_web_verify.csv"
FIELDS = ["zh", "en", "de", "correct", "better", "evidence"]

SYSTEM = (
    "你是德语假发行业（Perücke / Haarteil / Zweithaar）术语审校。"
    "对每一条，用德语网页检索确认 de 是不是这个概念的行业真实说法，而不是字面直译。"
    "同义词、复合词变体（Lace/Spitze、Basis/Netz）算 correct。"
    "只在能给出德语原文依据时判 false；拿不准就判 true，不要凭印象否定。"
    "只输出 JSON：{\"items\":[{\"id\":1,\"correct\":true,\"better\":\"\",\"evidence\":\"德语原文片段\"}]}，不要解释。"
)


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


def ask(client: httpx.Client, model: str, batch: list[dict]) -> dict[int, dict]:
    payload = [
        {"id": item["id"], "zh": item["zh"], "en": item["en"], "de": item["de"]}
        for item in batch
    ]
    response = client.post(
        "/chat/completions",
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
        },
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    content = re.sub(r"^```(?:json)?|```$", "", content.strip()).strip()
    data = json.loads(content)
    return {int(entry["id"]): entry for entry in data.get("items", [])}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="perplexity/sonar")
    parser.add_argument("--batch-size", type=int, default=6)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()

    load_env(PROJECT_ROOT / ".env")
    base_url = os.environ.get("POLISH_API_URL", "https://router.requesty.ai/v1")
    api_key = os.environ.get("POLISH_API_KEY", "")
    if not api_key:
        raise SystemExit("缺少 POLISH_API_KEY")

    if args.reset and REPORT.exists():
        REPORT.unlink()

    entries = json.loads(GLOSSARY.read_text(encoding="utf-8"))
    candidates = [
        {
            "id": index,
            "zh": entry.get("zh-CN", ""),
            "en": entry.get("en", ""),
            "de": entry.get("de", ""),
        }
        for index, entry in enumerate(entries)
        if entry.get("de") and entry.get("de_source") in {"machine", "machine_verified"}
    ]

    done: set[str] = set()
    if REPORT.exists():
        done = {row["zh"] for row in csv.DictReader(REPORT.open(encoding="utf-8-sig"))}
    todo = [item for item in candidates if item["zh"] not in done]
    if args.limit:
        todo = todo[: args.limit]
    print(json.dumps({"candidates": len(candidates), "todo": len(todo)}, ensure_ascii=False), flush=True)

    write_header = not REPORT.exists()
    with REPORT.open("a", encoding="utf-8-sig", newline="") as handle, httpx.Client(
        base_url=base_url.rstrip("/"),
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=180,
    ) as client:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        if write_header:
            writer.writeheader()
        for start in range(0, len(todo), args.batch_size):
            batch = todo[start : start + args.batch_size]
            result: dict[int, dict] = {}
            for attempt in range(3):
                try:
                    result = ask(client, args.model, batch)
                    break
                except Exception as exc:  # noqa: BLE001
                    print(json.dumps({"batch_error": str(exc)[:120], "start": start}, ensure_ascii=False), flush=True)
                    time.sleep(5)
            for item in batch:
                verdict = result.get(item["id"], {})
                writer.writerow(
                    {
                        "zh": item["zh"],
                        "en": item["en"],
                        "de": item["de"],
                        "correct": "yes" if verdict.get("correct", True) else "no",
                        "better": str(verdict.get("better") or "").strip(),
                        "evidence": str(verdict.get("evidence") or "").strip()[:300],
                    }
                )
            handle.flush()
            print(json.dumps({"done": min(start + args.batch_size, len(todo)), "of": len(todo)}, ensure_ascii=False), flush=True)

    print(json.dumps({"finished": True}, ensure_ascii=False))


if __name__ == "__main__":
    main()

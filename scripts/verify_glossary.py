"""核对术语库里机器补出来的德语：换个模型审一遍，再用在线翻译交叉验。

业务文件里给的译法不参与核对——那是标准，只核对脚本自己推出来的那些。
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import time
import unicodedata
from pathlib import Path

import httpx


PROJECT_ROOT = Path(__file__).resolve().parents[1]

SYSTEM = (
    "你是假发行业（hair wig / hair prosthesis）的德语术语审校。"
    "输入每条含 zh/en/es/de，de 是待审的德语说法。"
    "判 de 能不能准确表达这个概念：同义词算通过（Lace / Spitze、Basis / Netz 都行），"
    "只判是否指错东西、是否不是德语、是否明显错译。"
    "不通过时 suggest 给一个更准确的德语词（名词首字母大写），通过就留空。"
    "只输出 JSON：{\"items\":[{\"id\":1,\"ok\":true,\"suggest\":\"\",\"why\":\"\"}]}，不要解释。"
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


def norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = value.casefold()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def judge_batch(client: httpx.Client, model: str, batch: list[dict]) -> dict[int, dict]:
    rows = [
        {
            "id": item["id"],
            "zh": item["zh"],
            "en": item["en"],
            "es": item["es"],
            "de": item["de"],
        }
        for item in batch
    ]
    response = client.post(
        "/chat/completions",
        json={
            "model": model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": json.dumps(rows, ensure_ascii=False)},
            ],
        },
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    content = re.sub(r"^```(?:json)?|```$", "", content.strip()).strip()
    data = json.loads(content)
    return {int(item["id"]): item for item in data.get("items", [])}


def google_de(text: str) -> str:
    """在线翻译的德语结果，用作第三方交叉验证。"""
    if not text.strip():
        return ""
    try:
        response = httpx.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "en", "tl": "de", "dt": "t", "q": text},
            timeout=20,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        response.raise_for_status()
        chunks = response.json()[0]
        return "".join(part[0] for part in chunks if part and part[0])
    except Exception:  # noqa: BLE001 - 联网校验失败不能拖垮整轮
        return ""


def main() -> None:
    parser = argparse.ArgumentParser(description="核对机器补的德语术语")
    parser.add_argument(
        "--glossary",
        type=Path,
        default=PROJECT_ROOT / "resources" / "cleaned" / "glossary.json",
    )
    parser.add_argument("--judges", default="anthropic/claude-fable-5.2,google/gemini-4-hydrogen")
    parser.add_argument("--batch-size", type=int, default=25)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--min-index", type=int, default=0, help="只看这个词库下标之后的条目（新并入的用）")
    parser.add_argument("--report", type=Path, default=PROJECT_ROOT / "resources" / "cleaned" / "glossary_de_verify.csv")
    parser.add_argument("--apply", action="store_true", help="把两票一致的修正写回术语库")
    args = parser.parse_args()

    load_env(PROJECT_ROOT / ".env")
    base_url = os.environ.get("POLISH_API_URL", "https://router.requesty.ai/v1")
    api_key = os.environ.get("POLISH_API_KEY", "")
    if not api_key:
        raise SystemExit("缺少 POLISH_API_KEY")

    entries = json.loads(args.glossary.read_text(encoding="utf-8"))
    pending = [
        {
            "id": index,
            "zh": entry.get("zh-CN", ""),
            "en": entry.get("en", ""),
            "es": entry.get("es", ""),
            "de": entry.get("de", ""),
        }
        for index, entry in enumerate(entries)
        if entry.get("de_source") == "machine" and entry.get("de")
    ]
    if args.limit:
        pending = pending[: args.limit]
    pending = [item for item in pending if item["id"] >= args.min_index]
    print(f"待核 {len(pending)} 条，审校模型：{args.judges}")

    judges = [name.strip() for name in args.judges.split(",") if name.strip()]
    verdicts: dict[int, dict[str, dict]] = {}
    with httpx.Client(
        base_url=base_url.rstrip("/"),
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=120,
    ) as client:
        for model in judges:
            for start in range(0, len(pending), args.batch_size):
                batch = pending[start : start + args.batch_size]
                for attempt in range(3):
                    try:
                        result = judge_batch(client, model, batch)
                        break
                    except Exception as exc:  # noqa: BLE001
                        print(f"  {model} 批次 {start} 第 {attempt + 1} 次失败：{exc}")
                        time.sleep(3)
                else:
                    continue
                for item in batch:
                    verdicts.setdefault(item["id"], {})[model] = result.get(item["id"], {})
                print(f"  {model} {min(start + args.batch_size, len(pending))}/{len(pending)}")

    rows: list[dict] = []
    for item in pending:
        votes = verdicts.get(item["id"], {})
        if not votes:
            continue
        bad = [(model, vote) for model, vote in votes.items() if not vote.get("ok", True)]
        if not bad:
            continue
        suggestions = [
            str(vote.get("suggest") or "").strip() for _, vote in bad if vote.get("suggest")
        ]
        agreed = len(suggestions) == len(bad) and len({norm(s) for s in suggestions}) == 1
        online = google_de(item["en"]) if item["en"] else ""
        rows.append(
            {
                "zh": item["zh"],
                "en": item["en"],
                "es": item["es"],
                "ours": item["de"],
                "suggest": suggestions[0] if suggestions else "",
                "judges_agree": "yes" if agreed else "no",
                "google": online,
                "google_matches_suggest": "yes"
                if online and suggestions and norm(suggestions[0]) in norm(online)
                else "no",
                "why": " | ".join(
                    f"{model}: {vote.get('why', '')}" for model, vote in bad if vote.get("why")
                ),
                "index": item["id"],
            }
        )
        time.sleep(0.35)

    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "zh", "en", "es", "ours", "suggest",
                "judges_agree", "google", "google_matches_suggest", "why", "index",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(json.dumps({"checked": len(pending), "flagged": len(rows), "report": str(args.report)}, ensure_ascii=False))

    if args.apply:
        fixed = 0
        for row in rows:
            if row["judges_agree"] == "yes" and row["suggest"]:
                entry = entries[int(row["index"])]
                entry["de"] = row["suggest"]
                entry["de_source"] = "machine_verified"
                fixed += 1
        if fixed:
            args.glossary.write_text(
                json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        print(json.dumps({"applied": fixed}, ensure_ascii=False))


if __name__ == "__main__":
    main()

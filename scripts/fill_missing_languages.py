from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path

import httpx


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TARGETS = ("zh-CN", "en", "es", "de")


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


SYSTEM = (
    "你是假发行业（hair wig / hair prosthesis）的术语译者。"
    "输入是术语表条目，每条含 id、已有各语言字段、以及 need（需要你补的语种，取值 zh-CN/en/es/de）。"
    "只补 need 里的语种，已有字段一律照抄，不要改写。"
    "用行业通行写法：德语名词首字母大写，英语小写（专有名词除外），西语小写，中文用行业说法。"
    "只输出 JSON：{\"items\":[{\"id\":1,\"fields\":{\"de\":\"...\"}}]}，不要解释，不要加原文没有的内容。"
)


def build_prompt(batch: list[dict]) -> str:
    rows = []
    for item in batch:
        row = {"id": item["id"], "need": item["need"]}
        for lang in TARGETS:
            if item[lang]:
                row[lang] = item[lang]
        rows.append(row)
    return json.dumps(rows, ensure_ascii=False)


def request_batch(client: httpx.Client, batch: list[dict], model: str) -> dict[int, dict]:
    response = client.post(
        "/chat/completions",
        json={
            "model": model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": build_prompt(batch)},
            ],
        },
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    content = re.sub(r"^```(?:json)?|```$", "", content.strip()).strip()
    data = json.loads(content)
    return {int(item["id"]): item.get("fields", {}) for item in data.get("items", [])}


def main() -> None:
    parser = argparse.ArgumentParser(description="用模型补齐术语库缺失语种")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--batch-size", type=int, default=25)
    parser.add_argument(
        "--glossary",
        type=Path,
        default=PROJECT_ROOT / "resources" / "cleaned" / "glossary.json",
    )
    args = parser.parse_args()

    load_env(PROJECT_ROOT / ".env")
    base_url = os.environ.get("POLISH_API_URL", "https://router.requesty.ai/v1")
    api_key = os.environ.get("POLISH_API_KEY", "")
    model = os.environ.get("POLISH_MODEL", "azure/gpt-5.6-luna@eastus2")
    if not api_key:
        raise SystemExit("缺少 POLISH_API_KEY")

    entries = json.loads(args.glossary.read_text(encoding="utf-8"))
    pending: list[dict] = []
    for index, entry in enumerate(entries):
        need = [lang for lang in TARGETS if not entry.get(lang)]
        if not need:
            continue
        item = {"id": index, "need": need}
        for lang in TARGETS:
            item[lang] = entry.get(lang, "") or ""
        pending.append(item)
    if args.limit:
        pending = pending[: args.limit]
    print(f"待补全 {len(pending)} 条")

    filled = 0
    with httpx.Client(base_url=base_url.rstrip("/"), headers={"Authorization": f"Bearer {api_key}"}, timeout=90) as client:
        for start in range(0, len(pending), args.batch_size):
            batch = pending[start : start + args.batch_size]
            for attempt in range(3):
                try:
                    result = request_batch(client, batch, model)
                    break
                except Exception as exc:  # noqa: BLE001 - 批量补全要能跳过坏批次
                    print(f"批次 {start} 第 {attempt + 1} 次失败：{exc}")
                    time.sleep(2)
            else:
                continue
            for item in batch:
                translated = result.get(item["id"], {}) or {}
                entry = entries[item["id"]]
                for lang in item["need"]:
                    value = str(translated.get(lang, "")).strip()
                    if value:
                        entry[lang] = value
                        entry[f"{lang}_source"] = "machine"
                        filled += 1
                if all(entry.get(lang) for lang in TARGETS):
                    entry["status"] = "ready"
            print(f"进度 {min(start + args.batch_size, len(pending))}/{len(pending)}")
            args.glossary.write_text(
                json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8"
            )

    print(json.dumps({"filled_fields": filled}, ensure_ascii=False))


if __name__ == "__main__":
    main()

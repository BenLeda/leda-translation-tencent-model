"""调用翻译 API 的最小示例。

用法（PowerShell）：
    $env:WIG_TRANSLATION_API_URL = "http://104.223.73.3:8000"
    $env:WIG_TRANSLATION_API_KEY = "<内部 Key>"
    .\\.venv\\Scripts\\python.exe examples\\call_api.py

两个环境变量都不填时，默认请求本机 http://127.0.0.1:8000 且不带 Key，
适合刚用 docker compose 跑起来的本地实例。

Windows 终端若显示中文乱码，先执行 chcp 65001 切到 UTF-8 再运行。
"""

from __future__ import annotations

import os

import httpx


API_URL = os.getenv("WIG_TRANSLATION_API_URL", "http://127.0.0.1:8000")
API_KEY = os.getenv("WIG_TRANSLATION_API_KEY", "")


def translate(text: str, source_language: str, target_language: str) -> dict:
    headers = {"X-API-Key": API_KEY} if API_KEY else {}
    response = httpx.post(
        f"{API_URL.rstrip('/')}/v1/translate",
        headers=headers,
        json={
            "text": text,
            "source_language": source_language,
            "target_language": target_language,
        },
        timeout=60,
    )
    if response.status_code == 401:
        raise SystemExit("401：X-API-Key 无效或未设置，检查 WIG_TRANSLATION_API_KEY。")
    response.raise_for_status()
    return response.json()


def main() -> None:
    samples = [
        ("¿Esta peluca tiene encaje HD?", "es", "zh-CN"),
        ("这款发块是 HD 蕾丝网底，可以发到西班牙，运费 25 美金。", "zh-CN", "en"),
    ]
    for text, source, target in samples:
        result = translate(text, source, target)
        print(f"[{source} -> {target}] {result['translation']}")
        for term in result.get("glossary_terms", []):
            print(f"  术语命中：{term['source']} => {term['translation']}")


if __name__ == "__main__":
    main()


import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_communication_ui_is_natural_chat_with_on_demand_translation():
    manifest = json.loads((ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))
    content = (ROOT / "extension" / "content.js").read_text(encoding="utf-8")
    background = (ROOT / "extension" / "background.js").read_text(encoding="utf-8")

    assert manifest["version"] == "1.3.5"
    assert "自然 AI 助手" in manifest["description"]
    assert "和 AI 聊当前对话…" in content
    assert "客户语言" not in content
    assert "wt-comm-target" not in content
    assert "commTargetEl" not in content
    assert "COMMUNICATE_TARGET_OPTIONS" not in content
    assert "var target = 'auto';" in content
    assert "target_language: target" in content
    assert "communicationMessages.push(userMsg, pendingMsg)" in content
    assert "正在思考…" in content
    assert "message: text" in content
    assert "message: message.message || message.sales_input || ''" in background
    assert "给 AI 的额外提示" not in content
    assert "额外提示：" not in content
    assert "var text = tip ||" not in content
    assert "wt-generate" not in content
    assert "if (currentMode === 'communicate') return null;" not in content

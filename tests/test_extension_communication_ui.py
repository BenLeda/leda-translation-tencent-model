import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_communication_ui_has_single_generate_action_and_optional_tip():
    manifest = json.loads((ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))
    content = (ROOT / "extension" / "content.js").read_text(encoding="utf-8")

    assert manifest["version"] == "1.3.3"
    assert "给 AI 的额外提示（可选）" in content
    assert "生成回复" in content
    assert "var text = tip ||" in content
    assert "communicationMessages.push(userMsg" not in content

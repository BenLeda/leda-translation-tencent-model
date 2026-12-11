import json

from app.glossary_service import GlossaryService


def _write_glossary(tmp_path, entries):
    path = tmp_path / "glossary.json"
    path.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    return path


def _entry(key, zh, en):
    return {"key": key, "status": "ready", "zh-CN": zh, "en": en, "es": ""}


def test_overrides_file_rewrites_the_generated_wording(tmp_path):
    path = _write_glossary(tmp_path, [_entry("cap", "帽子", "Cap")])
    (tmp_path / "glossary_overrides.json").write_text(
        json.dumps({"cap": {"zh-CN": "发帽"}}, ensure_ascii=False), encoding="utf-8"
    )

    service = GlossaryService(path)

    assert service.find_terms("the cap is tight", "en", "zh-CN") == [
        {"source": "Cap", "translation": "发帽"}
    ]
    assert service.find_terms("发帽", "zh-CN", "en") == [
        {"source": "发帽", "translation": "Cap"}
    ]


def test_overrides_ignore_comment_keys_and_unknown_entries(tmp_path):
    path = _write_glossary(tmp_path, [_entry("cap", "帽子", "Cap")])
    (tmp_path / "glossary_overrides.json").write_text(
        json.dumps(
            {"_comment": "notes", "cap": {"zh-CN": "网帽"}, "nope": {"zh-CN": "x"}}
        ),
        encoding="utf-8",
    )

    service = GlossaryService(path)

    assert service.entries[0]["zh-CN"] == "网帽"
    assert "_comment" not in service.entries[0]
    assert len(service.entries) == 1


def test_missing_overrides_file_keeps_generated_values(tmp_path):
    path = _write_glossary(tmp_path, [_entry("cap", "帽子", "Cap")])

    service = GlossaryService(path)

    assert service.entries[0]["zh-CN"] == "帽子"

import json
from pathlib import Path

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


def test_disabled_duplicate_cannot_override_primary_entry(tmp_path):
    path = _write_glossary(
        tmp_path,
        [
            _entry("lace", "蕾丝网底", "Lace"),
            _entry("蕾丝", "蕾丝", "Lace"),
        ],
    )
    (tmp_path / "glossary_overrides.json").write_text(
        json.dumps(
            {
                "蕾丝": {"status": "disabled"},
                "lace": {"aliases": {"zh-CN": ["蕾丝"]}},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    service = GlossaryService(path)

    assert service.find_terms("lace craftsmanship", "en", "zh-CN") == [
        {"source": "Lace", "translation": "蕾丝网底"}
    ]
    assert service.find_terms("蕾丝工艺", "zh-CN", "en") == [
        {"source": "蕾丝", "translation": "Lace"}
    ]


def test_atomic_spec_is_not_split_into_light(tmp_path):
    path = _write_glossary(
        tmp_path,
        [
            {
                "key": "稀中到中密度 110",
                "status": "ready",
                "zh-CN": "稀中到中密度(110%)",
                "en": "Light/Medium to Medium density (110%)",
                "es": "",
            }
        ],
    )
    (tmp_path / "glossary_overrides.json").write_text(
        json.dumps({"稀中到中密度 110": {"atomic": True}}, ensure_ascii=False),
        encoding="utf-8",
    )

    service = GlossaryService(path)

    assert service.find_terms("Light to medium density", "en", "zh-CN") == []
    assert service.find_terms("Light/Medium to Medium density (110%)", "en", "zh-CN") == [
        {"source": "Light/Medium to Medium density (110%)", "translation": "稀中到中密度(110%)"}
    ]


def test_overrides_can_add_new_concepts(tmp_path):
    path = _write_glossary(tmp_path, [_entry("base", "底部", "Base")])
    (tmp_path / "glossary_overrides.json").write_text(
        json.dumps(
            {
                "_additions": [
                    {
                        "key": "pu base",
                        "status": "ready",
                        "zh-CN": "PU底 / PU基底",
                        "en": "PU base",
                        "es": "Base de PU",
                        "de": "PU-Basis",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    service = GlossaryService(path)

    assert {"source": "PU base", "translation": "PU底 / PU基底"} in service.find_terms(
        "PU base", "en", "zh-CN"
    )


def test_repo_glossary_has_no_duplicate_ready_english_keys():
    from app.glossary_builder import normalize_term

    root = Path(__file__).resolve().parents[1]
    service = GlossaryService(root / "resources" / "cleaned" / "glossary.json")
    seen: dict[str, str] = {}
    duplicates = []
    for entry in service.entries:
        if entry.get("status") != "ready":
            continue
        key = normalize_term(entry.get("en") or "")
        if not key:
            continue
        if key in seen:
            duplicates.append((key, seen[key], entry.get("key")))
        seen[key] = str(entry.get("key"))

    assert duplicates == []

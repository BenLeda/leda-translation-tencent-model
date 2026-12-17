import json
import re
from pathlib import Path

from app.glossary_service import GlossaryService


GLOSSARY = Path(__file__).resolve().parents[1] / "resources" / "cleaned" / "glossary.json"


def _service(tmp_path, entries):
    path = tmp_path / "glossary.json"
    path.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    return GlossaryService(path)


def _entry(zh, en, es="", de="", key=""):
    return {"key": key or en.casefold(), "status": "ready", "zh-CN": zh, "en": en, "es": es, "de": de}


def test_alternates_in_one_cell_each_lock_on_their_own(tmp_path):
    service = _service(
        tmp_path, [_entry("掉发 / 脱发", "Hair loss", "Pérdida de cabello", "Haarausfall")]
    )

    assert service.find_terms("客户说最近掉发很多", "zh-CN", "en") == [
        {"source": "掉发", "translation": "Hair loss"}
    ]
    assert service.find_terms("掉发 / 脱发", "zh-CN", "en") == [
        {"source": "掉发", "translation": "Hair loss"},
        {"source": "脱发", "translation": "Hair loss"},
    ]
    assert service.exact_translation("脱发", "zh-CN", "de") == "Haarausfall"


def test_slash_inside_brackets_stays_in_one_phrase(tmp_path):
    service = _service(tmp_path, [_entry("覆盖范围（小/中/大）", "Coverage", "", "Abdeckung")])

    assert service.find_terms("覆盖范围（小/中/大）要确认", "zh-CN", "de") == [
        {"source": "覆盖范围（小/中/大）", "translation": "Abdeckung"}
    ]
    assert service.find_terms("覆盖范围", "zh-CN", "de") == []


def test_english_alternates_match_too(tmp_path):
    service = _service(tmp_path, [_entry("固定方式 / 固定", "Attachment / Fixation", "", "Befestigung")])

    assert service.find_terms("fixation is strong", "en", "zh-CN") == [
        {"source": "Fixation", "translation": "固定方式 / 固定"}
    ]


def test_rate_and_compound_cells_are_not_split(tmp_path):
    service = _service(
        tmp_path,
        [
            _entry("个/年", "piece/year", "Pieza/año", "Stück/Jahr"),
            _entry(
                "中国细条辫发",
                "Chinese virgin/remy hair",
                "Cabello chino virgen/Remy",
                "Chinesisches Virgin-/Remy-Haar",
            ),
        ],
    )

    assert service.find_terms("im Jahr 2025", "de", "zh-CN") == []
    assert service.find_terms("el año pasado", "es", "zh-CN") == []
    assert service.find_terms("el piece pasado", "en", "zh-CN") == []
    assert service.find_terms("Chinesisches Virgin-/Remy-Haar", "de", "zh-CN") == [
        {"source": "Chinesisches Virgin-/Remy-Haar", "translation": "中国细条辫发"}
    ]


def test_chinese_alternates_without_spaces_still_split(tmp_path):
    service = _service(tmp_path, [_entry("化疗/医疗专用假发", "Chemo wig", "", "Perücke")])

    assert service.find_terms("客户要化疗/医疗专用假发", "zh-CN", "en") == [
        {"source": "医疗专用假发", "translation": "Chemo wig"},
        {"source": "化疗", "translation": "Chemo wig"},
    ]


def test_forbidden_translation_metadata_follows_the_target_language(tmp_path):
    entry = _entry("网帽", "Wig cap", "", "Perückennetz")
    entry["forbidden_translations"] = {
        "en": ["hair net"],
        "de": ["Haarnetz"],
    }
    service = _service(tmp_path, [entry])

    assert service.find_terms("网帽", "zh-CN", "en") == [
        {
            "source": "网帽",
            "translation": "Wig cap",
            "forbidden_translations": ["hair net"],
        }
    ]
    assert service.find_terms("网帽", "zh-CN", "es") == []


def test_shipped_glossary_has_no_leaked_markers_and_locks_cleanly():
    entries = json.loads(GLOSSARY.read_text(encoding="utf-8"))
    assert len(entries) == 982
    for entry in entries:
        for language in ("zh-CN", "en", "es", "de"):
            value = entry.get(language) or ""
            assert value.strip() == value, (entry.get("zh-CN"), language, value)
            assert not re.search(r"\[(?:N|n|\d+)\]", value), (entry.get("zh-CN"), language, value)
        for language in ("en", "es", "de"):
            assert not re.search(r"[\u3400-\u9fff]", entry.get(language) or ""), entry

    glossary = GlossaryService(GLOSSARY)
    assert glossary.exact_translation("定制假发", "zh-CN", "es") == "Peluca personalizada"
    assert glossary.exact_translation("内层发区", "zh-CN", "es") == "Capa interna"
    assert {"source": "打结", "translation": "Verheddern"} in glossary.find_terms(
        "头发老是打结", "zh-CN", "de"
    )

from pathlib import Path

from app.glossary_builder import audit_rows, parse_markdown_tables


def test_explicit_header_mapping_does_not_confuse_chinese_with_es(tmp_path: Path):
    source = tmp_path / "terms.md"
    source.write_text(
        "| English | Chinese | Spanish |\n"
        "| --- | --- | --- |\n"
        "| Wig | 假发 | Peluca |\n",
        encoding="utf-8",
    )
    rows = parse_markdown_tables(source)
    assert len(rows) == 1
    assert rows[0].en == "Wig"
    assert rows[0].zh_CN == "假发"
    assert rows[0].es == "Peluca"


def test_audit_detects_missing_and_conflicting_translations(tmp_path: Path):
    source = tmp_path / "terms.md"
    source.write_text(
        "| 英语 | 西班牙语 | 中文 |\n"
        "| --- | --- | --- |\n"
        "| Human Hair | Cabello humano | 真人发 |\n"
        "| Human Hair | Cabello natural | 人发 |\n"
        "| Wig |  | 假发 |\n",
        encoding="utf-8",
    )
    audit = audit_rows(parse_markdown_tables(source))
    assert audit["summary"]["rows_missing_languages"] == 1
    assert audit["summary"]["english_conflict_groups"] == 1


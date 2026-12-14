from pathlib import Path

from app.glossary_service import GlossaryService
from app.unit_normalizer import normalize_units, quantity_terms, strip_duplicate_quantifier


GLOSSARY = Path(__file__).resolve().parents[1] / "resources" / "cleaned" / "glossary.json"


def test_wig_measure_word_becomes_pieces():
    assert normalize_units("起订量50顶") == "起订量50件"
    assert normalize_units("头顶有点塌") == "头顶有点塌"


def test_density_parenthetical_is_not_repeated():
    assert strip_duplicate_quantifier("密度中密140%", "mitteldicht (140%)") == "mitteldicht"
    assert strip_duplicate_quantifier("密度中密", "mitteldicht (140%)") == "mitteldicht (140%)"


def test_quantity_is_locked_as_a_whole_phrase():
    terms = quantity_terms("起订量50件", "en")

    assert terms == [{"source": "50件", "translation": "50 pieces"}]
    assert quantity_terms("起订量50件", "zh-CN") == []


def test_minimum_order_quantity_exists_in_all_four_languages():
    glossary = GlossaryService(GLOSSARY)

    assert glossary.exact_translation("起订量", "zh-CN", "en") == "MOQ"
    assert glossary.exact_translation("起订量", "zh-CN", "de") == "Mindestbestellmenge"
    assert glossary.exact_translation("网底", "zh-CN", "de") == "Basis"

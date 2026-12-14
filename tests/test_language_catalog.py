from app.language_catalog import available_languages


def test_only_fully_covered_columns_are_offered():
    entries = [
        {"zh-CN": "假发", "en": "wig", "de": "Perücke", "es": "peluca"},
        {"zh-CN": "网底", "en": "base", "de": "", "es": "base"},
    ]

    assert set(available_languages(entries)) == {"zh-CN", "en", "es"}


def test_adding_a_column_adds_a_language_without_code_changes():
    entries = [
        {"zh-CN": "假发", "en": "wig", "fr": "perruque"},
        {"zh-CN": "网底", "en": "base", "fr": "base"},
    ]

    languages = available_languages(entries)
    assert languages["fr"] == "Français"


def test_unknown_code_still_shows_up_using_the_code_as_label():
    entries = [{"zh-CN": "假发", "en": "wig", "sv": "peruk"}]

    assert available_languages(entries)["sv"] == "sv"


def test_empty_glossary_offers_nothing():
    assert available_languages([]) == {}

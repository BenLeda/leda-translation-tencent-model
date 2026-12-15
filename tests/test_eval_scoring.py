from app.eval_scoring import score_expected_terms, term_matches


def test_scoring_accepts_any_glossary_variant():
    term = {
        "source": "Base",
        "translation": "底部 / 基底 / 底网",
        "variants": ["底部", "基底", "底网"],
    }

    assert term_matches(term, "采用真丝基底制作。")
    assert score_expected_terms([term], "PU底")["missing_terms"] == ["Base"]


def test_scoring_accepts_human_reviewed_variant():
    term = {
        "source": "Base",
        "translation": "底部 / 基底 / 底网",
        "variants": ["底部", "基底", "底网"],
        "accepted_variants": ["PU底"],
    }

    score = score_expected_terms([term], "这款采用PU底。")

    assert score["strict_hit_count"] == 1
    assert score["missing_terms"] == []


def test_short_term_is_covered_by_a_matched_longer_term():
    terms = [
        {"source": "Lace", "translation": "蕾丝网底", "variants": ["蕾丝网底"]},
        {
            "source": "Lace Front",
            "translation": "前额蕾丝",
            "variants": ["前额蕾丝"],
        },
    ]

    score = score_expected_terms(terms, "法式前额蕾丝。")

    assert score["strict_missing_terms"] == ["Lace"]
    assert score["covered_terms"] == ["Lace"]
    assert score["missing_terms"] == []
    assert score["hit_count"] == 2


def test_overlap_does_not_hide_unrelated_missing_terms():
    terms = [
        {"source": "Lace", "translation": "蕾丝网底", "variants": ["蕾丝网底"]},
        {
            "source": "Lace Front",
            "translation": "前额蕾丝",
            "variants": ["前额蕾丝"],
        },
    ]

    score = score_expected_terms(terms, "采用蕾丝工艺。")

    assert score["covered_terms"] == []
    assert score["missing_terms"] == ["Lace", "Lace Front"]
    assert score["hit_count"] == 0

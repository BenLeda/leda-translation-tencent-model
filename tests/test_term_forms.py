from app.review_agent import ReviewAgent
from app.term_forms import (
    head_word,
    is_fixed,
    lowercase_german_adjectives,
    needs_free_inflection,
    term_present,
)


def test_german_adjective_after_a_determiner_gets_lowercased():
    assert (
        lowercase_german_adjectives(
            "Diese Eingenähte Tresse ist weich.", ["Eingenähte Tresse"]
        )
        == "Diese eingenähte Tresse ist weich."
    )
    # 句首不动，名词大写也不动
    assert (
        lowercase_german_adjectives(
            "Eingenähte Tresse ist weich.", ["Eingenähte Tresse"]
        )
        == "Eingenähte Tresse ist weich."
    )
    assert (
        lowercase_german_adjectives("Lagerbestand ist knapp.", ["Lagerbestand"])
        == "Lagerbestand ist knapp."
    )


def test_german_adjective_terms_are_never_hard_locked():
    # 词库给的是词典形，句子里的词尾得由模型按冠词变，锁死就会写出病句。
    assert needs_free_inflection("Handgeknüpfter Topper", "de") is True
    assert needs_free_inflection("Freier Scheitel", "de") is True
    assert needs_free_inflection("Klassische Montur / traditionelle Montur", "de") is True
    assert needs_free_inflection("Lagerbestand", "de") is False
    assert needs_free_inflection("13x4", "de") is False
    assert needs_free_inflection("Freier Scheitel", "es") is False


def test_codes_and_money_never_inflect():
    for value in ("13x4", "$189", "100%", "HD", "LuvmeHair"):
        assert is_fixed(value) is True, value


def test_ordinary_vocabulary_inflects():
    for value in ("Encaje", "densidad media-alta", "Cabello humano"):
        assert is_fixed(value) is False, value


def test_hyphenated_german_names_still_decline():
    # Wear-and-Go-Perücke 是德语名词短语，照样要变格，不能当成品号。
    assert is_fixed("Wear-and-Go-Perücke") is False


def test_head_word_is_the_first_content_word():
    assert head_word("densidad media-alta") == "densidad"
    assert head_word("Línea de implantación") == "linea"
    assert head_word("malla frontal (13x4)") == "malla"


def test_inflected_forms_count_as_present():
    assert term_present(
        "densidad media-alta",
        "Este modelo tiene densidad media-alta en la parte superior.",
        False,
    )
    assert term_present("densidad media-alta", "viene con densidades medias-altas", False)
    assert term_present("Encaje", "malla frontal de encaje", False)
    assert term_present("Línea de implantación", "con línea de implantación natural", False)
    assert term_present("Spitzenfront", "mit Spitzenfront verarbeitet", False)


def test_wrong_wording_is_not_present():
    assert not term_present("Línea de implantación", "el borde frontal", False)
    assert not term_present("densidad media-alta", "densidad baja", False)
    assert not term_present("densidad media-alta", "viene con densidades medias", False)


def test_codes_must_stay_byte_identical():
    assert term_present("13x4", "Tamaño 13x4 disponible", True)
    assert not term_present("13x4", "Tamaño 13 x 4 disponible", True)


def test_review_passes_when_grammar_inflects_the_term():
    agent = ReviewAgent(length_max=20.0)
    review = agent.review(
        "这款发际线是中密的，戴着很自然，客人很喜欢",
        "La línea de implantación de este modelo es de densidad media-alta.",
        "zh-CN",
        "es",
        [{"source": "中密", "translation": "densidad media-alta"}],
    )
    assert review.passed, review.issues


def test_review_still_flags_a_missing_term():
    agent = ReviewAgent(length_max=20.0)
    review = agent.review(
        "这款发际线是中密的，戴着很自然，客人很喜欢",
        "La línea de implantación de este modelo es muy natural.",
        "zh-CN",
        "es",
        [{"source": "中密", "translation": "densidad media-alta"}],
    )
    assert not review.passed
    assert review.issues[0].type == "term"


def test_german_negation_is_recognised():
    # 「别拧干」译成「wringen Sie sie nicht aus」，以前只认英西的否定词，会误报丢否定。
    agent = ReviewAgent(length_max=20.0)
    review = agent.review(
        "用凉水手洗，别拧干",
        "Mit kaltem Wasser von Hand waschen und nicht auswringen.",
        "zh-CN",
        "de",
    )
    assert review.passed, review.issues
def test_inflected_adjective_still_counts_as_the_same_term():
    assert term_present(
        "Freier Scheitel",
        "der freie Scheitel wird heute vorrangig bearbeitet",
        False,
    )
    assert not term_present(
        "Freier Scheitel",
        "der offene Scheitel wird heute vorrangig bearbeitet",
        False,
    )


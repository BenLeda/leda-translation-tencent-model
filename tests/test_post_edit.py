from app.post_edit import collapse_stacked_values, tidy_german, tidy_spanish


def test_stacked_term_is_collapsed():
    assert (
        collapse_stacked_values(
            "Diese Flat-Tip-Extensions-Flat-Tip-Extensions sind neu.",
            ["Flat-Tip-Extensions"],
        )
        == "Diese Flat-Tip-Extensions sind neu."
    )


def test_german_plural_colour_and_singular_subject():
    assert tidy_german("bei den anderen Farbe") == "bei den anderen Farben"
    assert (
        tidy_german("die Mindestbestellmenge sind 30 Stück")
        == "die Mindestbestellmenge ist 30 Stück"
    )



def test_fronted_object_is_moved_behind_the_verb():
    assert (
        tidy_spanish(
            "Esta cortina genius ahora tenemos stock, precio unitario $99."
        )
        == "Ahora tenemos esta cortina genius en stock, precio unitario $99."
    )


def test_normal_sentence_is_left_alone():
    text = "Tenemos esta cortina en stock."
    assert tidy_spanish(text) == text


def test_duplicated_unit_is_collapsed():
    assert tidy_spanish("solo quedan 20 piezas unidades en stock") == (
        "solo quedan 20 piezas en stock"
    )


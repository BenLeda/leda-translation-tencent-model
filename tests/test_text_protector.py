from app.text_protector import (
    ProtectedText,
    contains_placeholder,
    lock_terms,
    protect_text,
    tighten_cjk_spacing,
)


def test_contains_placeholder_flags_leftover_markers_only():
    assert contains_placeholder("cap [T0] is $199")
    assert contains_placeholder("[G12]")
    assert contains_placeholder("see [E3]")
    # 阿里把 [G3] 译成中文方括号里的汉字加数字，同样算泄漏。
    assert contains_placeholder("微卷，不太[戈3]")
    assert not contains_placeholder("size 13x4, SKU HD-613, [note]")
    assert not contains_placeholder("见第 [1] 条")
    assert not contains_placeholder('product ["LH05"] is in stock')
    assert not contains_placeholder("")


def test_restore_treats_renumbered_marker_as_missing():
    original = "买 1 样品套件，再要 12 色卡"
    protected = protect_text(original)

    # 阿里云会把 [T0] 续号成 [T7]；按表替换对不上，必须报缺失而不是放行。
    mangled = protected.text.replace("[T0]", "[T7]")
    restored, missing = protected.restore(mangled)

    assert "[T7]" in missing
    assert "[T7]" in restored


def test_restore_ignores_bracket_text_when_nothing_was_locked():
    protected = protect_text("customer wrote [T1] in the subject line")

    restored, missing = protected.restore("客户在主题里写了 [T1]")

    assert missing == []
    assert "[T1]" in restored


def test_restore_inserts_space_when_engine_glues_marker_to_word():
    # 机翻吞掉空格：`Línea de implantación[G0]Hemos`。直接替换会拼成一个词。
    protected = ProtectedText("[G0] we did the bleach", {"[G0]": "Hairline"}, frozenset())

    restored, missing = protected.restore("Línea de implantación[G0]Hemos realizado")

    assert missing == []
    assert "implantación Hairline Hemos" in restored


def test_restore_glued_markers_do_not_merge_two_terms():
    protected = ProtectedText(
        "[G0][G1]洗了三次", {"[G0]": "Cliente", "[G1]": "Comentarios"}, frozenset()
    )

    # 机翻把两个相邻标记粘成一个：`[G0][G1] Después`。
    restored, _ = protected.restore("[G0][G1] Después de lavarlo")

    assert "Cliente Comentarios" in restored


def test_restore_keeps_chinese_output_unspaced():
    # 中文译文不加空格：标记还原成「发际线」后应当紧挨后面的字。
    protected = ProtectedText("[G0] we did the bleach", {"[G0]": "发际线"}, frozenset())

    restored, missing = protected.restore("[G0]我们做了漂染")

    assert missing == []
    assert "发际线我们" in restored


def test_protects_and_restores_numbers_dimensions_skus_urls_and_email():
    original = (
        "SKU HD-613 costs $199.50, size 13x4. "
        "See https://example.com/a1 or email sales@example.com."
    )
    protected = protect_text(original)

    assert "HD-613" not in protected.text
    assert "$199.50" not in protected.text
    assert "13x4" not in protected.text
    assert "https://example.com/a1" not in protected.text
    assert "sales@example.com" not in protected.text
    assert len(protected.tokens) == 5

    restored, missing = protected.restore(protected.text)
    assert missing == []
    assert restored == original


def test_reports_a_placeholder_removed_by_the_model():
    protected = protect_text("Wig 13x4")
    restored, missing = protected.restore("假发")
    assert restored == "假发"
    assert missing == protected.placeholders


def test_applies_the_same_number_placeholder_to_a_glossary_term():
    protected = protect_text("This wig is 20 inches long.")
    placeholder = protected.placeholders[0]

    assert protected.apply_to_glossary_value("20 Inches") == f"{placeholder} Inches"
    assert protected.apply_to_glossary_value("20英寸") == f"{placeholder}英寸"


def test_lock_terms_replaces_the_term_and_restores_the_approved_wording():
    protected = protect_text("This HD lace wig is ready.")
    locked_text, locked, remaining = lock_terms(
        protected, [{"source": "HD lace", "translation": "高清蕾丝"}]
    )

    assert "HD lace" not in locked_text.text
    assert remaining == []
    assert locked == [
        {
            "source": "HD lace",
            "translation": "高清蕾丝",
            "locked": True,
            "placeholder": "[G0]",
        }
    ]
    assert locked_text.restore(locked_text.text)[0] == "This 高清蕾丝 wig is ready."


def test_lock_terms_matches_longest_term_first():
    protected = protect_text("Our HD lace is softer than normal lace.")
    locked_text, locked, _ = lock_terms(
        protected,
        [
            {"source": "lace", "translation": "蕾丝"},
            {"source": "HD lace", "translation": "高清蕾丝"},
        ],
    )

    restored = locked_text.restore(locked_text.text)[0]
    assert restored == "Our 高清蕾丝 is softer than normal 蕾丝."
    assert [item["source"] for item in locked] == ["HD lace", "lace"]


def test_lock_terms_respects_word_boundaries_for_latin_terms():
    protected = protect_text("The capacity is large.")
    locked_text, locked, remaining = lock_terms(
        protected, [{"source": "cap", "translation": "发帽"}]
    )

    assert locked == []
    assert remaining == [{"source": "cap", "translation": "发帽"}]
    assert locked_text.text == "The capacity is large."


def test_lock_terms_handles_cjk_substrings():
    protected = protect_text("这款蕾丝网帽今天可以发出。")
    locked_text, locked, _ = lock_terms(
        protected, [{"source": "蕾丝网帽", "translation": "lace cap"}]
    )

    assert locked_text.restore(locked_text.text)[0] == "这款lace cap今天可以发出。"
    assert len(locked) == 1


def test_lock_terms_leaves_text_alone_when_nothing_matches():
    protected = protect_text("Hello there.")
    locked_text, locked, remaining = lock_terms(
        protected, [{"source": "cap", "translation": "发帽"}]
    )

    assert locked_text is protected
    assert locked == []
    assert remaining == [{"source": "cap", "translation": "发帽"}]


def test_missing_locked_token_is_optional_but_numbers_are_not():
    protected = protect_text("Size 20 inches with HD lace.")
    locked_text, _, _ = lock_terms(
        protected, [{"source": "HD lace", "translation": "高清蕾丝"}]
    )

    dropped = locked_text.text.replace("[G0]", "")
    _, missing = locked_text.restore(dropped)
    assert missing == []

    dropped_number = locked_text.text.replace(locked_text.placeholders[0], "")
    _, missing_number = locked_text.restore(dropped_number)
    assert len(missing_number) == 1


def test_tighten_cjk_spacing_closes_gaps_only_inside_chinese():
    assert tighten_cjk_spacing("帽子 的尺寸 可以 调节") == "帽子的尺寸可以调节"
    assert tighten_cjk_spacing("Size 20 英寸 长") == "Size 20 英寸长"


def test_protects_numbers_glued_to_chinese_text():
    protected = protect_text("这款13x4的蕾丝前网，起订量每款20顶。")
    originals = list(protected.tokens.values())

    assert "13x4" in originals
    assert "20" in originals


def test_locks_latin_term_written_next_to_chinese():
    protected = protect_text("这款cap很紧")
    locked, terms, _ = lock_terms(protected, [{"source": "cap", "translation": "发帽"}])

    assert terms == [
        {"source": "cap", "translation": "发帽", "locked": True, "placeholder": "[G0]"}
    ]
    assert locked.restore(locked.text)[0] == "这款发帽很紧"
def test_lock_terms_gives_the_model_only_the_primary_variant():
    protected = protect_text("我们现在有库存")
    _, locked, _ = lock_terms(
        protected, [{"source": "库存", "translation": "Lagerbestand / sofort verfügbar"}]
    )

    assert locked[0]["translation"] == "Lagerbestand"



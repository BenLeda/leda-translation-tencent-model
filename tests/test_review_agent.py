from app.review_agent import ReviewAgent, ReviewIssue


def review(source, translated, source_language, target_language, terms=()):
    return ReviewAgent().review(
        source, translated, source_language, target_language, terms
    )


def test_clean_translation_passes():
    result = review(
        "这款 13x4 报价 199 美元",
        "This 13x4 wig cap costs $199.",
        "zh-CN",
        "en",
        terms=[{"source": "网帽", "translation": "wig cap"}],
    )

    assert result.passed is True
    assert result.issues == ()
    assert result.needs_human is False


def test_german_term_overlap_is_not_double_checked():
    # 「蕾丝边」和「蕾丝」在原文里重叠，译文用了长术语的规范译法就行，
    # 不该再报「蕾丝 未使用 Lace-Basis」。
    result = review(
        "这款假发是蕾丝边的，起订量50顶",
        "Diese Perücke hat eine Lace-Kante, Mindestbestellmenge 50 Stück.",
        "zh-CN",
        "de",
        terms=[
            {"source": "蕾丝边", "translation": "Lace-Kante"},
            {"source": "蕾丝", "translation": "Lace-Basis"},
            {"source": "起订量", "translation": "Mindestbestellmenge"},
        ],
    )

    assert result.passed is True


def test_german_missing_term_is_still_reported():
    result = review(
        "这款假发是蕾丝边的",
        "Diese Perücke hat eine Spitze.",
        "zh-CN",
        "de",
        terms=[{"source": "蕾丝边", "translation": "Lace-Kante"}],
    )

    assert result.passed is False
    assert [issue.type for issue in result.issues] == ["term"]


def test_dropped_entity_is_flagged_and_needs_human():
    result = review(
        "这款 13x4 报价 199 美元",
        "This wig cap is available now.",
        "zh-CN",
        "en",
    )

    assert result.passed is False
    assert "entity" in result.issue_types
    assert result.needs_human is True
    assert any("199" in issue.detail for issue in result.issues)


def test_currency_rewrite_still_counts_as_preserved():
    result = review("报价 $199", "The price is 199 USD.", "zh-CN", "en")

    assert result.passed is True


def test_untranslated_term_gets_a_deterministic_fix():
    result = review(
        "这款网帽的密度是多少",
        "This 网帽 density?",
        "zh-CN",
        "en",
        terms=[{"source": "网帽", "translation": "wig cap"}],
    )

    term_issues = [issue for issue in result.issues if issue.type == "term"]
    assert len(term_issues) == 1
    assert term_issues[0].fix == {"find": "网帽", "replace": "wig cap"}
    assert result.needs_human is False


def test_missing_term_without_leak_needs_human():
    result = review(
        "这款网帽的密度是多少",
        "What is the density of this hat?",
        "zh-CN",
        "en",
        terms=[{"source": "网帽", "translation": "wig cap"}],
    )

    term_issues = [issue for issue in result.issues if issue.type == "term"]
    assert len(term_issues) == 1
    assert term_issues[0].fix is None
    assert result.needs_human is True


def test_term_with_multiple_variants_matches_any_variant():
    result = review(
        "这批货是高清蕾丝",
        "This batch uses 高清花边.",
        "zh-CN",
        "zh-CN",
        terms=[{"source": "HD lace", "translation": "高清蕾丝 / 高清花边"}],
    )

    assert "term" not in result.issue_types


def test_dropped_negation_is_semantic_issue():
    result = review(
        "这个价格不包含运费",
        "This price includes shipping.",
        "zh-CN",
        "en",
    )

    assert "semantic" in result.issue_types
    assert any(issue.code == "negation_lost" for issue in result.issues)


def test_english_negative_contractions_are_not_reported_as_lost_negation():
    translations = [
        "We haven't received your payment yet.",
        "We haven’t received your payment yet.",
        "She hasn't received the parcel.",
        "We didn't receive the payment.",
        "The parcel wasn't delivered.",
        "The samples weren't sent.",
        "We wouldn't promise that.",
        "We couldn't receive it.",
        "This shouldn't be charged.",
    ]

    for translated in translations:
        result = review(
            "我们还没有收到你的付款",
            translated,
            "zh-CN",
            "en",
        )
        assert "semantic" not in result.issue_types, translated


def test_promise_added_is_flagged_and_needs_human():
    result = review(
        "这款有现货",
        "This one is in stock and we guarantee free shipping.",
        "zh-CN",
        "en",
    )

    assert "promise" in result.issue_types
    assert result.needs_human is True
    promise = [issue for issue in result.issues if issue.type == "promise"][0]
    assert promise.severity == "critical"


def test_promise_already_in_source_is_not_reported():
    result = review(
        "我们保证质量",
        "We guarantee the quality of this wig.",
        "zh-CN",
        "en",
    )

    assert "promise" not in result.issue_types


def test_length_ratio_out_of_range():
    source = "这款蕾丝前网假发是十三乘四的尺寸密度一百五长度二十英寸现货可以当天发出"
    result = review(source, "Okay.", "zh-CN", "en")

    assert "length" in result.issue_types


def test_echo_translation_is_flagged():
    result = review("Hello there", "Hello there", "en", "zh-CN")

    assert "echo" in result.issue_types


def test_disabled_reviewer_always_passes():
    result = ReviewAgent(enabled=False).review(
        "这款 13x4 报价 199 美元", "nothing here", "zh-CN", "en"
    )

    assert result.passed is True
    assert result.issues == ()


def test_added_number_is_fabrication_not_silent_rewrite():
    result = review(
        "这款 13x4 有现货",
        "This 13x4 wig is in stock for $20.",
        "zh-CN",
        "en",
    )

    fabrication = [issue for issue in result.issues if issue.type == "fabrication"]
    assert len(fabrication) == 1
    assert fabrication[0].code == "entity_added"
    assert fabrication[0].severity == "critical"
    assert fabrication[0].evidence == "$20"
    assert result.needs_human is True
    assert fabrication[0].fix is None


def test_equivalent_currency_rewrite_does_not_look_fabricated():
    result = review("报价 199 美元", "Price is 199 USD.", "zh-CN", "en")

    assert "fabrication" not in result.issue_types
    assert result.passed is True


def test_added_url_is_fabrication():
    result = review(
        "订购链接发给你",
        "I will send the order link now.",
        "zh-CN",
        "en",
    )
    assert "fabrication" not in result.issue_types

    result = review(
        "有现货",
        "It is in stock at https://invented.example.",
        "zh-CN",
        "en",
    )
    assert any(issue.code == "entity_added" for issue in result.issues)


def test_forbidden_translation_is_automatically_replaced():
    result = review(
        "这款网帽很紧",
        "This hair net is tight.",
        "zh-CN",
        "en",
        terms=[
            {
                "source": "网帽",
                "translation": "wig cap",
                "forbidden_translations": ["hair net"],
            }
        ],
    )

    issue = [item for item in result.issues if item.code == "term_forbidden"][0]
    assert issue.fix == {"find": "hair net", "replace": "wig cap"}
    fixed, remaining = ReviewAgent().apply_term_fixes("This hair net is tight.", [issue])
    assert fixed == "This wig cap is tight."
    assert remaining == []


def test_review_dict_exposes_language_evidence_and_severity():
    result = review(
        "这款 13x4 报价 199 美元",
        "This wig cap is available now.",
        "zh-CN",
        "en",
    )

    data = result.to_dict()
    missing = [issue for issue in data["issues"] if issue["code"] == "entity_missing"]
    assert missing
    assert missing[0]["severity"] == "critical"
    assert missing[0]["evidence"]


def test_apply_term_fixes_replaces_and_drops_fixed_issue():
    agent = ReviewAgent()
    issue = ReviewIssue(
        type="term",
        code="term_untranslated",
        detail="术语未翻译",
        fix={"find": "网帽", "replace": "wig cap"},
    )

    text, remaining = agent.apply_term_fixes("This 网帽 is 13x4.", [issue])

    assert text == "This wig cap is 13x4."
    assert remaining == []


def test_apply_term_fixes_keeps_issue_when_nothing_matched():
    agent = ReviewAgent()
    issue = ReviewIssue(
        type="term",
        code="term_untranslated",
        detail="术语未翻译",
        fix={"find": "网帽", "replace": "wig cap"},
    )

    text, remaining = agent.apply_term_fixes("This hat is 13x4.", [issue])

    assert text == "This hat is 13x4."
    assert remaining == [issue]

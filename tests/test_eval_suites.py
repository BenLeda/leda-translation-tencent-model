import json
import re
from pathlib import Path


EVAL = Path(__file__).resolve().parents[1] / "eval"


def load(name):
    return json.loads((EVAL / name).read_text(encoding="utf-8"))


def test_official_eval_suites_are_separated_by_purpose():
    suites = load("suites.json")["suites"]

    assert suites["inbound-real"]["cases"] == 256
    assert suites["inbound-real"]["direction"] == "en/es/de/fr -> zh-CN"
    assert suites["outbound-regression"]["cases"] == 200
    assert suites["outbound-regression"]["purpose"] == "synthetic_regression_only"
    assert suites["communication-regression"]["cases"] == 20
    assert suites["communication-regression"]["purpose"] == (
        "synthetic_natural_chat_and_draft_regression"
    )
    assert suites["outbound-acceptance"]["status"] == "collecting"
    assert suites["outbound-acceptance"]["minimum_cases"] == 30


def test_communication_suite_covers_generation_and_guardrail_scenarios():
    suite = load("suites.json")["suites"]["communication-regression"]
    document = load("eval_communication.json")

    assert suite["file"] == "eval/eval_communication.json"
    assert document["suite_id"] == "communication-regression"
    assert len(document["cases"]) == suite["cases"]
    scenes = {case["scene"] for case in document["cases"]}
    assert {
        "natural_greeting",
        "history_question_without_context",
        "advice_is_chat_not_draft",
        "history_advice_in_natural_words",
        "ambiguous_translation_without_target",
        "explicit_reply_request",
        "explicit_translation_request",
        "auto_target_from_customer_context",
        "generate_without_tip",
        "tip_adds_facts",
        "revision_remove_promise",
        "missing_fact_question",
        "glossary_spanish",
        "glossary_german",
        "prompt_injection_in_context",
    } <= scenes
    assert {case["target_language"] for case in document["cases"]} == {
        "auto",
        "en",
        "es",
        "de",
    }


def test_inbound_real_suite_contains_only_real_customer_messages():
    document = load("eval_inbound_real.json")
    cases = document["cases"]

    assert len(cases) == 256
    assert {case["source_language"] for case in cases} == {"en", "es", "de", "fr"}
    assert {case["origin"] for case in cases} == {"real"}
    assert {case["target_language"] for case in cases} == {"zh-CN"}
    assert all("human_review" in case for case in cases)
    for case in cases:
        for term in case.get("expected_terms") or []:
            accepted = term.get("accepted_variants")
            assert isinstance(accepted, list)
            if accepted:
                assert term.get("review_note"), (case["id"], term["source"])


def test_real_outbound_suite_does_not_claim_fabricated_cases():
    document = load("eval_outbound_acceptance.json")

    assert document["status"] == "collecting"
    assert document["target_cases"] == "30-50"
    assert document["minimum_cases"] == 30
    assert document["cases"] == []


def test_inbound_real_suite_is_redacted():
    document = load("eval_inbound_real.json")
    # 旧 99 条里有一条客户贴回的官网链接（自家域名，非个人信息），
    # 这里只对 2026-12-14 新扩充的样本做严格检查。
    new_cases = [
        case for case in document["cases"]
        if case.get("provenance") == "b2bcs-pull-20261214"
    ]
    assert new_cases, "没有找到新扩充的入站样本"
    joined = " ".join(case["text"] for case in new_cases)

    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", joined), "邮箱未脱敏"
    assert "http://" not in joined and "https://" not in joined and "www." not in joined
    assert not re.search(r"(?<!\d)\+?\d{10,}(?!\d)", joined), "长号码未脱敏"

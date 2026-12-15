import json
from pathlib import Path


EVAL = Path(__file__).resolve().parents[1] / "eval"


def load(name):
    return json.loads((EVAL / name).read_text(encoding="utf-8"))


def test_official_eval_suites_are_separated_by_purpose():
    suites = load("suites.json")["suites"]

    assert suites["inbound-real"]["cases"] == 99
    assert suites["inbound-real"]["direction"] == "en/es/fr -> zh-CN"
    assert suites["outbound-regression"]["cases"] == 200
    assert suites["outbound-regression"]["purpose"] == "synthetic_regression_only"
    assert suites["outbound-acceptance"]["status"] == "collecting"
    assert suites["outbound-acceptance"]["minimum_cases"] == 30


def test_inbound_real_suite_contains_only_real_customer_messages():
    document = load("eval_inbound_real.json")
    cases = document["cases"]

    assert len(cases) == 99
    assert {case["source_language"] for case in cases} == {"en", "es", "fr"}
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

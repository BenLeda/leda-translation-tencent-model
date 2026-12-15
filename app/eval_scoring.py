from __future__ import annotations

from app.term_forms import is_fixed, term_present


def _candidate_terms(term: dict) -> list[str]:
    values: list[str] = []
    for key in ("variants", "accepted_variants"):
        for value in term.get(key) or []:
            value = str(value).strip()
            if value and value not in values:
                values.append(value)
    if not values:
        fallback = str(term.get("translation") or "").strip()
        if fallback:
            values.append(fallback)
    return values


def term_matches(term: dict, translated_text: str) -> bool:
    """Match one glossary expectation, accepting reviewed equivalents."""
    return any(
        term_present(candidate, translated_text, is_fixed(candidate))
        for candidate in _candidate_terms(term)
    )


def _covered_by_longer_term(term: dict, terms: list[dict], translated_text: str) -> bool:
    source = str(term.get("source") or "").strip().casefold()
    if not source:
        return False
    for other in terms:
        longer_source = str(other.get("source") or "").strip()
        folded = longer_source.casefold()
        if (
            longer_source
            and folded != source
            and source in folded
            and len(longer_source) > len(str(term.get("source") or ""))
            and term_matches(other, translated_text)
        ):
            return True
    return False


def score_expected_terms(expected_terms: list[dict], translated_text: str) -> dict:
    """Score terms without double-counting a shorter term inside a longer one.

    The production reviewer deliberately suppresses a short term when a longer
    locked term covers it. Evaluation must use the same rule or it reports
    "Lace" as missing even when "Lace Front" was translated correctly.
    Strict hits still remain available for diagnosing exact glossary wording.
    """
    strict_hits: list[str] = []
    strict_missing: list[str] = []
    covered: list[str] = []
    missing: list[str] = []
    details: list[dict] = []

    for term in expected_terms:
        source = str(term.get("source") or "").strip()
        if not source:
            continue
        if term_matches(term, translated_text):
            strict_hits.append(source)
            status = "hit"
        else:
            strict_missing.append(source)
            if _covered_by_longer_term(term, expected_terms, translated_text):
                covered.append(source)
                status = "covered_by_longer"
            else:
                missing.append(source)
                status = "missing"
        details.append(
            {
                "source": source,
                "status": status,
                "candidates": _candidate_terms(term),
            }
        )

    total = len(strict_hits) + len(covered) + len(missing)
    return {
        "terms_total": total,
        "strict_hit_count": len(strict_hits),
        "covered_count": len(covered),
        "hit_count": len(strict_hits) + len(covered),
        "strict_hits": strict_hits,
        "strict_missing_terms": strict_missing,
        "covered_terms": covered,
        "missing_terms": missing,
        "details": details,
    }

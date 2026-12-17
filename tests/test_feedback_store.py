import sqlite3

from app.feedback_store import FeedbackStore, is_edited


def _record(store, request_id="req-00000001", **overrides):
    fields = dict(
        request_id=request_id,
        caller="ops1",
        endpoint="/v1/translate",
        source_language="zh-CN",
        target_language="en",
        source_text="这款有现货吗",
        translated_text="Is this in stock?",
        detected_language="zh-CN",
        glossary_terms=[{"source": "现货", "translation": "in stock"}],
        warnings=[],
        review={"passed": False, "issues": [{"type": "semantic"}]},
        needs_human=True,
        model="hy-mt3-pro",
        latency_ms=1200,
        cost_cny=0.0001,
        tokens_in=100,
        tokens_out=20,
    )
    fields.update(overrides)
    store.record_translation(**fields)


def test_is_edited_ignores_whitespace_only():
    assert is_edited("Is this in stock?", "  Is this in stock?\n") is False
    assert is_edited("Is this in stock?", "Is it in stock?") is True


def test_sent_text_is_compared_against_model_output(tmp_path):
    store = FeedbackStore(tmp_path / "feedback.db")
    _record(store, request_id="req-00000002")

    same = store.record_sent(request_id="req-00000002", sent_text="Is this in stock?", caller="ops1")
    assert same == {"request_id": "req-00000002", "recorded": True, "edited": False}

    changed = store.record_sent(
        request_id="req-00000002", sent_text="Is this item in stock?", caller="ops1"
    )
    assert changed["edited"] is True

    item = store.recent(limit=5)[0]
    assert item["edited"] == 1
    assert item["sent_text"] == "Is this item in stock?"
    assert item["review_details"] == [{"type": "semantic"}]


def test_unknown_request_id_is_still_logged_but_marked_unrecorded(tmp_path):
    store = FeedbackStore(tmp_path / "feedback.db")
    outcome = store.record_sent(request_id="req-unknown", sent_text="Hello", caller="ops1")
    assert outcome["recorded"] is False


def test_feedback_stats_aggregates_counts_and_reasons(tmp_path):
    store = FeedbackStore(tmp_path / "feedback.db")
    _record(store, request_id="req-00000003")
    _record(store, request_id="req-00000004", caller="ops2")
    store.record_sent(request_id="req-00000003", sent_text="Is this in stock?", caller="ops1")
    store.record_sent(request_id="req-00000004", sent_text="Do you have stock?", caller="ops2")
    store.record_feedback(
        request_id="req-00000004", verdict="bad", reasons=["term", "tone", "bogus"],
        comment="语气太硬", corrected_text="Do you have any stock?", caller="ops2",
    )
    store.record_feedback(request_id="req-00000003", verdict="good", caller="ops1")

    stats = store.stats(days=7)
    assert stats["translations"] == 2
    assert stats["sent"] == 2
    assert stats["edited"] == 1
    assert stats["edit_rate"] == 50.0
    assert stats["feedback"] == {"good": 1, "bad": 1}
    assert stats["bad_reasons"] == {"term": 1, "tone": 1}
    assert stats["by_caller"] == {"ops1": 1, "ops2": 1}
    assert stats["needs_human"] == 2
    assert stats["review_failed"] == 2


def test_recent_can_filter_bad_and_edited(tmp_path):
    store = FeedbackStore(tmp_path / "feedback.db")
    _record(store, request_id="req-00000005")
    _record(store, request_id="req-00000006")
    store.record_sent(request_id="req-00000006", sent_text="Different text", caller="ops1")
    store.record_feedback(request_id="req-00000005", verdict="good", caller="ops1")
    store.record_feedback(request_id="req-00000006", verdict="bad", reasons=["meaning"], caller="ops1")

    bad = store.recent(verdict="bad")
    assert [item["request_id"] for item in bad] == ["req-00000006"]
    assert bad[0]["feedback_reasons"] == ["meaning"]
    assert [item["request_id"] for item in store.recent(only_edited=True)] == ["req-00000006"]


def test_diagnostic_is_kept_only_for_bad_feedback_and_expires(tmp_path):
    db_path = tmp_path / "feedback.db"
    store = FeedbackStore(db_path)
    _record(store, request_id="req-diag-0001")
    _record(store, request_id="req-diag-0002")

    payload = {
        "sales_input": "跟她说黑色有货",
        "canonical_zh": "黑色有现货。",
        "conversation_context": [
            {"sender": "customer", "text": "Black?", "sent_at": "10:01"}
        ],
    }
    store.record_feedback(
        request_id="req-diag-0001", verdict="bad", diagnostic=payload, caller="ops1"
    )
    store.record_feedback(
        request_id="req-diag-0002", verdict="good", diagnostic=payload, caller="ops1"
    )

    items = {item["request_id"]: item for item in store.recent(limit=5)}
    assert items["req-diag-0001"]["diagnostic"]["sales_input"] == "跟她说黑色有货"
    assert items["req-diag-0002"]["diagnostic"] is None

    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE feedback_diagnostics SET created_at = ? WHERE request_id = ?",
            ("2000-01-01T00:00:00+00:00", "req-diag-0001"),
        )
    store.record_feedback(
        request_id="req-diag-0002",
        verdict="bad",
        diagnostic={"sales_input": "新反馈", "conversation_context": []},
        caller="ops1",
    )
    with sqlite3.connect(db_path) as conn:
        remaining = conn.execute(
            "SELECT request_id FROM feedback_diagnostics ORDER BY request_id"
        ).fetchall()
    assert remaining == [("req-diag-0002",)]

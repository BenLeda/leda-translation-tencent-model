"""翻译与运营反馈落库（SQLite）。

运营在浏览器扩展/页面里每翻一句，服务端就把原文、译文、命中术语、review 结果、
耗时、费用和调用人记下来；运营点「可以 / 有问题」或把改过的文本发出去，再写回同
一条记录。所有写入都是 best-effort：数据库出错只记日志，不能影响翻译本身。

数据库文件只在服务器/本地，不进仓库。默认 ``data/feedback.db``。
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


logger = logging.getLogger(__name__)

FEEDBACK_REASONS = ("term", "tone", "meaning", "omission", "grammar", "other")
VERDICTS = ("good", "bad")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS translations (
    request_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    caller TEXT NOT NULL DEFAULT '',
    endpoint TEXT NOT NULL DEFAULT '',
    source_language TEXT NOT NULL DEFAULT '',
    detected_language TEXT NOT NULL DEFAULT '',
    target_language TEXT NOT NULL DEFAULT '',
    source_text TEXT NOT NULL DEFAULT '',
    translated_text TEXT NOT NULL DEFAULT '',
    glossary_terms TEXT NOT NULL DEFAULT '[]',
    warnings TEXT NOT NULL DEFAULT '[]',
    review_passed INTEGER,
    review_issues INTEGER,
    review_details TEXT NOT NULL DEFAULT '[]',
    needs_human INTEGER NOT NULL DEFAULT 0,
    model TEXT NOT NULL DEFAULT '',
    latency_ms INTEGER NOT NULL DEFAULT 0,
    cost_cny REAL NOT NULL DEFAULT 0,
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    sent_text TEXT,
    sent_at TEXT,
    edited INTEGER,
    feedback_verdict TEXT,
    feedback_reasons TEXT NOT NULL DEFAULT '[]',
    feedback_comment TEXT NOT NULL DEFAULT '',
    feedback_corrected_text TEXT NOT NULL DEFAULT '',
    feedback_at TEXT
);

CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL,
    verdict TEXT NOT NULL,
    reasons TEXT NOT NULL DEFAULT '[]',
    comment TEXT NOT NULL DEFAULT '',
    corrected_text TEXT NOT NULL DEFAULT '',
    caller TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sent_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL,
    sent_text TEXT NOT NULL,
    edited INTEGER NOT NULL DEFAULT 0,
    caller TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS feedback_diagnostics (
    request_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_feedback_request ON feedback(request_id);
CREATE INDEX IF NOT EXISTS idx_sent_request ON sent_events(request_id);
CREATE INDEX IF NOT EXISTS idx_translations_created ON translations(created_at);
CREATE INDEX IF NOT EXISTS idx_feedback_diagnostics_created ON feedback_diagnostics(created_at);
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _norm(text: str) -> str:
    return " ".join((text or "").split())


def is_edited(translated_text: str, sent_text: str) -> bool:
    """实际发出去的文本和模型译文是否不同（忽略空白差异）。"""
    return _norm(translated_text) != _norm(sent_text)


class FeedbackStore:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(translations)")
            }
            if "review_details" not in columns:
                conn.execute(
                    "ALTER TABLE translations "
                    "ADD COLUMN review_details TEXT NOT NULL DEFAULT '[]'"
                )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    # ------------------------------------------------------------------ 写
    def record_translation(
        self,
        *,
        request_id: str,
        caller: str = "",
        endpoint: str = "",
        source_language: str = "",
        target_language: str = "",
        source_text: str = "",
        translated_text: str = "",
        detected_language: str = "",
        glossary_terms: list[dict] | None = None,
        warnings: list[str] | None = None,
        review: dict[str, Any] | None = None,
        review_passed: bool | None = None,
        review_issues: int | None = None,
        needs_human: bool = False,
        model: str = "",
        latency_ms: int = 0,
        cost_cny: float = 0.0,
        tokens_in: int = 0,
        tokens_out: int = 0,
    ) -> None:
        review = review or {}
        review_details = review.get("issues")
        if not isinstance(review_details, list):
            review_details = []
        if review_passed is None:
            review_passed = review.get("passed")
        if review_issues is None:
            review_issues = len(review_details) if "issues" in review else None
        if review_passed is None and review_issues is None:
            review_passed = review_issues = None
        created_at = _now_iso()
        try:
            with self._lock, self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO translations (
                        request_id, created_at, caller, endpoint, source_language,
                        detected_language, target_language, source_text, translated_text,
                        glossary_terms, warnings, review_passed, review_issues, needs_human,
                        review_details, model, latency_ms, cost_cny, tokens_in, tokens_out
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(request_id) DO UPDATE SET
                        caller=excluded.caller, endpoint=excluded.endpoint,
                        source_language=excluded.source_language,
                        detected_language=excluded.detected_language,
                        target_language=excluded.target_language,
                        source_text=excluded.source_text, translated_text=excluded.translated_text,
                        glossary_terms=excluded.glossary_terms, warnings=excluded.warnings,
                        review_passed=excluded.review_passed, review_issues=excluded.review_issues,
                        review_details=excluded.review_details,
                        needs_human=excluded.needs_human, model=excluded.model,
                        latency_ms=excluded.latency_ms, cost_cny=excluded.cost_cny,
                        tokens_in=excluded.tokens_in, tokens_out=excluded.tokens_out
                    """,
                    (
                        request_id, created_at, caller, endpoint, source_language,
                        detected_language, target_language, source_text, translated_text,
                        json.dumps(glossary_terms or [], ensure_ascii=False),
                        json.dumps(warnings or [], ensure_ascii=False),
                        None if review_passed is None else int(bool(review_passed)),
                        review_issues, int(bool(needs_human)),
                        json.dumps(review_details, ensure_ascii=False), model, int(latency_ms),
                        float(cost_cny), int(tokens_in), int(tokens_out),
                    ),
                )
        except Exception:  # noqa: BLE001 - 落库失败不能影响翻译响应
            logger.exception("记录翻译失败 request_id=%s", request_id)

    def record_sent(self, *, request_id: str, sent_text: str, caller: str = "") -> dict:
        """记录运营实际发出去的文本（扩展从聊天窗口抓回来的）。"""
        sent_text = sent_text or ""
        edited = True
        known = False
        try:
            with self._lock, self._connect() as conn:
                row = conn.execute(
                    "SELECT translated_text FROM translations WHERE request_id = ?",
                    (request_id,),
                ).fetchone()
                if row is not None:
                    known = True
                    edited = is_edited(row["translated_text"], sent_text)
                    conn.execute(
                        "UPDATE translations SET sent_text = ?, sent_at = ?, edited = ? "
                        "WHERE request_id = ?",
                        (sent_text, _now_iso(), int(edited), request_id),
                    )
                conn.execute(
                    "INSERT INTO sent_events (request_id, sent_text, edited, caller, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (request_id, sent_text, int(edited), caller, _now_iso()),
                )
        except Exception:  # noqa: BLE001
            logger.exception("记录实际发送失败 request_id=%s", request_id)
        return {"request_id": request_id, "recorded": known, "edited": bool(edited)}

    def record_feedback(
        self,
        *,
        request_id: str,
        verdict: str,
        reasons: list[str] | None = None,
        comment: str = "",
        corrected_text: str = "",
        caller: str = "",
        diagnostic: dict[str, Any] | None = None,
    ) -> None:
        reasons = [reason for reason in (reasons or []) if reason in FEEDBACK_REASONS]
        now = _now_iso()
        diagnostic_json = (
            json.dumps(diagnostic, ensure_ascii=False, separators=(",", ":"))
            if verdict == "bad" and diagnostic
            else ""
        )
        try:
            with self._lock, self._connect() as conn:
                conn.execute(
                    "INSERT INTO feedback (request_id, verdict, reasons, comment, corrected_text, "
                    "caller, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        request_id,
                        verdict,
                        json.dumps(reasons, ensure_ascii=False),
                        comment or "",
                        corrected_text or "",
                        caller,
                        now,
                    ),
                )
                conn.execute(
                    "UPDATE translations SET feedback_verdict = ?, feedback_reasons = ?, "
                    "feedback_comment = ?, feedback_corrected_text = ?, feedback_at = ? "
                    "WHERE request_id = ?",
                    (
                        verdict,
                        json.dumps(reasons, ensure_ascii=False),
                        comment or "",
                        corrected_text or "",
                        now,
                        request_id,
                    ),
                )
                if diagnostic_json:
                    cutoff = (
                        datetime.now(timezone.utc) - timedelta(days=30)
                    ).isoformat(timespec="seconds")
                    conn.execute(
                        "DELETE FROM feedback_diagnostics WHERE created_at < ?",
                        (cutoff,),
                    )
                    conn.execute(
                        "INSERT INTO feedback_diagnostics "
                        "(request_id, payload, created_at) VALUES (?, ?, ?) "
                        "ON CONFLICT(request_id) DO UPDATE SET "
                        "payload=excluded.payload, created_at=excluded.created_at",
                        (request_id, diagnostic_json, now),
                    )
        except Exception:  # noqa: BLE001
            logger.exception("记录反馈失败 request_id=%s", request_id)

    # ------------------------------------------------------------------ 读
    def stats(self, days: int = 7) -> dict:
        days = max(1, min(int(days), 365))
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT COUNT(*) AS total, "
                    "SUM(CASE WHEN sent_at IS NOT NULL THEN 1 ELSE 0 END) AS sent, "
                    "SUM(CASE WHEN edited = 1 THEN 1 ELSE 0 END) AS edited, "
                    "SUM(CASE WHEN needs_human = 1 THEN 1 ELSE 0 END) AS needs_human, "
                    "SUM(CASE WHEN review_passed = 0 THEN 1 ELSE 0 END) AS review_failed "
                    "FROM translations WHERE created_at >= ?",
                    (since,),
                ).fetchone()
                verdicts = {
                    r["verdict"]: r["n"]
                    for r in conn.execute(
                        "SELECT verdict, COUNT(*) AS n FROM feedback WHERE created_at >= ? GROUP BY verdict",
                        (since,),
                    )
                }
                reasons: dict[str, int] = {}
                for r in conn.execute(
                    "SELECT reasons FROM feedback WHERE created_at >= ? AND verdict = 'bad'",
                    (since,),
                ):
                    for reason in json.loads(r["reasons"] or "[]"):
                        reasons[reason] = reasons.get(reason, 0) + 1
                callers = {
                    r["caller"] or "unknown": r["n"]
                    for r in conn.execute(
                        "SELECT caller, COUNT(*) AS n FROM translations WHERE created_at >= ? "
                        "GROUP BY caller ORDER BY n DESC",
                        (since,),
                    )
                }
        except Exception:  # noqa: BLE001
            logger.exception("读取统计失败")
            return {"days": days, "error": "stats_unavailable"}

        total = int(row["total"] or 0)
        sent = int(row["sent"] or 0)
        edited = int(row["edited"] or 0)
        return {
            "days": days,
            "translations": total,
            "sent": sent,
            "edited": edited,
            "edit_rate": round(edited / sent * 100, 1) if sent else 0.0,
            "accept_rate": round((sent - edited) / sent * 100, 1) if sent else 0.0,
            "needs_human": int(row["needs_human"] or 0),
            "review_failed": int(row["review_failed"] or 0),
            "feedback": {"good": int(verdicts.get("good", 0)), "bad": int(verdicts.get("bad", 0))},
            "bad_reasons": reasons,
            "by_caller": callers,
        }

    def recent(self, limit: int = 50, verdict: str | None = None, only_edited: bool = False) -> list[dict]:
        limit = max(1, min(int(limit), 500))
        sql = (
            "SELECT request_id, created_at, caller, endpoint, source_language, target_language, "
            "source_text, translated_text, sent_text, edited, feedback_verdict, feedback_reasons, "
            "feedback_comment, feedback_corrected_text, needs_human, review_passed, review_issues, "
            "review_details "
            "FROM translations WHERE 1=1"
        )
        params: list[Any] = []
        if verdict:
            sql += " AND feedback_verdict = ?"
            params.append(verdict)
        if only_edited:
            sql += " AND edited = 1"
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        try:
            with self._connect() as conn:
                rows = conn.execute(sql, params).fetchall()
                request_ids = [row["request_id"] for row in rows]
                diagnostics: dict[str, dict[str, Any]] = {}
                if request_ids:
                    placeholders = ",".join("?" for _ in request_ids)
                    diag_rows = conn.execute(
                        "SELECT request_id, payload FROM feedback_diagnostics "
                        f"WHERE request_id IN ({placeholders})",
                        request_ids,
                    ).fetchall()
                    for diag in diag_rows:
                        try:
                            parsed = json.loads(diag["payload"] or "{}")
                        except (TypeError, ValueError):
                            parsed = {}
                        diagnostics[diag["request_id"]] = (
                            parsed if isinstance(parsed, dict) else {}
                        )
        except Exception:  # noqa: BLE001
            logger.exception("读取最近记录失败")
            return []
        items = []
        for row in rows:
            item = dict(row)
            item["feedback_reasons"] = json.loads(item.get("feedback_reasons") or "[]")
            item["review_details"] = json.loads(item.get("review_details") or "[]")
            item["diagnostic"] = diagnostics.get(item["request_id"])
            items.append(item)
        return items

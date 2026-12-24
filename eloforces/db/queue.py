"""Upsolve/review queue, combined notes queries, and problem blacklist."""

from __future__ import annotations

import time
from typing import Any


class QueueMixin:
    def add_upsolve(
        self,
        handle: str,
        contest_id: int,
        index: str,
        name: str,
        rating: int,
        tags: str,
        reason: str = "timeout",
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """INSERT INTO upsolve_queue
                   (handle, contest_id, problem_index, problem_name, problem_rating, tags, added_at, reason)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(handle, contest_id, problem_index) DO UPDATE SET
                     reason=excluded.reason, resolved_at=NULL""",
                (handle, contest_id, index, name, rating, tags, int(time.time()), reason),
            )

    def list_upsolve(self, handle: str, include_resolved: bool = False) -> list[dict[str, Any]]:
        where = "WHERE u.handle=?"
        if not include_resolved:
            where += " AND u.resolved_at IS NULL"
        sql = f"""
            SELECT u.*,
                   COALESCE(
                       NULLIF(u.notes, ''),
                       (SELECT m.notes FROM matches m
                        WHERE m.handle=u.handle AND m.contest_id=u.contest_id
                          AND m.problem_index=u.problem_index AND m.notes != ''
                        ORDER BY m.started_at DESC LIMIT 1),
                       ''
                   ) AS display_notes
            FROM upsolve_queue u
            {where}
            ORDER BY u.added_at DESC
        """
        with self.connect() as conn:
            return [dict(r) for r in conn.execute(sql, (handle,)).fetchall()]

    def update_upsolve_notes(self, handle: str, contest_id: int, index: str, notes: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "UPDATE upsolve_queue SET notes=? WHERE handle=? AND contest_id=? AND problem_index=?",
                (notes, handle, contest_id, index),
            )
            return cur.rowcount > 0

    def list_notes(self, handle: str, limit: int = 50) -> list[dict[str, Any]]:
        """Return all takeaway notes saved from duels and upsolve reviews, newest first."""
        sql = """
            SELECT 'duel' AS source, contest_id, problem_index, problem_name, problem_rating,
                   outcome AS status, started_at AS ts, notes
            FROM matches
            WHERE handle=? AND notes != ''
            UNION ALL
            SELECT 'review' AS source, contest_id, problem_index, problem_name, problem_rating,
                   CASE WHEN resolved_at IS NOT NULL THEN 'resolved' ELSE reason END AS status,
                   COALESCE(resolved_at, added_at) AS ts, notes
            FROM upsolve_queue
            WHERE handle=? AND notes != ''
            ORDER BY ts DESC
            LIMIT ?
        """
        with self.connect() as conn:
            return [dict(r) for r in conn.execute(sql, (handle, handle, limit)).fetchall()]

    def resolve_upsolve(
        self, handle: str, contest_id: int, index: str, *, editorial_used: bool = False, notes: str = ""
    ) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                """UPDATE upsolve_queue
                   SET resolved_at=?, editorial_used=?, notes=CASE WHEN ?!='' THEN ? ELSE notes END
                   WHERE handle=? AND contest_id=? AND problem_index=?""",
                (int(time.time()), 1 if editorial_used else 0, notes, notes, handle, contest_id, index),
            )
            return cur.rowcount > 0

    def remove_upsolve(self, handle: str, contest_id: int, index: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM upsolve_queue WHERE handle=? AND contest_id=? AND problem_index=?",
                (handle, contest_id, index),
            )
            return cur.rowcount > 0

    def add_blacklist(self, handle: str, contest_id: int, index: str, reason: str = "") -> None:
        with self.connect() as conn:
            conn.execute(
                """INSERT INTO blacklist (handle, contest_id, problem_index, reason, added_at)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(handle, contest_id, problem_index) DO UPDATE SET reason=excluded.reason""",
                (handle, contest_id, index, reason, int(time.time())),
            )

    def remove_blacklist(self, handle: str, contest_id: int, index: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM blacklist WHERE handle=? AND contest_id=? AND problem_index=?",
                (handle, contest_id, index),
            )
            return cur.rowcount > 0

    def list_blacklist(self, handle: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            return [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM blacklist WHERE handle=? ORDER BY added_at DESC", (handle,)
                ).fetchall()
            ]

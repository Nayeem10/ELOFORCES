"""Match recording, notes updates, and chronological appeal recalculation."""

from __future__ import annotations

from typing import Any


class MatchesMixin:
    def record_match(self, data: dict[str, Any]) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """INSERT INTO matches
                   (handle, contest_id, problem_index, problem_name, problem_rating, tags,
                    mode, started_at, ended_at, time_limit_sec, outcome, wa_count, hints_used,
                    rating_before, rating_after, rated, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    data["handle"],
                    data["contest_id"],
                    data["problem_index"],
                    data["problem_name"],
                    data["problem_rating"],
                    data.get("tags", ""),
                    data["mode"],
                    data["started_at"],
                    data.get("ended_at"),
                    data["time_limit_sec"],
                    data["outcome"],
                    data.get("wa_count", 0),
                    data.get("hints_used", 0),
                    data["rating_before"],
                    data["rating_after"],
                    1 if data.get("rated", True) else 0,
                    data.get("notes", ""),
                ),
            )
            return int(cur.lastrowid)

    def update_match_notes(self, match_id: int, notes: str) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE matches SET notes=? WHERE id=?", (notes, match_id))

    def list_matches(self, handle: str, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM matches WHERE handle=? ORDER BY started_at DESC, id DESC LIMIT ?",
                (handle, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_match(self, match_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM matches WHERE id=?", (match_id,)).fetchone()
            return dict(row) if row else None

    def get_latest_timeout_match(self, handle: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM matches WHERE handle=? AND outcome='timeout' ORDER BY started_at DESC, id DESC LIMIT 1",
                (handle,),
            ).fetchone()
            return dict(row) if row else None

    def appeal_match_and_recalculate(
        self,
        match_id: int,
        ac_timestamp: int,
        wa_count: int,
        cfg: Any,
    ) -> dict[str, Any]:
        """Flip a timed-out match to AC and recalculate ALL subsequent match ratings chronologically."""
        from .. import engine

        with self.connect() as conn:
            target = conn.execute("SELECT * FROM matches WHERE id=?", (match_id,)).fetchone()
            if not target:
                raise ValueError(f"Match #{match_id} not found.")
            handle = str(target["handle"])
            rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM matches WHERE handle=? ORDER BY started_at ASC, id ASC",
                    (handle,),
                ).fetchall()
            ]
            prof = conn.execute("SELECT * FROM profiles WHERE handle=?", (handle,)).fetchone()
            old_virtual = int(prof["virtual_rating"]) if prof else int(rows[-1]["rating_after"])

            target_idx = next((i for i, r in enumerate(rows) if int(r["id"]) == int(match_id)), None)
            if target_idx is None:
                raise ValueError(f"Match #{match_id} not found for handle '{handle}'.")

            rated_before = sum(
                1 for r in rows[:target_idx] if r.get("outcome") != "aborted" and int(r.get("rated", 1))
            )
            running_rating = int(rows[target_idx]["rating_before"])
            matches_played_so_far = rated_before
            recalculated: list[dict[str, Any]] = []

            for i in range(target_idx, len(rows)):
                m = rows[i]
                is_target = int(m["id"]) == int(match_id)
                outcome = "ac" if is_target else str(m["outcome"])
                old_before = int(m["rating_before"])
                old_after = int(m["rating_after"])
                ended_at = ac_timestamp if is_target else m["ended_at"]
                new_wa = wa_count if is_target else int(m.get("wa_count", 0) or 0)

                if outcome == "aborted" or not int(m.get("rated", 1)):
                    new_before = running_rating
                    new_after = running_rating
                else:
                    won = outcome == "ac"
                    new_before = running_rating
                    new_after = engine.calculate_elo(
                        new_before,
                        int(m["problem_rating"]),
                        won,
                        matches_played=matches_played_so_far,
                        hints_used=int(m.get("hints_used", 0) or 0),
                        cfg=cfg,
                    )
                    running_rating = new_after
                    matches_played_so_far += 1

                conn.execute(
                    """UPDATE matches
                       SET outcome=?, ended_at=?, wa_count=?, rating_before=?, rating_after=?
                       WHERE id=?""",
                    (outcome, ended_at, new_wa, new_before, new_after, int(m["id"])),
                )
                recalculated.append(
                    {
                        "id": int(m["id"]),
                        "contest_id": int(m["contest_id"]),
                        "problem_index": str(m["problem_index"]),
                        "old_outcome": str(m["outcome"]),
                        "new_outcome": outcome,
                        "old_before": old_before,
                        "old_after": old_after,
                        "new_before": new_before,
                        "new_after": new_after,
                    }
                )

            conn.execute("UPDATE profiles SET virtual_rating=? WHERE handle=?", (running_rating, handle))

            cid = int(target["contest_id"])
            idx = str(target["problem_index"])
            conn.execute(
                "DELETE FROM upsolve_queue WHERE handle=? AND contest_id=? AND problem_index=?",
                (handle, cid, idx),
            )
            conn.execute(
                """INSERT INTO solved_cache (handle, contest_id, problem_index, solved_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(handle, contest_id, problem_index) DO UPDATE SET
                     solved_at=CASE WHEN excluded.solved_at > 0 AND
                       (solved_cache.solved_at=0 OR excluded.solved_at < solved_cache.solved_at)
                       THEN excluded.solved_at ELSE solved_cache.solved_at END""",
                (handle, cid, idx, ac_timestamp),
            )

            return {
                "match_id": int(match_id),
                "handle": handle,
                "contest_id": cid,
                "problem_index": idx,
                "old_virtual": old_virtual,
                "new_virtual": running_rating,
                "recalculated": recalculated,
                "recalculated_count": len(recalculated),
            }

"""User profile persistence helpers."""

from __future__ import annotations

import time
from typing import Any


class ProfilesMixin:
    def upsert_profile(
        self,
        handle: str,
        virtual_rating: int,
        cf_rating: int = 0,
        cf_max_rating: int = 0,
        cf_rank: str = "",
    ) -> dict[str, Any]:
        now = int(time.time())
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM profiles WHERE LOWER(handle)=LOWER(?)", (handle,)
            ).fetchone()
            if existing:
                old_handle = existing["handle"]
                conn.execute(
                    """UPDATE profiles
                       SET handle=?, cf_rating=?, cf_max_rating=?, cf_rank=?
                       WHERE handle=?""",
                    (handle, cf_rating, cf_max_rating, cf_rank, old_handle),
                )
                if old_handle != handle:
                    for tbl in ("solved_cache", "matches", "upsolve_queue", "blacklist"):
                        conn.execute(f"UPDATE {tbl} SET handle=? WHERE handle=?", (handle, old_handle))
            else:
                conn.execute(
                    """INSERT INTO profiles
                       (handle, virtual_rating, cf_rating, cf_max_rating, cf_rank, matches_played, created_at)
                       VALUES (?, ?, ?, ?, ?, 0, ?)""",
                    (handle, virtual_rating, cf_rating, cf_max_rating, cf_rank, now),
                )
            row = conn.execute("SELECT * FROM profiles WHERE handle=?", (handle,)).fetchone()
            return dict(row)

    def get_profile(self, handle: str) -> dict[str, Any] | None:
        if not handle:
            return None
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM profiles WHERE LOWER(handle)=LOWER(?)", (handle,)
            ).fetchone()
            return dict(row) if row else None

    def list_profiles(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM profiles ORDER BY matches_played DESC, handle ASC").fetchall()
            return [dict(r) for r in rows]

    def update_virtual_rating(self, handle: str, new_rating: int, increment_matches: bool = True) -> None:
        with self.connect() as conn:
            if increment_matches:
                conn.execute(
                    "UPDATE profiles SET virtual_rating=?, matches_played=matches_played+1 WHERE handle=?",
                    (new_rating, handle),
                )
            else:
                conn.execute("UPDATE profiles SET virtual_rating=? WHERE handle=?", (new_rating, handle))

    def mark_synced(self, handle: str, ts: int | None = None) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE profiles SET last_synced_at=? WHERE handle=?",
                (ts if ts is not None else int(time.time()), handle),
            )

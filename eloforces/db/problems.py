"""Problem catalog, candidate filtering, and solved-submission cache."""

from __future__ import annotations

import time
from typing import Any


class ProblemsMixin:
    def save_problems(self, problems: list[dict[str, Any]]) -> int:
        rows = []
        for p in problems:
            cid = p.get("contestId")
            idx = p.get("index")
            name = p.get("name", "")
            rating = p.get("rating")
            tags = ",".join(p.get("tags", []))
            if cid is None or not idx:
                continue
            rows.append((int(cid), str(idx), str(name), int(rating) if rating is not None else None, tags))
        with self.connect() as conn:
            conn.executemany(
                """INSERT INTO problems (contest_id, problem_index, name, rating, tags)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(contest_id, problem_index) DO UPDATE SET
                     name=excluded.name, rating=excluded.rating, tags=excluded.tags""",
                rows,
            )
        self.set_meta("problems_synced_at", str(int(time.time())))
        return len(rows)

    def problem_count(self) -> int:
        with self.connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM problems WHERE rating IS NOT NULL").fetchone()[0])

    def list_tags(self) -> list[str]:
        with self.connect() as conn:
            rows = conn.execute("SELECT tags FROM problems WHERE tags != ''").fetchall()
        tags: set[str] = set()
        for r in rows:
            for t in r["tags"].split(","):
                t = t.strip()
                if t:
                    tags.add(t)
        return sorted(tags)

    def get_problem(self, contest_id: int, index: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM problems WHERE contest_id=? AND problem_index=?",
                (contest_id, index),
            ).fetchone()
            return dict(row) if row else None

    def query_candidates(
        self,
        handle: str,
        min_rating: int,
        max_rating: int,
        *,
        min_contest_id: int = 0,
        tags: list[str] | None = None,
        exclude_special: bool = True,
    ) -> list[dict[str, Any]]:
        sql = [
            "SELECT p.* FROM problems p",
            "WHERE p.rating IS NOT NULL",
            "AND p.rating BETWEEN ? AND ?",
            "AND p.contest_id >= ?",
            "AND NOT EXISTS (SELECT 1 FROM solved_cache s WHERE s.handle=? AND s.contest_id=p.contest_id AND s.problem_index=p.problem_index)",
            "AND NOT EXISTS (SELECT 1 FROM blacklist b WHERE b.handle=? AND b.contest_id=p.contest_id AND b.problem_index=p.problem_index)",
            "AND NOT EXISTS (SELECT 1 FROM upsolve_queue u WHERE u.handle=? AND u.contest_id=p.contest_id AND u.problem_index=p.problem_index)",
        ]
        params: list[Any] = [min_rating, max_rating, min_contest_id, handle, handle, handle]
        if exclude_special:
            sql.append("AND p.tags NOT LIKE '%*special%'")
        if tags:
            for tag in tags:
                sql.append("AND (',' || p.tags || ',') LIKE ?")
                params.append(f"%,{tag.strip()}%")
        with self.connect() as conn:
            rows = conn.execute(" ".join(sql), params).fetchall()
            return [dict(r) for r in rows]

    def save_solved(self, handle: str, items: list[tuple[int, str, int]]) -> int:
        with self.connect() as conn:
            conn.executemany(
                """INSERT INTO solved_cache (handle, contest_id, problem_index, solved_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(handle, contest_id, problem_index) DO UPDATE SET
                     solved_at=CASE WHEN excluded.solved_at > 0 AND
                       (solved_cache.solved_at=0 OR excluded.solved_at < solved_cache.solved_at)
                       THEN excluded.solved_at ELSE solved_cache.solved_at END""",
                [(handle, cid, idx, ts) for cid, idx, ts in items],
            )
            return int(
                conn.execute("SELECT COUNT(*) FROM solved_cache WHERE handle=?", (handle,)).fetchone()[0]
            )

    def solved_count(self, handle: str) -> int:
        with self.connect() as conn:
            return int(
                conn.execute("SELECT COUNT(*) FROM solved_cache WHERE handle=?", (handle,)).fetchone()[0]
            )

    def is_solved(self, handle: str, contest_id: int, index: str) -> bool:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM solved_cache WHERE handle=? AND contest_id=? AND problem_index=?",
                (handle, contest_id, index),
            ).fetchone()
            return row is not None

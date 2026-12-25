"""Core EloForces domain logic: rating math, timers, matchmaking, polling, analytics."""

from __future__ import annotations

import random
import re
from collections import defaultdict
from dataclasses import dataclass, field
from statistics import median
from typing import Any

from .config import AppConfig
from .db import Database


PROBLEM_ID_RE = re.compile(r"^\s*(\d+)\s*[-_/]?\s*([A-Za-z]\d?)\s*$")


def parse_problem_id(raw: str) -> tuple[int, str]:
    """Parse strings like '2048E', '2048-E', '2048/E1' into (contest_id, index)."""
    m = PROBLEM_ID_RE.match(raw)
    if not m:
        raise ValueError(
            f"Could not parse problem ID '{raw}'. Use formats like '2048E', '2048-E', or '1950F1'."
        )
    return int(m.group(1)), m.group(2).upper()


def format_duration(seconds: int) -> str:
    s = max(0, int(seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h > 0:
        return f"{h:d}:{m:02d}:{sec:02d}"
    return f"{m:02d}:{sec:02d}"


def seed_virtual_rating(cf_rating: int, cf_max_rating: int, policy: str, custom: int | None = None) -> int:
    if policy == "custom" and custom is not None:
        return max(100, int(custom))
    if cf_rating <= 0 and cf_max_rating <= 0:
        return 1200
    if policy == "max":
        return max(cf_rating, cf_max_rating)
    if policy == "midpoint":
        base = cf_rating if cf_rating > 0 else cf_max_rating
        peak = max(base, cf_max_rating)
        return round((base + peak) / 2)
    # Default: current rating (fallback to max if unrated currently)
    return cf_rating if cf_rating > 0 else cf_max_rating


def timer_minutes_for_rating(rating: int, cfg: AppConfig, mode: str = "push") -> int:
    """Linearly interpolate contest-calibrated timer table from config."""
    points = sorted((int(k), int(v)) for k, v in cfg.duel.timer_minutes.items())
    if not points:
        base = 40
    elif rating <= points[0][0]:
        base = points[0][1]
    elif rating >= points[-1][0]:
        base = points[-1][1]
    else:
        base = points[-1][1]
        for (r1, m1), (r2, m2) in zip(points, points[1:]):
            if r1 <= rating <= r2:
                frac = (rating - r1) / max(1, r2 - r1)
                base = m1 + frac * (m2 - m1)
                break
    mult = 0.75 if mode == "contest" else (1.0 if mode != "upsolve" else 1.1)
    return max(5, int(round(base * mult)))


def rating_window_for_mode(
    mode: str,
    virtual_rating: int,
    cf_max_rating: int = 0,
    min_override: int | None = None,
    max_override: int | None = None,
) -> tuple[int, int]:
    if min_override is not None and max_override is not None:
        return (min(min_override, max_override), max(min_override, max_override))

    r = (virtual_rating // 100) * 100
    peak = ((cf_max_rating if cf_max_rating > 0 else virtual_rating) // 100) * 100
    if mode == "push":
        lo, hi = r, r + 200
    elif mode == "upsolve":
        lo, hi = max(800, peak - 100), peak + 200
    elif mode == "contest":
        lo, hi = max(800, r - 200), r
    elif mode == "balanced":
        lo, hi = max(800, r - 100), r + 150
    elif mode == "tag":
        lo, hi = max(800, r - 100), r + 200
    else:
        lo, hi = max(800, r - 100), r + 200

    if min_override is not None:
        lo = min_override
        if max_override is None and hi < lo:
            hi = lo
    if max_override is not None:
        hi = max_override
        if min_override is None and lo > hi:
            lo = hi
    return (min(lo, hi), max(lo, hi))


def calculate_elo(
    user_rating: int,
    problem_rating: int,
    won: bool,
    *,
    matches_played: int = 0,
    hints_used: int = 0,
    cfg: AppConfig | None = None,
) -> int:
    k_std = cfg.duel.k_factor if cfg else 32
    k_prov = cfg.duel.provisional_k if cfg else 48
    prov_n = cfg.duel.provisional_matches if cfg else 10
    penalty = cfg.duel.hint_penalty_per_level if cfg else 0.25

    k = k_prov if matches_played < prov_n else k_std
    expected = 1.0 / (1.0 + 10.0 ** ((problem_rating - user_rating) / 400.0))
    actual = 1.0 if won else 0.0
    delta = k * (actual - expected)
    if won and delta > 0 and hints_used > 0:
        factor = max(0.0, 1.0 - penalty * hints_used)
        delta *= factor
    return round(user_rating + delta)


def pick_problem(
    db: Database,
    cfg: AppConfig,
    profile: dict[str, Any],
    *,
    mode: str | None = None,
    tags: list[str] | None = None,
    min_rating: int | None = None,
    max_rating: int | None = None,
    min_contest_id: int | None = None,
    exclude_ids: set[tuple[int, str]] | None = None,
) -> tuple[dict[str, Any] | None, tuple[int, int]]:
    chosen_mode = mode or cfg.duel.default_mode
    lo, hi = rating_window_for_mode(
        chosen_mode,
        int(profile["virtual_rating"]),
        int(profile.get("cf_max_rating", 0) or 0),
        min_rating,
        max_rating,
    )
    min_cid = cfg.duel.min_contest_id if min_contest_id is None else min_contest_id
    candidates = db.query_candidates(
        profile["handle"],
        lo,
        hi,
        min_contest_id=min_cid,
        tags=tags,
        exclude_special=cfg.duel.exclude_special_contests,
    )
    if exclude_ids:
        candidates = [p for p in candidates if (p["contest_id"], p["problem_index"]) not in exclude_ids]
    if not candidates:
        return None, (lo, hi)

    # Slight bias toward newer problems in push/upsolve modes
    if chosen_mode in ("push", "upsolve") and len(candidates) > 10:
        candidates.sort(key=lambda p: p["contest_id"], reverse=True)
        pool = candidates[: max(10, int(len(candidates) * 0.7))]
        return random.choice(pool), (lo, hi)
    return random.choice(candidates), (lo, hi)


@dataclass
class Attempt:
    sub_id: int
    timestamp: int
    verdict: str
    passed_tests: int
    language: str = ""

    @property
    def is_testing(self) -> bool:
        return self.verdict in ("", "TESTING", "IN_QUEUE")

    @property
    def is_ac(self) -> bool:
        return self.verdict == "OK"

    def label(self) -> str:
        mapping = {
            "OK": "AC",
            "WRONG_ANSWER": "WA",
            "TIME_LIMIT_EXCEEDED": "TLE",
            "MEMORY_LIMIT_EXCEEDED": "MLE",
            "RUNTIME_ERROR": "RE",
            "COMPILATION_ERROR": "CE",
            "IDLENESS_LIMIT_EXCEEDED": "ILE",
            "TESTING": "Testing…",
            "IN_QUEUE": "In queue…",
            "": "Pending…",
        }
        short = mapping.get(self.verdict, self.verdict.replace("_", " ").title())
        if self.is_ac or self.verdict in ("COMPILATION_ERROR", "TESTING", "IN_QUEUE", ""):
            return short
        return f"{short} test {self.passed_tests + 1}"


def extract_duel_attempts(
    submissions: list[dict[str, Any]],
    contest_id: int,
    index: str,
    started_at: int,
    deadline: int | None = None,
) -> list[Attempt]:
    """Filter recent CF submissions to only fresh attempts on this exact duel problem.

    When deadline is provided, submissions with creationTimeSeconds > deadline are excluded.
    """
    matched: list[Attempt] = []
    for sub in submissions:
        prob = sub.get("problem") or {}
        if prob.get("contestId") != contest_id or str(prob.get("index")) != index:
            continue
        ts = int(sub.get("creationTimeSeconds", 0) or 0)
        if ts < started_at:
            continue
        if deadline is not None and ts > deadline:
            continue
        matched.append(
            Attempt(
                sub_id=int(sub.get("id", 0)),
                timestamp=ts,
                verdict=str(sub.get("verdict", "") or ""),
                passed_tests=int(sub.get("passedTestCount", 0) or 0),
                language=str(sub.get("programmingLanguage", "")),
            )
        )
    matched.sort(key=lambda a: (a.timestamp, a.sub_id))
    return matched


def evaluate_appeal(
    submissions: list[dict[str, Any]],
    contest_id: int,
    index: str,
    started_at: int,
    deadline: int,
) -> tuple[Attempt | None, int, bool, list[Attempt]]:
    """Inspect submissions inside [started_at, deadline] for an appeal check.

    Returns (earliest_ac_attempt_or_None, wa_count, has_testing, all_attempts).
    """
    attempts = extract_duel_attempts(submissions, contest_id, index, started_at, deadline=deadline)
    ac_att = next((a for a in attempts if a.is_ac), None)
    has_testing = any(a.is_testing for a in attempts)
    if ac_att is not None:
        wa_count = sum(
            1 for a in attempts if not a.is_ac and not a.is_testing and (a.timestamp, a.sub_id) <= (ac_att.timestamp, ac_att.sub_id)
        )
    else:
        wa_count = sum(1 for a in attempts if not a.is_ac and not a.is_testing)
    return ac_att, wa_count, has_testing, attempts


@dataclass
class DuelStats:
    total: int = 0
    wins: int = 0
    timeouts: int = 0
    gave_ups: int = 0
    first_try_ac: int = 0
    avg_wa_on_ac: float = 0.0
    current_streak: int = 0
    best_streak: int = 0
    rating_curve: list[int] = field(default_factory=list)
    buckets: list[tuple[str, int, int, int | None]] = field(default_factory=list)  # label, wins, total, median_sec
    weak_tags: list[tuple[str, int, int, float]] = field(default_factory=list)  # tag, wins, total, win_rate


def compute_stats(matches: list[dict[str, Any]], current_rating: int) -> DuelStats:
    """Compute actionable practice stats from match history (newest-first input)."""
    stats = DuelStats()
    chronological = [m for m in reversed(matches) if m.get("outcome") != "aborted"]
    if not chronological:
        stats.rating_curve = [current_rating]
        return stats

    stats.total = len(chronological)
    stats.rating_curve = [int(chronological[0]["rating_before"])]
    wa_on_wins: list[int] = []
    streak = 0
    best = 0
    bucket_data: dict[int, dict[str, Any]] = defaultdict(lambda: {"w": 0, "t": 0, "times": []})
    tag_data: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])  # w, t, ww, wt

    n = len(chronological)
    for i, m in enumerate(chronological):
        outcome = m["outcome"]
        won = outcome == "ac"
        stats.rating_curve.append(int(m["rating_after"]))
        pr = int(m["problem_rating"])
        bucket_key = (pr // 100) * 100
        bucket_data[bucket_key]["t"] += 1

        # Recency weight for weak-tag radar (0.6 oldest .. 1.4 newest)
        weight = 0.6 + 0.8 * (i / max(1, n - 1)) if n > 1 else 1.0
        tags = [t.strip() for t in (m.get("tags") or "").split(",") if t.strip()]
        for t in tags:
            tag_data[t][1] += 1
            tag_data[t][3] += weight
            if won:
                tag_data[t][0] += 1
                tag_data[t][2] += weight

        if won:
            stats.wins += 1
            streak += 1
            best = max(best, streak)
            wa = int(m.get("wa_count", 0) or 0)
            wa_on_wins.append(wa)
            if wa == 0:
                stats.first_try_ac += 1
            bucket_data[bucket_key]["w"] += 1
            if m.get("ended_at") and m.get("started_at"):
                bucket_data[bucket_key]["times"].append(max(1, int(m["ended_at"]) - int(m["started_at"])))
        else:
            streak = 0
            if outcome == "timeout":
                stats.timeouts += 1
            elif outcome == "gave_up":
                stats.gave_ups += 1

    stats.current_streak = streak
    stats.best_streak = best
    stats.avg_wa_on_ac = (sum(wa_on_wins) / len(wa_on_wins)) if wa_on_wins else 0.0

    for b in sorted(bucket_data):
        d = bucket_data[b]
        med = int(median(d["times"])) if d["times"] else None
        stats.buckets.append((f"{b}–{b+99}", d["w"], d["t"], med))

    tag_rows: list[tuple[str, int, int, float, float]] = []
    for t, (w, tot, ww, wt) in tag_data.items():
        if tot < 1:
            continue
        raw_rate = w / tot
        weighted_rate = ww / wt if wt > 0 else raw_rate
        tag_rows.append((t, int(w), int(tot), raw_rate, weighted_rate))
    # Sort weakest first, tie-breaking by more appearances
    tag_rows.sort(key=lambda x: (x[4], -x[2], x[0]))
    stats.weak_tags = [(t, w, tot, rr) for t, w, tot, rr, _ in tag_rows]
    return stats


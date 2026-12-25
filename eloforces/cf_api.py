"""Public Codeforces API client (read-only, no login or cookies required)."""

from __future__ import annotations

import threading
import time
from typing import Any


BASE_URL = "https://codeforces.com/api"
USER_AGENT = "EloForces-CLI/2.0"
_THREAD_LOCAL = threading.local()


class CFAPIError(RuntimeError):
    """Friendly error raised when Codeforces API cannot fulfill a request."""


def _session():
    import requests  # lazy import keeps CLI startup snappy

    sess = getattr(_THREAD_LOCAL, "session", None)
    if sess is None:
        sess = requests.Session()
        sess.headers["User-Agent"] = USER_AGENT
        _THREAD_LOCAL.session = sess
    return sess


def _get_json(endpoint: str, params: dict[str, Any] | None = None, *, timeout: int = 12, retries: int = 2) -> Any:
    import requests  # lazy import keeps CLI startup snappy

    sess = _session()
    url = f"{BASE_URL}/{endpoint}"
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = sess.get(url, params=params, timeout=timeout)
            if resp.status_code == 429 or resp.status_code >= 500:
                last_err = CFAPIError(f"Codeforces returned HTTP {resp.status_code}. Try again shortly.")
                if attempt < retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise last_err
            data = resp.json()
        except requests.Timeout as exc:
            last_err = CFAPIError("Codeforces API timed out. Check your connection or try again.")
            if attempt < retries:
                time.sleep(1.0)
                continue
            raise last_err from exc
        except requests.RequestException as exc:
            last_err = CFAPIError(f"Network error talking to Codeforces: {exc}")
            if attempt < retries:
                time.sleep(1.0)
                continue
            raise last_err from exc
        except ValueError as exc:
            raise CFAPIError("Codeforces returned an unreadable response (possibly down for maintenance).") from exc

        if data.get("status") != "OK":
            comment = data.get("comment", "Unknown API error")
            raise CFAPIError(comment)
        return data["result"]

    raise last_err or CFAPIError("Failed to contact Codeforces API.")


def fetch_user_info(handle: str) -> dict[str, Any]:
    """Return canonical handle, current rating, max rating, and rank."""
    result = _get_json("user.info", {"handles": handle})
    if not result:
        raise CFAPIError(f"Handle '{handle}' was not found on Codeforces.")
    info = result[0]
    return {
        "handle": str(info.get("handle", handle)),
        "rating": int(info.get("rating", 0) or 0),
        "max_rating": int(info.get("maxRating", 0) or 0),
        "rank": str(info.get("rank", "unrated")),
    }


def fetch_problemset() -> list[dict[str, Any]]:
    """Fetch full public Codeforces problemset metadata."""
    result = _get_json("problemset.problems", timeout=25)
    return list(result.get("problems", []))


def fetch_recent_submissions(handle: str, count: int = 25) -> list[dict[str, Any]]:
    """Fetch the user's most recent submissions (used during active duel polling)."""
    return list(_get_json("user.status", {"handle": handle, "from": 1, "count": count}, timeout=10, retries=1))


def fetch_all_solved(handle: str) -> list[tuple[int, str, int]]:
    """Fetch all AC (OK) problems for a handle as (contest_id, index, earliest_ok_ts)."""
    subs = list(_get_json("user.status", {"handle": handle}, timeout=25, retries=2))
    earliest: dict[tuple[int, str], int] = {}
    for sub in subs:
        if sub.get("verdict") != "OK":
            continue
        prob = sub.get("problem") or {}
        cid = prob.get("contestId")
        idx = prob.get("index")
        if cid is None or not idx:
            continue
        key = (int(cid), str(idx))
        ts = int(sub.get("creationTimeSeconds", 0) or 0)
        if key not in earliest or (ts > 0 and (earliest[key] == 0 or ts < earliest[key])):
            earliest[key] = ts
    return [(cid, idx, ts) for (cid, idx), ts in earliest.items()]


def fetch_submissions_in_window(
    handle: str,
    contest_id: int,
    index: str,
    started_at: int,
    deadline: int,
) -> list[dict[str, Any]]:
    """Fetch submissions on (contest_id, index) strictly within [started_at, deadline].

    Uses the latest 50 submissions first; falls back to full history only if
    the match may have fallen off the recent page.
    """
    subs = fetch_recent_submissions(handle, count=50)
    if len(subs) >= 50:
        timestamps = [ts for s in subs if (ts := int(s.get("creationTimeSeconds", 0) or 0)) > 0]
        if not timestamps or min(timestamps) > started_at:
            subs = list(_get_json("user.status", {"handle": handle}, timeout=25, retries=2))

    return [
        s
        for s in subs
        if (s.get("problem") or {}).get("contestId") == contest_id
        and str((s.get("problem") or {}).get("index")) == index
        and started_at <= int(s.get("creationTimeSeconds", 0) or 0) <= deadline
    ]


def has_solved_problem(handle: str, contest_id: int, index: str) -> tuple[bool, int]:
    """Verify on Codeforces whether handle has an OK submission for (contest_id, index).

    Checks the latest 50 submissions first (fast); falls back to full history if not found.
    Returns (solved, earliest_ok_timestamp_or_0).
    """
    recent = fetch_recent_submissions(handle, count=50)
    for sub in recent:
        if sub.get("verdict") != "OK":
            continue
        prob = sub.get("problem") or {}
        if prob.get("contestId") == contest_id and str(prob.get("index")) == index:
            return True, int(sub.get("creationTimeSeconds", 0) or 0)
    # Only scan full history if recent batch was full (otherwise user has <= 50 subs total)
    if len(recent) >= 50:
        for cid, idx, ts in fetch_all_solved(handle):
            if cid == contest_id and idx == index:
                return True, ts
    return False, 0


def problem_url(contest_id: int, index: str) -> str:
    return f"https://codeforces.com/problemset/problem/{contest_id}/{index}"


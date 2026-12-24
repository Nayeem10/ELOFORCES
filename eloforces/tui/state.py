"""Shared state models for the EloForces TUI."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .. import engine


@dataclass
class DuelState:
    problem: dict[str, Any]
    mode: str
    window: tuple[int, int]
    time_limit_sec: int
    blind: bool
    phase: str = "preview"  # preview | running | judging | finished
    started_at: int = 0
    ended_at: int = 0
    hints_used: int = 0  # 0=none, 1=rating, 2=one tag, 3=all tags
    attempts: list[engine.Attempt] = field(default_factory=list)
    outcome: str = ""  # ac | timeout | gave_up | aborted
    rating_before: int = 0
    rating_after: int = 0
    match_id: int | None = None
    last_poll_at: float = 0.0
    next_poll_at: float = 0.0
    last_poll_err: str = ""
    poll_count: int = 0
    is_polling: bool = False
    manual_check_pending: bool = False
    poll_flash_until: float = 0.0
    poll_flash_text: str = ""
    grace_started_at: float = 0.0
    warned_10m: bool = False
    warned_5m: bool = False
    confirm_give_up: bool = False
    revealed_tag: str = ""
    notes: str = ""
    wa_flash_until: float = 0.0
    wa_flash_label: str = ""
    seen_non_ac_ids: set[int] = field(default_factory=set)
    crash_started_at: float = 0.0
    ac_burst_until: float = 0.0

"""Duel lifecycle, background polling, grace period, hints, and appeals."""

from __future__ import annotations

import threading
import time
from typing import Any

from .. import cf_api, desktop, engine
from .state import DuelState


class DuelControllerMixin:
    def prepare_duel(
        self,
        *,
        mode: str | None = None,
        tags: list[str] | None = None,
        min_rating: int | None = None,
        max_rating: int | None = None,
        min_contest_id: int | None = None,
        blind: bool | None = None,
        time_override_min: int | None = None,
        auto_start: bool = False,
    ) -> bool:
        self._duel_opts = {
            "mode": mode,
            "tags": tags,
            "min_rating": min_rating,
            "max_rating": max_rating,
            "min_contest_id": min_contest_id,
            "blind": blind,
            "time_override_min": time_override_min,
        }
        chosen_mode = mode or self.cfg.duel.default_mode
        prob, window = engine.pick_problem(
            self.db,
            self.cfg,
            self.profile,
            mode=chosen_mode,
            tags=tags,
            min_rating=min_rating,
            max_rating=max_rating,
            min_contest_id=min_contest_id,
            exclude_ids=self._exclude_ids,
        )
        if not prob:
            self._set_msg(
                f"No unsolved problems found in {window[0]}–{window[1]}. Try widening range or running sync.",
                self.theme.warning,
            )
            return False

        tl_min = time_override_min if time_override_min else engine.timer_minutes_for_rating(
            int(prob["rating"]), self.cfg, chosen_mode
        )
        self.duel = DuelState(
            problem=prob,
            mode=chosen_mode,
            window=window,
            time_limit_sec=tl_min * 60,
            blind=self.cfg.duel.blind_mode if blind is None else blind,
            rating_before=int(self.profile["virtual_rating"]),
        )
        self.active_tab = "duel"
        self._clear_msg()
        if auto_start:
            self._start_duel()
        return True

    def _start_duel(self) -> None:
        if not self.duel or self.duel.phase != "preview":
            return
        d = self.duel
        d.phase = "running"
        d.started_at = int(time.time())
        d.rating_before = int(self.profile["virtual_rating"])
        cid = d.problem["contest_id"]
        idx = d.problem["problem_index"]
        url = cf_api.problem_url(cid, idx)
        pid = f"{cid}{idx}"

        desktop.set_kitty_tab_title(f"⚔ {pid}", enabled=self.cfg.ui.kitty_tab_title)
        desktop.run_hook(
            self.cfg.ui.on_duel_start,
            {"contest_id": cid, "index": idx, "id": pid, "url": url, "name": d.problem["name"]},
        )
        if self.cfg.duel.auto_open_browser:
            desktop.open_url(url)
        desktop.notify(
            f"Duel started: {pid}",
            f"Time limit: {engine.format_duration(d.time_limit_sec)} ({d.mode} mode)",
            enabled=self.cfg.ui.notifications,
        )
        self._set_msg("Timer running! Polling Codeforces automatically.", self.theme.success)
        self._start_polling()

    def _start_polling(self) -> None:
        self._stop_polling()
        stop_ev = threading.Event()
        wake_ev = threading.Event()
        self._stop_poll = stop_ev
        self._poll_wake = wake_ev
        target = self.duel
        self._poll_thread = threading.Thread(
            target=self._poll_loop,
            args=(stop_ev, wake_ev, target),
            daemon=True,
        )
        self._poll_thread.start()

    def _stop_polling(self) -> None:
        self._stop_poll.set()
        self._poll_wake.set()
        if self._poll_thread and self._poll_thread.is_alive():
            self._poll_thread.join(timeout=0.5)
        self._poll_thread = None

    def _poll_loop(
        self,
        stop: threading.Event,
        wake: threading.Event,
        target_duel: DuelState | None,
    ) -> None:
        while not stop.is_set():
            with self._lock:
                d = self.duel
                if not d or (target_duel is not None and d is not target_duel) or d.phase not in ("running", "judging"):
                    return
                phase = d.phase
                cid = int(d.problem["contest_id"])
                idx = str(d.problem["problem_index"])
                started = d.started_at
                deadline = started + d.time_limit_sec
                handle = self.profile["handle"]
                d.is_polling = True
                was_manual = d.manual_check_pending
                d.manual_check_pending = False
                # Clear wake before the HTTP request so a manual check arriving mid-flight isn't lost.
                wake.clear()
                self._dirty = True

            interval = 5 if phase == "judging" else max(5, int(self.cfg.duel.poll_interval_sec))
            try:
                subs = cf_api.fetch_recent_submissions(handle, count=25)
                attempts = engine.extract_duel_attempts(subs, cid, idx, started, deadline=deadline)
                err = ""
            except cf_api.CFAPIError as exc:
                attempts = None
                err = str(exc)

            should_finish_ac = False
            should_finish_timeout = False
            ac_ts = 0
            now = time.time()
            with self._lock:
                if stop.is_set() or self.duel is not d or d.phase not in ("running", "judging"):
                    return
                d.is_polling = False
                d.last_poll_at = now
                d.next_poll_at = now + interval
                d.last_poll_err = err
                self._dirty = True
                if was_manual:
                    d.poll_flash_until = now + 2.5
                    if err:
                        d.poll_flash_text = f"check failed: {err[:32]}"
                        self._set_msg(f"Check failed: {err}", self.theme.warning)
                    else:
                        d.poll_flash_text = "checked just now"
                        self._set_msg(
                            f"Checked Codeforces — {len(attempts or [])} in-time attempt(s). Next auto-check in {interval}s.",
                            self.theme.success,
                        )
                if attempts is not None:
                    d.attempts = attempts
                    new_bad = [
                        a for a in attempts
                        if not a.is_ac and not a.is_testing and a.sub_id not in d.seen_non_ac_ids
                    ]
                    if new_bad:
                        for bad in new_bad:
                            d.seen_non_ac_ids.add(bad.sub_id)
                        latest = new_bad[-1]
                        d.wa_flash_until = now + 2.8
                        d.wa_flash_label = latest.label()
                        desktop.notify(
                            f"{cid}{idx}: {latest.label()}",
                            "Keep going — timer is still running." if d.phase == "running" else "Final verdict received.",
                            enabled=self.cfg.ui.notifications,
                        )
                    for a in attempts:
                        if a.is_ac:
                            should_finish_ac = True
                            ac_ts = a.timestamp
                            break
                if not should_finish_ac and d.phase == "judging":
                    grace_elapsed = now - d.grace_started_at
                    has_testing = any(a.is_testing for a in d.attempts)
                    grace_cap = int(self.cfg.duel.judge_timeout_sec)
                    min_grace = int(self.cfg.duel.grace_period_sec)
                    if (not has_testing and grace_elapsed >= min_grace) or grace_elapsed >= grace_cap:
                        should_finish_timeout = True
            if should_finish_ac:
                self._finish_duel("ac", end_ts=ac_ts)
                return
            if should_finish_timeout:
                self._finish_duel("timeout")
                return

            wake.wait(interval)

    def _finish_duel(self, outcome: str, end_ts: int | None = None) -> None:
        with self._lock:
            d = self.duel
            if not d or d.phase == "finished":
                return
            d.phase = "finished"
            d.outcome = outcome
            if outcome == "ac":
                d.ac_burst_until = time.time() + 5.0
            elif outcome == "timeout":
                d.crash_started_at = time.time()
            d.ended_at = end_ts if (end_ts and end_ts >= d.started_at) else int(time.time())
            d.confirm_give_up = False
            won = outcome == "ac"
            wa_count = sum(1 for a in d.attempts if not a.is_ac and not a.is_testing)
            new_rating = engine.calculate_elo(
                d.rating_before,
                int(d.problem["rating"]),
                won,
                matches_played=int(self.profile.get("matches_played", 0)),
                hints_used=d.hints_used,
                cfg=self.cfg,
            )
            d.rating_after = new_rating

            self.db.update_virtual_rating(self.profile["handle"], new_rating, increment_matches=True)
            d.match_id = self.db.record_match(
                {
                    "handle": self.profile["handle"],
                    "contest_id": d.problem["contest_id"],
                    "problem_index": d.problem["problem_index"],
                    "problem_name": d.problem["name"],
                    "problem_rating": d.problem["rating"],
                    "tags": d.problem.get("tags", ""),
                    "mode": d.mode,
                    "started_at": d.started_at,
                    "ended_at": d.ended_at,
                    "time_limit_sec": d.time_limit_sec,
                    "outcome": outcome,
                    "wa_count": wa_count,
                    "hints_used": d.hints_used,
                    "rating_before": d.rating_before,
                    "rating_after": new_rating,
                    "rated": True,
                    "notes": d.notes,
                }
            )
            if won:
                self.db.save_solved(
                    self.profile["handle"],
                    [(int(d.problem["contest_id"]), str(d.problem["problem_index"]), d.ended_at)],
                )
            elif outcome in ("timeout", "gave_up"):
                self.db.add_upsolve(
                    self.profile["handle"],
                    int(d.problem["contest_id"]),
                    str(d.problem["problem_index"]),
                    str(d.problem["name"]),
                    int(d.problem["rating"]),
                    str(d.problem.get("tags", "")),
                    reason=outcome,
                )
            self._reload_profile()

        delta = d.rating_after - d.rating_before
        sign = "+" if delta >= 0 else ""
        pid = f"{d.problem['contest_id']}{d.problem['problem_index']}"
        desktop.reset_kitty_tab_title(enabled=self.cfg.ui.kitty_tab_title)
        desktop.run_hook(
            self.cfg.ui.on_duel_end,
            {
                "contest_id": d.problem["contest_id"],
                "index": d.problem["problem_index"],
                "id": pid,
                "url": cf_api.problem_url(d.problem["contest_id"], d.problem["problem_index"]),
                "name": d.problem["name"],
                "outcome": outcome,
                "rating_after": d.rating_after,
            },
        )
        title = {"ac": f"AC! {pid}", "timeout": f"Time's up: {pid}", "gave_up": f"Gave up: {pid}"}.get(
            outcome, pid
        )
        desktop.notify(
            title,
            f"Virtual rating: {d.rating_before} → {d.rating_after} ({sign}{delta})",
            urgency="normal" if won else "low",
            enabled=self.cfg.ui.notifications,
        )
        self._stop_poll.set()
        self._poll_wake.set()

    def _check_timer(self) -> None:
        trigger_grace = False
        timeout_now = False
        with self._lock:
            d = self.duel
            if not d:
                return
            if d.phase == "running":
                remaining = d.time_limit_sec - (int(time.time()) - d.started_at)
                if remaining <= 600 and d.time_limit_sec > 900 and not d.warned_10m:
                    d.warned_10m = True
                    desktop.notify(
                        f"10 minutes left — {d.problem['contest_id']}{d.problem['problem_index']}",
                        "Consider locking in your approach or submitting.",
                        enabled=self.cfg.ui.notifications,
                    )
                if remaining <= 300 and d.time_limit_sec > 420 and not d.warned_5m:
                    d.warned_5m = True
                    desktop.notify(
                        f"5 minutes left — {d.problem['contest_id']}{d.problem['problem_index']}",
                        "Wrap up edge cases and submit!",
                        urgency="critical",
                        enabled=self.cfg.ui.notifications,
                    )
                if remaining <= 0:
                    d.phase = "judging"
                    d.grace_started_at = time.time()
                    d.next_poll_at = d.grace_started_at
                    d.confirm_give_up = False
                    trigger_grace = True
            elif d.phase == "judging":
                grace_elapsed = time.time() - d.grace_started_at
                has_testing = any(a.is_testing for a in d.attempts)
                if grace_elapsed >= int(self.cfg.duel.judge_timeout_sec) and not d.is_polling:
                    timeout_now = True
                elif (
                    not has_testing
                    and not d.is_polling
                    and d.last_poll_at >= d.grace_started_at
                    and grace_elapsed >= int(self.cfg.duel.grace_period_sec)
                ):
                    timeout_now = True
        if trigger_grace:
            pid = f"{d.problem['contest_id']}{d.problem['problem_index']}"
            self._set_msg(
                f"Time's up on {pid}! Checking final pre-deadline submissions…",
                self.theme.warning,
            )
            desktop.notify(
                f"Time's up: {pid}",
                "Verifying any last-second submissions before finalizing…",
                enabled=self.cfg.ui.notifications,
            )
            self._poll_wake.set()
        elif timeout_now:
            self._finish_duel("timeout")

    def _trigger_manual_check(self) -> None:
        with self._lock:
            d = self.duel
            if not d or d.phase not in ("running", "judging"):
                return
            d.is_polling = True
            d.manual_check_pending = True
            d.next_poll_at = time.time()
        self._set_msg("Checking Codeforces now…", self.theme.info)
        self._poll_wake.set()

    def _appeal_match(self, match_id: int) -> dict[str, Any] | None:
        m = self.db.get_match(match_id)
        if not m:
            self._set_msg(f"Match #{match_id} not found.", self.theme.danger)
            return None
        if m["outcome"] != "timeout":
            self._set_msg(f"Appeal failed: #{match_id} is '{m['outcome']}', only timeouts can be appealed.", self.theme.warning)
            return None
        handle = str(m["handle"])
        cid = int(m["contest_id"])
        idx = str(m["problem_index"])
        started = int(m["started_at"])
        deadline = started + int(m["time_limit_sec"])
        pid = f"{cid}{idx}"

        self._set_msg(f"Checking pre-deadline submissions for #{match_id} ({pid})…", self.theme.info)
        self._render()
        try:
            subs = cf_api.fetch_submissions_in_window(handle, cid, idx, started, deadline)
        except cf_api.CFAPIError as exc:
            self._set_msg(f"Appeal failed: {exc}", self.theme.danger)
            return None

        ac_att, wa_count, has_testing, attempts = engine.evaluate_appeal(subs, cid, idx, started, deadline)
        if ac_att is None:
            if has_testing:
                self._set_msg(f"Appeal failed: {pid} still has a submission judging on CF.", self.theme.warning)
            else:
                tl_str = engine.format_duration(int(m["time_limit_sec"]))
                self._set_msg(
                    f"Appeal failed: no AC on {pid} before deadline {tl_str} ({len(attempts)} in-time attempt(s)).",
                    self.theme.warning,
                )
            return None

        summary = self.db.appeal_match_and_recalculate(match_id, ac_att.timestamp, wa_count, self.cfg)
        self._reload_profile()
        n = summary["recalculated_count"]
        old_v, new_v = summary["old_virtual"], summary["new_virtual"]
        delta_v = new_v - old_v
        sign = "+" if delta_v >= 0 else ""
        later_txt = f" ({n} match{'es' if n != 1 else ''} recalculated)" if n > 1 else ""
        self._set_msg(
            f"Appeal accepted! #{match_id} {pid} → AC. Rating: {old_v} → {new_v} ({sign}{delta_v}){later_txt}",
            self.theme.success,
        )
        desktop.notify(
            f"Appeal accepted: {pid}",
            f"Virtual rating updated: {old_v} → {new_v} ({sign}{delta_v})",
            enabled=self.cfg.ui.notifications,
        )
        return summary

    def _appeal_current_duel(self) -> None:
        d = self.duel
        if not d or d.phase != "finished" or d.outcome != "timeout" or d.match_id is None:
            return
        summary = self._appeal_match(d.match_id)
        if not summary:
            return
        updated = self.db.get_match(d.match_id)
        if updated:
            d.outcome = "ac"
            d.ended_at = int(updated["ended_at"])
            d.rating_before = int(updated["rating_before"])
            d.rating_after = int(updated["rating_after"])
            d.ac_burst_until = time.time() + 5.0

    def _reveal_hint(self) -> None:
        d = self.duel
        if not d or d.phase != "running":
            return
        if d.hints_used >= 3:
            self._set_msg("All hints already revealed.", self.theme.muted)
            return
        d.hints_used += 1
        if d.hints_used == 1:
            self._set_msg(f"Hint 1: Problem rating is {d.problem['rating']}", self.theme.warning)
        elif d.hints_used == 2:
            tags = [t for t in (d.problem.get("tags") or "").split(",") if t]
            tag = tags[0] if tags else "no tags"
            self._set_msg(f"Hint 2: Tag → {tag}", self.theme.warning)
        else:
            self._set_msg("Hint 3: All tags revealed", self.theme.warning)

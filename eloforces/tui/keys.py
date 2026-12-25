"""Keyboard input dispatch for duel and dashboard views."""

from __future__ import annotations

from .. import cf_api, desktop
from ..config import save_config


class KeyHandlersMixin:
    def _handle_key(self, key: str, *, duel_only: bool = False) -> None:
        if key == "CTRL_C":
            self.running = False
            return

        if self.active_tab == "duel" and self.duel is not None:
            self._handle_duel_key(key, duel_only=duel_only)
            return

        self._handle_dashboard_key(key)

    def _handle_duel_key(self, key: str, *, duel_only: bool = False) -> None:
        d = self.duel
        cid = int(d.problem["contest_id"])
        idx = str(d.problem["problem_index"])
        url = cf_api.problem_url(cid, idx)

        if d.phase == "preview":
            if key in ("ENTER", "s"):
                self._start_duel()
            elif key == "n":
                self._exclude_ids.add((cid, idx))
                self.prepare_duel(**self._duel_opts)
            elif key == "b":
                self.db.add_blacklist(self.profile["handle"], cid, idx, reason="skipped in preview")
                if self.prepare_duel(**self._duel_opts):
                    self._set_msg(f"Blacklisted {cid}{idx}.", self.theme.warning)
            elif key == "o":
                desktop.open_url(url)
                self._set_msg("Opened in browser.", self.theme.info)
            elif key == "y":
                ok = desktop.copy_to_clipboard(url)
                self._set_msg("Copied URL!" if ok else url, self.theme.success if ok else self.theme.warning)
            elif key in ("ESC", "q"):
                self.duel = None
                if duel_only:
                    self.running = False
                else:
                    self._switch_tab("home")
            return

        if d.phase == "judging":
            if key == "o":
                desktop.open_url(url)
                self._set_msg("Opened problem in browser.", self.theme.info)
            elif key == "y":
                ok = desktop.copy_to_clipboard(url)
                self._set_msg("URL copied to clipboard." if ok else url, self.theme.success if ok else self.theme.warning)
            elif key == "r":
                self._trigger_manual_check()
            elif key in ("s", "g", "ESC", "q"):
                self._finish_duel("timeout")
            elif key == "t":
                self._cycle_theme()
            elif key == "v":
                self._toggle_gif()
            return

        if d.phase == "running":
            if d.confirm_give_up:
                if key in ("y", "Y"):
                    self._finish_duel("gave_up")
                else:
                    d.confirm_give_up = False
                return
            if key == "o":
                desktop.open_url(url)
                self._set_msg("Opened problem in browser.", self.theme.info)
            elif key == "y":
                ok = desktop.copy_to_clipboard(url)
                self._set_msg("URL copied to clipboard." if ok else url, self.theme.success if ok else self.theme.warning)
            elif key == "r":
                self._trigger_manual_check()
            elif key == "h":
                self._reveal_hint()
            elif key == "g":
                d.confirm_give_up = True
            elif key == "t":
                self._cycle_theme()
            elif key == "v":
                self._toggle_gif()
            return

        if d.phase == "finished":
            if key == "ENTER":
                self.prepare_duel(**self._duel_opts)
            elif key in ("a", "r") and d.outcome == "timeout":
                self._appeal_current_duel()
            elif key == "n" and d.match_id is not None:
                note = self._prompt_line("Takeaway note: ")
                self._gif.clear()
                self._force_full_clear = True
                if note:
                    d.notes = note
                    self.db.update_match_notes(d.match_id, note)
                    self._set_msg("Note saved.", self.theme.success)
            elif key == "o":
                desktop.open_url(url)
            elif key in ("ESC", "q"):
                if duel_only:
                    self.running = False
                else:
                    self.duel = None
                    self._switch_tab("home")

    def _toggle_gif(self) -> None:
        self._gif_enabled = not self._gif_enabled
        if not self._gif_enabled:
            self._gif.clear()
        self._set_msg(f"GIF display: {'on' if self._gif_enabled else 'off'}", self.theme.accent)

    def _handle_dashboard_key(self, key: str) -> None:
        if key == "q":
            self.running = False
        elif key == "1":
            self._switch_tab("home")
        elif key == "2":
            self._switch_tab("review")
        elif key == "3":
            self._switch_tab("stats")
        elif key == "4":
            self._switch_tab("history")
        elif key == "5":
            self._switch_tab("config")
        elif key == "t":
            self._cycle_theme()
        elif key == "s":
            self._handle_sync()
        elif key == "d":
            self.prepare_duel()
        elif key == "p":
            self.prepare_duel(mode="push")
        elif key == "u":
            self.prepare_duel(mode="upsolve")
        elif key == "c":
            self.prepare_duel(mode="contest")
        elif self.active_tab == "review":
            self._handle_review_key(key)
        elif self.active_tab == "history":
            self._handle_history_key(key)
        elif self.active_tab == "config":
            self._handle_config_key(key)

    def _handle_review_key(self, key: str) -> None:
        items = self.db.list_upsolve(self.profile["handle"], include_resolved=self._review_show_all)
        if key == "a":
            self._review_show_all = not self._review_show_all
            self._review_cursor = 0
            self._set_msg(
                "Showing all review items (incl. resolved)." if self._review_show_all else "Showing pending review items.",
                self.theme.info,
            )
        elif key == "UP":
            self._review_cursor = max(0, self._review_cursor - 1)
        elif key == "DOWN" and items:
            self._review_cursor = min(len(items) - 1, self._review_cursor + 1)
        elif key == "o" and items:
            it = items[self._review_cursor]
            desktop.open_url(cf_api.problem_url(it["contest_id"], it["problem_index"]))
        elif key == "n" and items:
            it = items[self._review_cursor]
            pid = f"{it['contest_id']}{it['problem_index']}"
            note = self._prompt_line(f"Note for {pid}: ")
            self._gif.clear()
            self._force_full_clear = True
            if note:
                self.db.update_upsolve_notes(self.profile["handle"], it["contest_id"], it["problem_index"], note)
                self._set_msg(f"Saved note for {pid}.", self.theme.success)
        elif key == "r" and items:
            it = items[self._review_cursor]
            pid = f"{it['contest_id']}{it['problem_index']}"
            self.db.remove_upsolve(self.profile["handle"], it["contest_id"], it["problem_index"])
            self._set_msg(f"Removed {pid} from upsolve queue.", self.theme.warning)
        elif key in ("x", "e") and items:
            it = items[self._review_cursor]
            cid = int(it["contest_id"])
            idx = str(it["problem_index"])
            pid = f"{cid}{idx}"
            if it["resolved_at"]:
                self._set_msg(f"{pid} is already resolved.", self.theme.muted)
            else:
                self._verify_and_resolve_review(cid, idx, editorial=(key == "e"))

    def _handle_history_key(self, key: str) -> None:
        matches = self.db.list_matches(self.profile["handle"], limit=100)
        if key == "UP":
            self._history_cursor = max(0, self._history_cursor - 1)
        elif key == "DOWN" and matches:
            self._history_cursor = min(len(matches) - 1, self._history_cursor + 1)
        elif key == "o" and matches:
            m = matches[self._history_cursor]
            desktop.open_url(cf_api.problem_url(m["contest_id"], m["problem_index"]))
        elif key == "a" and matches:
            m = matches[self._history_cursor]
            self._appeal_match(int(m["id"]))
        elif key == "n" and matches:
            m = matches[self._history_cursor]
            pid = f"{m['contest_id']}{m['problem_index']}"
            note = self._prompt_line(f"Takeaway note for {pid}: ")
            self._gif.clear()
            self._force_full_clear = True
            if note:
                self.db.update_match_notes(int(m["id"]), note)
                self._set_msg(f"Saved note for {pid}.", self.theme.success)

    def _handle_config_key(self, key: str) -> None:
        if key == "b":
            self.cfg.duel.blind_mode = not self.cfg.duel.blind_mode
            save_config(self.cfg)
            self._set_msg(f"Blind mode: {'on' if self.cfg.duel.blind_mode else 'off'}", self.theme.accent)
        elif key == "n":
            self.cfg.ui.notifications = not self.cfg.ui.notifications
            save_config(self.cfg)
            self._set_msg(f"Notifications: {'on' if self.cfg.ui.notifications else 'off'}", self.theme.accent)
        elif key == "a":
            self.cfg.ui.animations = not self.cfg.ui.animations
            save_config(self.cfg)
            self._set_msg(f"Animations: {'on' if self.cfg.ui.animations else 'off'}", self.theme.accent)
        elif key == "m":
            self._cycle_anim_style()
        elif key == "v":
            self.cfg.ui.side_art = not self.cfg.ui.side_art
            save_config(self.cfg)
            if not self.cfg.ui.side_art:
                self._gif.clear()
            self._set_msg(f"Side pixel-art panel: {'on' if self.cfg.ui.side_art else 'off'}", self.theme.accent)

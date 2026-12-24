"""Duel view renderer for preview, running, judging, and finished phases."""

from __future__ import annotations

import time

from .. import cf_api, engine
from ..ui import animations
from ..ui.charts import progress_bar
from ..ui.themes import cf_rank_color, osc8_link, visible_len


class DuelViewsMixin:
    def _align_sprite(self, text_line: str, sp_line: str, pad_w: int, sp_col: str) -> str:
        gap = max(2, pad_w - visible_len(text_line))
        return text_line + (" " * gap) + self._c(sp_line, sp_col, bold=True)

    def _render_duel(self, width: int) -> list[str]:
        d = self.duel
        if not d:
            return [self._c("No active duel. Press [d] to match a problem.", self.theme.muted)]

        cid = int(d.problem["contest_id"])
        idx = str(d.problem["problem_index"])
        pid = f"{cid}{idx}"
        url = cf_api.problem_url(cid, idx)
        link = osc8_link(url, pid, enabled=True)
        compact = width < self.cfg.ui.compact_width

        show_rating = (not d.blind) or d.hints_used >= 1 or d.phase == "finished"
        show_one_tag = (not d.blind) or d.hints_used >= 2 or d.phase == "finished"
        show_all_tags = (not d.blind) or d.hints_used >= 3 or d.phase == "finished"

        rating_str = (
            self._c(str(d.problem["rating"]), cf_rank_color(int(d.problem["rating"]), self.theme), bold=True)
            if show_rating
            else self._c("hidden (blind)", self.theme.muted)
        )
        all_tags = [t for t in (d.problem.get("tags") or "").split(",") if t]
        if show_all_tags:
            tags_str = self._c(", ".join(all_tags) or "none", self.theme.info)
        elif show_one_tag and all_tags:
            tags_str = self._c(f"{all_tags[0]} (+{len(all_tags)-1} hidden)", self.theme.warning)
        else:
            tags_str = self._c("hidden (press h for hint)", self.theme.muted)

        lines = [
            f"{self._c('Problem:', self.theme.muted)} {self._c(link, self.theme.accent, bold=True)}  "
            f"{self._c(d.problem['name'], self.theme.text, bold=True)}",
            f"{self._c('Rating:', self.theme.muted)} {rating_str}   "
            f"{self._c('Mode:', self.theme.muted)} {self._c(d.mode, self.theme.accent2)}   "
            f"{self._c('Range:', self.theme.muted)} {d.window[0]}–{d.window[1]}",
            f"{self._c('Tags:', self.theme.muted)} {tags_str}",
        ]
        if not compact:
            lines.append(f"{self._c('URL:', self.theme.muted)} {osc8_link(url, self._c(url, self.theme.info))}")
        lines.append("---")

        if d.phase == "preview":
            return lines + self._render_duel_preview()
        if d.phase in ("running", "judging"):
            return lines + self._render_duel_active(width, compact)
        return lines + self._render_duel_finished(width, compact)

    def _render_duel_preview(self) -> list[str]:
        d = self.duel
        return [
            f"{self._c(self.icons['clock'], self.theme.info)} Time limit: "
            f"{self._c(engine.format_duration(d.time_limit_sec), self.theme.text, bold=True)}",
            self._c("Accept to start clock, or reroll before starting.", self.theme.muted),
            "---",
            f"{self._c('[Enter]', self.theme.success, bold=True)} Start   "
            f"{self._c('[n]', self.theme.accent2, bold=True)} Reroll   "
            f"{self._c('[b]', self.theme.danger, bold=True)} Blacklist+Next   "
            f"{self._c('[o]', self.theme.info, bold=True)} Open   "
            f"{self._c('[Esc]', self.theme.muted)} Back",
        ]

    def _render_duel_active(self, width: int, compact: bool) -> list[str]:
        d = self.duel
        is_judging = d.phase == "judging"
        elapsed = max(0, int(time.time()) - d.started_at)
        rem = 0 if is_judging else max(0, d.time_limit_sec - elapsed)
        ratio = 1.0 if is_judging else elapsed / max(1, d.time_limit_sec)
        now = time.time()
        anim_on = self.cfg.ui.animations
        mood = (
            "wa"
            if now < d.wa_flash_until
            else ("panic" if is_judging or (rem <= 300 and d.time_limit_sec > 420) else "running")
        )
        sprite = (
            animations.get_sprite_lines(self.cfg.ui.animation_style, mood, self._tick, self.cfg.ui.icons)
            if (anim_on and not compact and self.cfg.ui.animation_style != "none")
            else ("", "", "")
        )
        bar_w = max(14, min(32 if any(sprite) else 36, width - (30 if any(sprite) else 22)))
        t_color = self.theme.danger if is_judging else (self.theme.success if ratio < 0.6 else (self.theme.warning if ratio < 0.85 else self.theme.danger))
        clk_icon = animations.hourglass_frame(self._tick, self.cfg.ui.icons) if anim_on else self.icons["clock"]
        spin = f"{animations.spinner_frame(self._tick, self.cfg.ui.icons)} " if anim_on else ""

        if d.is_polling:
            poll_info = self._c(f"{spin}checking CF now…", self.theme.accent2, bold=True)
        elif d.last_poll_err:
            poll_info = self._c(f"CF busy: {d.last_poll_err[:32]}", self.theme.warning)
        elif now < d.poll_flash_until and d.poll_flash_text:
            next_in = max(0, int(round(d.next_poll_at - now)))
            poll_info = self._c(f"{self.icons['ok']} {d.poll_flash_text} · next {next_in}s", self.theme.success)
        elif d.last_poll_at:
            ago = max(0, int(now - d.last_poll_at))
            next_in = max(0, int(round(d.next_poll_at - now)))
            poll_info = f"checked {ago}s ago · next {next_in}s {spin.strip()}"
        else:
            poll_info = f"auto-check every {self.cfg.duel.poll_interval_sec}s {spin.strip()}"

        timer_txt = "00:00 (judging)" if is_judging else engine.format_duration(rem)
        timer_row = (
            f"{self._c(clk_icon, t_color)} "
            f"{self._c(timer_txt, t_color, bold=True)}  "
            f"{progress_bar(ratio, bar_w, theme=self.theme, icons=self.icons)}"
        )
        if is_judging:
            grace_used = max(0, int(now - d.grace_started_at))
            has_testing = any(a.is_testing for a in d.attempts)
            cap = int(self.cfg.duel.judge_timeout_sec if has_testing else self.cfg.duel.grace_period_sec)
            grace_left = max(0, cap - grace_used)
            status_tag = "waiting for judge" if has_testing else "final check window"
            meta_row = f"{self._c(f'{status_tag} ({grace_left}s)', self.theme.warning, bold=True)} · {poll_info}"
        else:
            styled_poll = poll_info if (d.is_polling or d.last_poll_err or now < d.poll_flash_until) else self._c(poll_info, self.theme.muted)
            meta_row = f"{self._c('Hints:', self.theme.muted)} {d.hints_used}/3  {styled_poll}"

        lines: list[str] = []
        if any(sprite):
            sp_col = self.theme.danger if mood in ("panic", "wa") else self.theme.accent
            pad_w = max(1, width - 16)
            lines.append(self._align_sprite(timer_row, sprite[0], pad_w, sp_col))
            lines.append(self._align_sprite(meta_row, sprite[1], pad_w, sp_col))
            if now < d.wa_flash_until:
                flash = animations.wa_burst_line(self._tick, d.wa_flash_label, self.cfg.ui.icons)
                lines.append(self._align_sprite(self._c(flash, self.theme.danger, bold=True), sprite[2], pad_w, sp_col))
            else:
                lines.append(self._align_sprite("", sprite[2], pad_w, sp_col))
        else:
            lines.append(timer_row)
            lines.append(meta_row)
            if anim_on and now < d.wa_flash_until:
                flash = animations.wa_burst_line(self._tick, d.wa_flash_label, self.cfg.ui.icons)
                lines.append(self._c(flash, self.theme.danger, bold=True))

        lines.append("---")
        lines.append(self._c("Live Attempts:", self.theme.text, bold=True))
        if not d.attempts:
            rad = animations.radar_frame(self._tick, self.cfg.ui.icons) if anim_on else "…"
            lines.append(self._c(f"  {rad} Waiting for your first submission on Codeforces…", self.theme.muted))
        else:
            for i, att in enumerate(d.attempts[-6:], 1):
                col = self.theme.success if att.is_ac else (self.theme.warning if att.is_testing else self.theme.danger)
                ts_rel = engine.format_duration(max(0, att.timestamp - d.started_at))
                lines.append(f"  #{i}  {self._c(att.label(), col, bold=True)}  {self._c(f'@{ts_rel}', self.theme.muted)}")

        lines.append("---")
        if is_judging:
            lines.append(
                f"{self._c('[r]', self.theme.accent2, bold=True)} Check now  "
                f"{self._c('[s/Esc]', self.theme.warning, bold=True)} Finalize timeout  "
                f"{self._c('[o]', self.theme.info)} Open  "
                f"{self._c('[y]', self.theme.info)} Copy"
            )
        elif d.confirm_give_up:
            lines.append(
                self._c("Give up and queue for upsolve? ", self.theme.warning, bold=True)
                + f"{self._c('[y]', self.theme.danger, bold=True)} Yes   {self._c('[n/Esc]', self.theme.muted)} Cancel"
            )
        elif compact:
            lines.append(
                f"{self._c('[o]', self.theme.info)} Open  {self._c('[y]', self.theme.info)} Copy  "
                f"{self._c('[r]', self.theme.accent2)} Check  {self._c('[h]', self.theme.warning)} Hint  "
                f"{self._c('[g]', self.theme.danger)} Give up"
            )
        else:
            gif_hint = f"  {self._c('[v]', self.theme.muted)} GIF" if self._has_any_gif() else ""
            lines.append(
                f"{self._c('[o]', self.theme.info, bold=True)} Open  "
                f"{self._c('[y]', self.theme.info, bold=True)} Copy URL  "
                f"{self._c('[r]', self.theme.accent2, bold=True)} Check now  "
                f"{self._c('[h]', self.theme.warning, bold=True)} Hint  "
                f"{self._c('[g]', self.theme.danger, bold=True)} Give up{gif_hint}"
            )
        return lines

    def _render_duel_finished(self, width: int, compact: bool) -> list[str]:
        d = self.duel
        delta = d.rating_after - d.rating_before
        sign = "+" if delta >= 0 else ""
        o_color = self.theme.success if d.outcome == "ac" else (self.theme.warning if d.outcome == "timeout" else self.theme.danger)
        o_label = {
            "ac": f"{self.icons['ok']} ACCEPTED",
            "timeout": f"{self.icons['warn']} TIME'S UP (queued for review)",
            "gave_up": f"{self.icons['fail']} GAVE UP (queued for review)",
        }.get(d.outcome, d.outcome.upper())
        elapsed = max(0, d.ended_at - d.started_at)
        wa = sum(1 for a in d.attempts if not a.is_ac and not a.is_testing)
        anim_on = self.cfg.ui.animations
        lines: list[str] = []
        if anim_on and d.outcome == "ac" and time.time() < d.ac_burst_until:
            lines.append(self._c(animations.ac_burst_line(self._tick, self.cfg.ui.icons), self.theme.success, bold=True))

        stat_row = (
            f"{self._c('Time:', self.theme.muted)} {engine.format_duration(elapsed)}   "
            f"{self._c('Wrong tries:', self.theme.muted)} {wa}   "
            f"{self._c('Hints:', self.theme.muted)} {d.hints_used}"
        )
        rating_row = (
            f"{self._c('Rating:', self.theme.muted)} {d.rating_before} {self.icons['arrow']} "
            f"{self._c(str(d.rating_after), cf_rank_color(d.rating_after, self.theme), bold=True)} "
            f"({self._c(f'{sign}{delta}', self.theme.success if delta >= 0 else self.theme.danger, bold=True)})"
        )
        if anim_on and not compact and self.cfg.ui.animation_style != "none":
            mood = "ac" if d.outcome == "ac" else "loss"
            sp = animations.get_sprite_lines(self.cfg.ui.animation_style, mood, self._tick, self.cfg.ui.icons)
            sp_col = self.theme.success if d.outcome == "ac" else self.theme.danger
            pad_w = max(1, width - 16)
            lines.extend(
                [
                    self._align_sprite(self._c(o_label, o_color, bold=True), sp[0], pad_w, sp_col),
                    self._align_sprite(stat_row, sp[1], pad_w, sp_col),
                    self._align_sprite(rating_row, sp[2], pad_w, sp_col),
                ]
            )
        else:
            lines.extend([self._c(o_label, o_color, bold=True), stat_row, rating_row])

        if d.notes:
            lines.append(f"{self._c('Note:', self.theme.muted)} {d.notes}")
        appeal_hint = f"{self._c('[a]', self.theme.warning, bold=True)} Appeal/Recheck   " if d.outcome == "timeout" else ""
        lines.extend(
            [
                "---",
                f"{appeal_hint}"
                f"{self._c('[Enter]', self.theme.success, bold=True)} Next duel   "
                f"{self._c('[n]', self.theme.accent2, bold=True)} Add note   "
                f"{self._c('[o]', self.theme.info, bold=True)} Open   "
                f"{self._c('[Esc]', self.theme.muted)} Dashboard",
            ]
        )
        return lines

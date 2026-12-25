"""Dashboard tab renderers: header, tabs, home, review, stats, history, config."""

from __future__ import annotations

from datetime import datetime

from .. import cf_api, engine
from ..ui.charts import ascii_line_chart, sparkline
from ..ui.kitty_gif import check_media_status
from ..ui.themes import cf_rank_color, cf_rank_name, is_kitty, osc8_link
from .terminal import term_size


class DashboardViewsMixin:
    def _render_header(self, width: int) -> str:
        vr = int(self.profile["virtual_rating"])
        handle = self.profile["handle"]
        title = self._c(f"{self.icons['sword']} EloForces", self.theme.accent, bold=True)
        h_txt = self._c(handle, cf_rank_color(vr, self.theme), bold=True)
        r_txt = self._c(f"{vr}", cf_rank_color(vr, self.theme), bold=True)
        goal_diff = self.cfg.duel.target_rating - vr
        goal_str = (
            self._c(f"({goal_diff:+d} to {self.cfg.duel.target_rating})", self.theme.muted)
            if goal_diff > 0
            else self._c(f"({self.icons['star']} past {self.cfg.duel.target_rating}!)", self.theme.success)
        )
        left = f"{title}  {self._c('│', self.theme.border)}  {h_txt}  {r_txt}"
        if width >= 72:
            left += f" {goal_str}"
        return left

    def _render_tabs(self, width: int) -> str:
        labels = [
            ("1", "home", "Home"),
            ("2", "review", "Review"),
            ("3", "stats", "Stats"),
            ("4", "history", "History"),
            ("5", "config", "Config"),
        ]
        parts = []
        for num, key, name in labels:
            if self.active_tab == key:
                parts.append(self._c(f"[{num}:{name}]", self.theme.accent, bold=True))
            else:
                parts.append(self._c(f" {num}:{name} ", self.theme.muted))
        return " ".join(parts)

    def _render_home(self, width: int) -> list[str]:
        vr = int(self.profile["virtual_rating"])
        cf_r = int(self.profile.get("cf_rating", 0) or 0)
        cf_max = int(self.profile.get("cf_max_rating", 0) or 0)
        matches = self.db.list_matches(self.profile["handle"], limit=50)
        stats = engine.compute_stats(matches, vr)
        upsolve_n = len(self.db.list_upsolve(self.profile["handle"]))
        prob_n = self.db.problem_count()
        solved_n = self.db.solved_count(self.profile["handle"])

        lines = [
            f"{self._c('Virtual:', self.theme.muted)} {self._c(str(vr), cf_rank_color(vr, self.theme), bold=True)} "
            f"{self._c(f'({cf_rank_name(vr)})', self.theme.muted)}   "
            f"{self._c('CF:', self.theme.muted)} {cf_r or '—'} "
            f"{self._c(f'(peak {cf_max})', self.theme.muted) if cf_max else ''}",
            f"{self._c('Mode:', self.theme.muted)} {self._c(self.cfg.duel.default_mode, self.theme.accent2, bold=True)}   "
            f"{self._c('Blind:', self.theme.muted)} {'on' if self.cfg.duel.blind_mode else 'off'}   "
            f"{self._c('Goal:', self.theme.muted)} {self.cfg.duel.target_rating}",
            f"{self._c('DB:', self.theme.muted)} {prob_n:,} problems  ·  {solved_n:,} solved  ·  "
            f"{self._c(f'{upsolve_n} to review', self.theme.warning if upsolve_n else self.theme.muted)}",
            "---",
        ]
        if stats.total > 0:
            wr = int(round(100 * stats.wins / stats.total))
            ft = int(round(100 * stats.first_try_ac / stats.wins)) if stats.wins else 0
            lines.append(
                f"{self._c('Duels:', self.theme.muted)} {stats.total}  "
                f"({self._c(f'{stats.wins} AC', self.theme.success)} / "
                f"{self._c(f'{stats.timeouts} T/O', self.theme.warning)} / "
                f"{self._c(f'{stats.gave_ups} give-up', self.theme.danger)})   "
                f"{self._c('Win%:', self.theme.muted)} {wr}%   "
                f"{self._c('1st-try:', self.theme.muted)} {ft}%   "
                f"{self._c('Streak:', self.theme.muted)} {stats.current_streak}"
            )
            if self.cfg.ui.show_sparkline and len(stats.rating_curve) >= 2:
                sp = sparkline(stats.rating_curve, width=min(40, width - 18))
                lines.append(
                    f"{self._c('Trend:', self.theme.muted)} {self._c(sp, self.theme.accent)} "
                    f"{self._c(f'{stats.rating_curve[0]} → {stats.rating_curve[-1]}', self.theme.muted)}"
                )
        else:
            lines.append(self._c("No duels recorded yet. Press [d] to start your first push duel!", self.theme.info))

        if stats.weak_tags:
            top_weak = [f"{t} ({w}/{tot})" for t, w, tot, _ in stats.weak_tags[:3]]
            lines.append(f"{self._c('Weak tags:', self.theme.muted)} {self._c(', '.join(top_weak), self.theme.warning)}")

        lines.extend(
            [
                "---",
                f"{self._c('[d]', self.theme.accent, bold=True)} Duel ({self.cfg.duel.default_mode})   "
                f"{self._c('[p]', self.theme.accent2, bold=True)} Push   "
                f"{self._c('[u]', self.theme.accent2, bold=True)} Upsolve   "
                f"{self._c('[c]', self.theme.accent2, bold=True)} Contest",
                f"{self._c('[s]', self.theme.info, bold=True)} Sync CF   "
                f"{self._c('[t]', self.theme.info, bold=True)} Theme ({self.cfg.ui.theme})   "
                f"{self._c('[q]', self.theme.muted, bold=True)} Quit",
            ]
        )
        return lines

    def _render_review(self, width: int) -> list[str]:
        items = self.db.list_upsolve(self.profile["handle"], include_resolved=self._review_show_all)
        pending_n = sum(1 for it in items if not it["resolved_at"])
        if not items:
            return [
                self._c(f"{self.icons['ok']} Upsolve queue is empty! Clean work.", self.theme.success),
                self._c("Timed-out and given-up duels appear here automatically.", self.theme.muted),
                "---",
                f"{self._c('[a]', self.theme.muted)} Toggle resolved   {self._c('[d]', self.theme.accent)} Duel",
            ]
        self._review_cursor = max(0, min(self._review_cursor, len(items) - 1))
        header = (
            f"{self._c(f'{pending_n} pending', self.theme.warning, bold=True)}"
            f"{self._c(f'  ({len(items)} total incl. resolved)', self.theme.muted) if self._review_show_all else ''}"
        )
        lines = [header, "---"]
        page_start = max(0, self._review_cursor - 7)
        for idx_abs in range(page_start, min(len(items), page_start + 8)):
            it = items[idx_abs]
            sel = self._c("❯ ", self.theme.accent, bold=True) if idx_abs == self._review_cursor else "  "
            pid = f"{it['contest_id']}{it['problem_index']}"
            url = cf_api.problem_url(it["contest_id"], it["problem_index"])
            link = osc8_link(url, f"{pid:<8}")
            r = self._c(str(it["problem_rating"]), cf_rank_color(int(it["problem_rating"]), self.theme))
            if it["resolved_at"]:
                ed = " [ed]" if it.get("editorial_used") else ""
                state = self._c(f"resolved{ed}", self.theme.success)
            else:
                state = self._c(it["reason"], self.theme.muted)
            lines.append(f"{sel}{link} {r}  {it['problem_name'][:max(16, width - 40)]}  {state}")
            note = (it.get("display_notes") or "").strip()
            if note:
                lines.append(self._c(f"    ↳ {note[:max(16, width - 12)]}", self.theme.info))
        lines.extend(
            [
                "---",
                f"{self._c('[↑/↓]', self.theme.muted)} Move  "
                f"{self._c('[o]', self.theme.info)} Open  "
                f"{self._c('[x]', self.theme.success)} Verify  "
                f"{self._c('[e]', self.theme.warning)} Ed  "
                f"{self._c('[n]', self.theme.accent2)} Note  "
                f"{self._c('[r]', self.theme.danger)} Drop  "
                f"{self._c('[a]', self.theme.muted)} All",
            ]
        )
        return lines

    def _render_stats(self, width: int) -> list[str]:
        matches = self.db.list_matches(self.profile["handle"], limit=200)
        stats = engine.compute_stats(matches, int(self.profile["virtual_rating"]))
        lines = ascii_line_chart(
            stats.rating_curve,
            height=7,
            width=max(20, min(48, width - 22)),
            target=self.cfg.duel.target_rating,
            theme=self.theme,
        )
        lines.append("---")
        if stats.buckets:
            lines.append(self._c("By Rating Tier:", self.theme.text, bold=True))
            for label, w, t, med in stats.buckets:
                pct = int(round(100 * w / t)) if t else 0
                med_s = engine.format_duration(med) if med else "—"
                lines.append(f"  {label}   {w:2d}/{t:<2d} ({pct:3d}%)   median AC: {med_s}")
        if stats.weak_tags:
            lines.append("---")
            lines.append(self._c("Weakest Tags (recent-weighted):", self.theme.warning, bold=True))
            for tag, w, t, rr in stats.weak_tags[:6]:
                pct = int(round(100 * rr))
                col = self.theme.danger if pct < 40 else (self.theme.warning if pct < 65 else self.theme.success)
                lines.append(f"  {tag:<24} {self._c(f'{w}/{t} ({pct}%)', col)}")
        return lines

    def _render_history(self, width: int) -> list[str]:
        matches = self.db.list_matches(self.profile["handle"], limit=100)
        if not matches:
            return [self._c("No duels yet. Press [d] to start!", self.theme.muted)]
        _, rows = term_size()
        page_size = max(4, min(8, rows - 11))
        self._history_cursor = max(0, min(self._history_cursor, len(matches) - 1))
        if self._history_cursor < self._history_offset:
            self._history_offset = self._history_cursor
        elif self._history_cursor >= self._history_offset + page_size:
            self._history_offset = self._history_cursor - page_size + 1
        end_idx = min(len(matches), self._history_offset + page_size)
        lines = [
            f"{self._c('Recent Duels', self.theme.text, bold=True)}  "
            f"{self._c(f'({self._history_offset + 1}–{end_idx} of {len(matches)})', self.theme.muted)}",
            "---",
        ]
        page = matches[self._history_offset : end_idx]
        for idx_rel, m in enumerate(page):
            idx_abs = self._history_offset + idx_rel
            sel = self._c("❯ ", self.theme.accent, bold=True) if idx_abs == self._history_cursor else "  "
            pid = f"{m['contest_id']}{m['problem_index']}"
            url = cf_api.problem_url(m["contest_id"], m["problem_index"])
            link = osc8_link(url, f"{pid:<7}")
            delta = int(m["rating_after"]) - int(m["rating_before"])
            sign = "+" if delta >= 0 else ""
            d_col = self.theme.success if delta >= 0 else self.theme.danger
            outcome = str(m["outcome"])
            o_icon = self.icons["ok"] if outcome == "ac" else self.icons["fail"]
            o_col = self.theme.success if outcome == "ac" else (self.theme.warning if outcome == "timeout" else self.theme.danger)
            o_tag = {"ac": "AC ", "timeout": "T/O", "gave_up": "G/U"}.get(outcome, outcome[:3])
            dt = datetime.fromtimestamp(int(m["started_at"])).strftime("%m-%d")
            dur = engine.format_duration(max(0, int(m["ended_at"] or m["started_at"]) - int(m["started_at"])))
            mid_s = f"#{m['id']:<3}"
            lines.append(
                f"{sel}{self._c(o_icon, o_col)} {self._c(mid_s, self.theme.muted)} {dt}  "
                f"{link} {m['problem_rating']:<4} {self._c(o_tag, o_col)} {m['mode']:<7} "
                f"{dur:>6}  {self._c(f'{sign}{delta:>3}', d_col)}"
            )
            note = (m.get("notes") or "").strip()
            if note:
                lines.append(self._c(f"      ↳ {note[:max(16, width - 14)]}", self.theme.info))
        lines.extend(
            [
                "---",
                f"{self._c('[↑/↓]', self.theme.muted)} Move  "
                f"{self._c('[a]', self.theme.warning)} Appeal T/O  "
                f"{self._c('[n]', self.theme.accent2)} Note  "
                f"{self._c('[o]', self.theme.info)} Open  "
                f"{self._c('[d]', self.theme.accent)} Duel",
            ]
        )
        return lines

    def _render_config(self, width: int) -> list[str]:
        return [
            self._c("Active Settings", self.theme.text, bold=True),
            "---",
            f"  Bound handle:   {self._c(self.cfg.bound_handle or '(none)', self.theme.accent)}",
            f"  Theme:          {self._c(self.cfg.ui.theme, self.theme.accent2)}  {self._c('[t] cycle', self.theme.muted)}",
            f"  Border / Icons: {self.cfg.ui.border} / {self.cfg.ui.icons}",
            f"  Default mode:   {self.cfg.duel.default_mode}",
            f"  Blind mode:     {'on' if self.cfg.duel.blind_mode else 'off'}  {self._c('[b] toggle', self.theme.muted)}",
            f"  Min contest ID: {self.cfg.duel.min_contest_id}",
            f"  Poll interval:  {self.cfg.duel.poll_interval_sec}s",
            f"  Target rating:  {self.cfg.duel.target_rating}",
            f"  Notifications:  {'on' if self.cfg.ui.notifications else 'off'}  {self._c('[n] toggle', self.theme.muted)}",
            f"  Animations:     {'on' if self.cfg.ui.animations else 'off'} ({self.cfg.ui.animation_style})  "
            f"{self._c('[a] toggle · [m] style', self.theme.muted)}",
            f"  Side art:       {'on' if self.cfg.ui.side_art else 'off'} "
            f"(height {self.cfg.ui.side_art_height}r, min width {self.cfg.ui.side_art_min_width} cols)  "
            f"{self._c('[v] toggle', self.theme.muted)}",
            f"  Kitty GIF:      {'ready' if check_media_status()['kitty_gif_ready'] else 'unavailable'} "
            f"(side: {'set' if self.cfg.ui.side_gif else 'built-in'}, duel: {'set' if self.cfg.ui.duel_gif else '—'})",
            f"  Kitty tab:      {'on' if self.cfg.ui.kitty_tab_title else 'off'} (detected: {'yes' if is_kitty() else 'no'})",
            "---",
            self._c("Tip: run `eloforces config set <key> <val>` for full customization.", self.theme.muted),
        ]

"""Main EloForces TUI application class and launcher helpers."""

from __future__ import annotations

import threading
import time
from typing import Any

from .. import cf_api, desktop
from ..config import AppConfig, VALID_ANIM_STYLES, VALID_THEMES, save_config
from ..db import Database
from ..ui import pixel_art
from ..ui.kitty_gif import KittyGifPlayer
from ..ui.themes import Theme, fg, get_icons, render_box, resolve_theme, truncate_visible
from .duel_controller import DuelControllerMixin
from .keys import KeyHandlersMixin
from .state import DuelState
from .terminal import AltScreen, clear_write, consume_resize_flag, read_key, term_size
from .views_dashboard import DashboardViewsMixin
from .views_duel import DuelViewsMixin


class EloForcesTUI(
    DuelControllerMixin,
    DuelViewsMixin,
    DashboardViewsMixin,
    KeyHandlersMixin,
):
    TABS = ("home", "review", "stats", "history", "config")

    def __init__(self, db: Database, cfg: AppConfig, profile: dict[str, Any]) -> None:
        self.db = db
        self.cfg = cfg
        self.profile = profile
        self.theme: Theme = resolve_theme(cfg.ui)
        self.icons = get_icons(cfg.ui.icons)
        self.active_tab = "home"
        self.message = ""
        self.message_color = ""
        self.duel: DuelState | None = None
        self.running = True
        self._lock = threading.Lock()
        self._poll_wake = threading.Event()
        self._poll_thread: threading.Thread | None = None
        self._stop_poll = threading.Event()
        self._exclude_ids: set[tuple[int, str]] = set()
        self._review_cursor = 0
        self._review_show_all = False
        self._history_offset = 0
        self._history_cursor = 0
        self._duel_opts: dict[str, Any] = {}
        self._alt = AltScreen()
        self._tick = 0
        self._gif = KittyGifPlayer(image_id=77)
        self._gif_enabled = True
        self._last_tab_rendered = ""
        self._last_term_size = (0, 0)
        self._dirty = True
        self._force_full_clear = False
        self._last_rendered_out = ""
        self._last_mood = "idle"
        self._mood_started_at = time.monotonic()
        self._last_halfblock_frame: tuple[str, int] | None = None
        self._left_cache_key: tuple[Any, ...] | None = None
        self._left_cache: tuple[list[str], bool] | None = None

    def _c(self, text: str, color: str, **kw: Any) -> str:
        return fg(text, color, is_ansi=self.theme.is_ansi, **kw)

    def _prompt_line(self, prompt_text: str) -> str:
        return self._alt.prompt_line(fg(prompt_text, self.theme.accent, bold=True, is_ansi=self.theme.is_ansi))

    def _set_msg(self, text: str, color: str = "") -> None:
        self.message = text
        self.message_color = color or self.theme.info
        self._dirty = True

    def _clear_msg(self) -> None:
        self.message = ""
        self.message_color = ""
        self._dirty = True

    def _switch_tab(self, tab: str) -> None:
        if tab != self.active_tab:
            self.active_tab = tab
            self._clear_msg()
            self._dirty = True

    def _reload_profile(self) -> None:
        fresh = self.db.get_profile(self.profile["handle"])
        if fresh:
            self.profile = fresh

    def _cycle_theme(self) -> None:
        idx = VALID_THEMES.index(self.cfg.ui.theme) if self.cfg.ui.theme in VALID_THEMES else 0
        new_theme = VALID_THEMES[(idx + 1) % len(VALID_THEMES)]
        self.cfg.ui.theme = new_theme
        save_config(self.cfg)
        self.theme = resolve_theme(self.cfg.ui)
        self._set_msg(f"Theme switched to {new_theme}", self.theme.accent)

    def _cycle_anim_style(self) -> None:
        cur = self.cfg.ui.animation_style
        idx = VALID_ANIM_STYLES.index(cur) if cur in VALID_ANIM_STYLES else 0
        nxt = VALID_ANIM_STYLES[(idx + 1) % len(VALID_ANIM_STYLES)]
        self.cfg.ui.animation_style = nxt
        save_config(self.cfg)
        self._set_msg(f"Animation style: {nxt}", self.theme.accent)

    def _has_any_gif(self) -> bool:
        return any(
            (self.cfg.ui.side_gif, self.cfg.ui.duel_gif, self.cfg.ui.ac_gif, self.cfg.ui.wa_gif, self.cfg.ui.timeout_gif)
        )

    def _side_mood(self) -> str:
        if self.active_tab == "duel" and self.duel is not None:
            d = self.duel
            now = time.time()
            if d.phase in ("running", "judging"):
                if now < d.wa_flash_until:
                    return "hit"
                if d.phase == "judging":
                    return "cruise_3"
                elapsed = max(0.0, now - d.started_at)
                ratio = elapsed / max(1.0, float(d.time_limit_sec))
                return pixel_art.cruise_state_for_progress(ratio)
            if d.phase == "finished":
                if d.outcome == "ac":
                    return "ac"
                if d.outcome == "timeout":
                    if d.crash_started_at > 0 and (now - d.crash_started_at) < 1.95:
                        return "crash"
                    return "wreck"
                return "loss"
        return "idle"

    def _active_gif_slot(self, *, for_side_panel: bool = False) -> tuple[str, str, bool]:
        """Return (custom_gif_path, builtin_mood, loop)."""
        if not self._gif_enabled:
            return "", "", True
        if self.active_tab == "duel" and self.duel is not None:
            d = self.duel
            if d.phase in ("running", "judging"):
                if time.time() < d.wa_flash_until and self.cfg.ui.wa_gif:
                    return self.cfg.ui.wa_gif, "", False
                if self.cfg.ui.duel_gif:
                    return self.cfg.ui.duel_gif, "", True
            elif d.phase == "finished":
                if d.outcome == "ac" and self.cfg.ui.ac_gif:
                    return self.cfg.ui.ac_gif, "", True
                if d.outcome != "ac" and self.cfg.ui.timeout_gif:
                    return self.cfg.ui.timeout_gif, "", True

        if for_side_panel:
            if self.cfg.ui.side_gif:
                return self.cfg.ui.side_gif, "", True
            if self.cfg.ui.animations:
                mood = self._side_mood()
                _, _, default_loop = pixel_art.STATE_SPECS.get(mood, (1, 150, True))
                return "", mood, default_loop
        return "", "", True

    def _mood_elapsed(self, mood: str) -> float:
        now = time.monotonic()
        if mood != self._last_mood:
            self._last_mood = mood
            self._mood_started_at = now
        return max(0.0, now - self._mood_started_at)

    def _verify_and_resolve_review(self, contest_id: int, index: str, *, editorial: bool = False) -> None:
        handle = self.profile["handle"]
        pid = f"{contest_id}{index}"
        if not self.db.is_solved(handle, contest_id, index):
            self._set_msg(f"Checking Codeforces for AC on {pid}…", self.theme.info)
            self._render()
            try:
                solved, ok_ts = cf_api.has_solved_problem(handle, contest_id, index)
            except cf_api.CFAPIError as exc:
                self._set_msg(f"Could not verify {pid} on CF: {exc}", self.theme.danger)
                return
            if not solved:
                self._set_msg(
                    f"{pid} is not solved on Codeforces yet! Submit AC first (or press [r] to remove).",
                    self.theme.warning,
                )
                return
            self.db.save_solved(handle, [(contest_id, index, ok_ts)])

        self.db.resolve_upsolve(handle, contest_id, index, editorial_used=editorial)
        self._set_msg(f"Verified AC! Marked {pid} resolved{' (editorial)' if editorial else ''}.", self.theme.success)

    def _handle_sync(self) -> None:
        self._set_msg("Syncing Codeforces problemset & solved cache…", self.theme.info)
        self._render()
        try:
            probs = cf_api.fetch_problemset()
            pn = self.db.save_problems(probs)
            solved = cf_api.fetch_all_solved(self.profile["handle"])
            sn = self.db.save_solved(self.profile["handle"], solved)
            info = cf_api.fetch_user_info(self.profile["handle"])
            self.db.upsert_profile(
                info["handle"],
                int(self.profile["virtual_rating"]),
                info["rating"],
                info["max_rating"],
                info["rank"],
            )
            self.db.mark_synced(info["handle"])
            self._reload_profile()
            self._set_msg(f"Synced {pn:,} problems & {sn:,} solved!", self.theme.success)
        except cf_api.CFAPIError as exc:
            self._set_msg(f"Sync failed: {exc}", self.theme.danger)

    def _compute_layout(self, cols: int) -> tuple[bool, bool, int, int]:
        """Return (compact, show_side_art, left_box_width, right_box_width)."""
        compact = cols < self.cfg.ui.compact_width
        min_side = max(84, int(self.cfg.ui.side_art_min_width))
        show_side = self.cfg.ui.side_art and self._gif_enabled and (cols >= min_side)
        if show_side:
            # Keep left panel comfortable and let right pixel-art panel span the rest of the window
            gap = 2
            avail = cols - 2 - gap
            left_w = max(62, min(86, int(avail * 0.60)))
            right_w = avail - left_w
            if right_w < 22:
                show_side = False
                left_w = max(38, min(cols - 2, 92))
                right_w = 0
        else:
            left_w = max(38, min(cols - 2, 92))
            right_w = 0
        return compact, show_side, left_w, right_w

    def _build_left_box(self, compact: bool, left_w: int, rows: int) -> tuple[list[str], bool]:
        is_duel = self.active_tab == "duel" and self.duel is not None
        cache_key = (
            self.active_tab,
            left_w,
            rows,
            compact,
            self.theme.name,
            self.cfg.ui.border,
            self.cfg.ui.icons,
        )
        # Reuse the dashboard left box during idle half-block animation ticks to avoid SQLite churn.
        if (
            not is_duel
            and not self._dirty
            and self._left_cache is not None
            and self._left_cache_key == cache_key
        ):
            return self._left_cache

        if is_duel:
            title = f"{self.icons['sword']} EloForces Duel"
            body = self._render_duel(left_w)
            use_outer_header = False
        else:
            title = self._render_header(left_w)
            body = [self._render_tabs(left_w), "---"]
            if self.active_tab == "home":
                body.extend(self._render_home(left_w))
            elif self.active_tab == "review":
                body.extend(self._render_review(left_w))
            elif self.active_tab == "stats":
                body.extend(self._render_stats(left_w))
            elif self.active_tab == "history":
                body.extend(self._render_history(left_w))
            elif self.active_tab == "config":
                body.extend(self._render_config(left_w))
            use_outer_header = not compact

        left_box = render_box(
            body,
            title=title if not use_outer_header else "EloForces",
            width=left_w,
            theme=self.theme,
            border_style=self.cfg.ui.border,
        )
        left_lines = left_box.split("\n")
        if not is_duel:
            self._left_cache_key = cache_key
            self._left_cache = (left_lines, use_outer_header)
        return left_lines, use_outer_header

    def _render_frame_strings(self, cols: int, rows: int) -> tuple[str, dict[str, int | str | bool] | None]:
        """Build rendered screen text and optional Kitty GIF placement metadata."""
        compact, show_side, left_w, right_w = self._compute_layout(cols)
        left_lines, use_outer_header = self._build_left_box(compact, left_w, rows)
        gif_spec: dict[str, int | str | bool] | None = None

        if show_side:
            # Borderless right-side pixel art with fixed height AND fixed y position (independent of left panel)
            header_rows = 1 if use_outer_header else 0
            left_h = len(left_lines)
            fixed_art_row = 2  # 1-indexed screen row (always anchored just below header line)
            art_pad_top = max(0, fixed_art_row - (header_rows + 1))
            max_screen_art_h = max(4, rows - fixed_art_row - (1 if self.message else 0))
            art_h = min(int(self.cfg.ui.side_art_height), max_screen_art_h)
            mood = self._side_mood()
            mood_elapsed = self._mood_elapsed(mood)
            side_gif_path, builtin_mood, should_loop = self._active_gif_slot(for_side_panel=True)
            use_kitty_gif = bool(side_gif_path or builtin_mood) and self._gif.is_supported and art_h >= 4

            if use_kitty_gif:
                # Leave blank canvas on the right; Kitty draws crisp transparent GIF over it
                art_lines = [" " * right_w for _ in range(art_h)]
                self._last_halfblock_frame = None
            else:
                art_lines = pixel_art.render_halfblock_art(
                    right_w,
                    art_h,
                    self._tick,
                    mood=mood,
                    elapsed_sec=mood_elapsed,
                    theme=self.theme,
                    color_enabled=True,
                )
                self._last_halfblock_frame = (mood, pixel_art.frame_index_for_mood(mood, self._tick, elapsed_sec=mood_elapsed))

            right_total_h = art_pad_top + art_h
            canvas_h = max(left_h, right_total_h)
            padded_left = left_lines + ([" " * left_w] * max(0, canvas_h - left_h))
            art_pad_bot = max(0, canvas_h - right_total_h)
            padded_right = ([" " * right_w] * art_pad_top) + art_lines + ([" " * right_w] * art_pad_bot)
            merged = [f"{l}  {r}" for l, r in zip(padded_left, padded_right)]
            total_w = left_w + 2 + right_w
            if use_outer_header:
                out = f" {self._render_header(total_w)}\n" + "\n".join(merged)
            else:
                out = "\n".join(merged)

            if use_kitty_gif:
                gif_spec = {
                    "path": side_gif_path,
                    "builtin_mood": builtin_mood,
                    "row": fixed_art_row,  # Always fixed, never shifts with left panel height
                    "col": left_w + 3,     # left_w + 2(gap) + 1(1-idx), no border
                    "max_rows": art_h,
                    "max_cols": right_w,
                    "loop": should_loop,
                    "center_in_cols": right_w,
                }
        else:
            left_box = "\n".join(left_lines)
            out = f" {self._render_header(left_w)}\n{left_box}" if use_outer_header else left_box
            gif_path, builtin_mood, should_loop = self._active_gif_slot(for_side_panel=False)
            if not compact and (gif_path or builtin_mood) and self._gif.is_supported:
                text_height = len(out.split("\n")) + (1 if self.message else 0)
                avail_gif_rows = max(0, rows - text_height - 2)
                if avail_gif_rows >= 4:
                    gif_rows = min(self.cfg.ui.gif_height, avail_gif_rows)
                    gif_spec = {
                        "path": gif_path,
                        "builtin_mood": builtin_mood,
                        "row": text_height + 2,
                        "col": max(2, (left_w - min(36, gif_rows * 3)) // 2),
                        "max_rows": gif_rows,
                        "max_cols": max(12, left_w - 4),
                        "loop": should_loop,
                        "center_in_cols": 0,
                    }

        if self.message:
            msg_line = truncate_visible(self.message, max(10, cols - 2))
            out += "\n " + self._c(msg_line, self.message_color or self.theme.info)
        return out, gif_spec

    def _render(self, size: tuple[int, int] | None = None) -> None:
        cols, rows = size if size is not None else term_size()
        resized = (cols, rows) != self._last_term_size
        tab_changed = self.active_tab != self._last_tab_rendered
        full_clear = resized or self._force_full_clear
        self._last_term_size = (cols, rows)
        self._last_tab_rendered = self.active_tab
        self._force_full_clear = False

        out, gif_spec = self._render_frame_strings(cols, rows)
        self._dirty = False

        if full_clear or tab_changed:
            self._gif.clear()
        if full_clear or tab_changed or out != self._last_rendered_out:
            # No trailing newline: avoids scrolling row `rows` and shifting Kitty images.
            clear_write(out, full_clear=full_clear)
            self._last_rendered_out = out

        if gif_spec is not None:
            builtin_mood = str(gif_spec.get("builtin_mood") or "")
            if builtin_mood:
                self._gif.show_media(
                    f"builtin:ufo:{builtin_mood}:4",
                    lambda m=builtin_mood: pixel_art.build_encoded_media(m, scale=4),
                    row=int(gif_spec["row"]),
                    col=int(gif_spec["col"]),
                    max_rows=int(gif_spec["max_rows"]),
                    max_cols=int(gif_spec["max_cols"]),
                    loop=bool(gif_spec["loop"]),
                    center_in_cols=int(gif_spec["center_in_cols"]),
                )
            else:
                self._gif.show(
                    str(gif_spec["path"]),
                    row=int(gif_spec["row"]),
                    col=int(gif_spec["col"]),
                    max_rows=int(gif_spec["max_rows"]),
                    max_cols=int(gif_spec["max_cols"]),
                    loop=bool(gif_spec["loop"]),
                    center_in_cols=int(gif_spec["center_in_cols"]),
                )
        else:
            self._gif.clear()

    def _next_wait(self, show_side: bool) -> tuple[bool, float]:
        """Return (active_anim, poll_timeout_sec)."""
        now = time.time()
        duel_active = (
            self.active_tab == "duel"
            and self.duel is not None
            and (
                self.duel.phase in ("running", "judging")
                or now < self.duel.ac_burst_until
                or (self.duel.crash_started_at > 0 and now - self.duel.crash_started_at < 2.2)
            )
        )
        hb_side = show_side and not self._gif.is_supported and self.cfg.ui.animations
        if not self.cfg.ui.animations:
            return False, (0.35 if duel_active else 0.5)
        if hb_side:
            mood = self._side_mood()
            delay_ms = pixel_art.STATE_SPECS.get(mood, (1, 150, True))[1]
            return True, max(0.05, min(0.18, delay_ms / 1000.0))
        if duel_active:
            return True, 0.18
        return False, 0.5

    def run(self, *, duel_only: bool = False) -> None:
        self._alt.enter()
        needs_render = True
        try:
            while self.running:
                self._check_timer()
                sz = term_size()
                _, show_side, _, _ = self._compute_layout(sz[0])
                active_anim, wait = self._next_wait(show_side)
                duel_running = self.active_tab == "duel" and self.duel is not None and self.duel.phase in ("running", "judging")
                resized = sz != self._last_term_size
                hb_due = False
                if show_side and not self._gif.is_supported and self.cfg.ui.animations:
                    mood = self._side_mood()
                    fi = pixel_art.frame_index_for_mood(mood, self._tick, elapsed_sec=self._mood_elapsed(mood))
                    hb_due = self._last_halfblock_frame != (mood, fi)

                if needs_render or self._dirty or self._force_full_clear or resized or active_anim or duel_running or hb_due:
                    self._render(size=sz)
                    needs_render = False

                key = read_key(timeout=wait)
                if consume_resize_flag():
                    self._gif.clear()
                    needs_render = True
                    continue
                if active_anim or duel_running:
                    self._tick += 1
                if key is not None:
                    self._handle_key(key, duel_only=duel_only)
                    self._dirty = True
                    needs_render = True
        finally:
            self._stop_polling()
            self._gif.clear()
            self._alt.leave()
            desktop.reset_kitty_tab_title(enabled=self.cfg.ui.kitty_tab_title)


def launch_dashboard(db: Database, cfg: AppConfig, profile: dict[str, Any]) -> None:
    EloForcesTUI(db, cfg, profile).run(duel_only=False)


def launch_duel(db: Database, cfg: AppConfig, profile: dict[str, Any], **opts: Any) -> bool:
    app = EloForcesTUI(db, cfg, profile)
    if not app.prepare_duel(**opts):
        return False
    app.run(duel_only=True)
    return True

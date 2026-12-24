"""Account, sync, dashboard, and status CLI commands."""

from __future__ import annotations

import difflib
import sys

import click

from .. import cf_api, engine, tui
from ..config import VALID_SEED_POLICIES, config_path, load_config, save_config
from ..db import Database
from ..ui.charts import sparkline
from ..ui.kitty_gif import check_media_status
from ..ui.themes import cf_rank_color, fg, is_kitty, render_box
from .helpers import (
    SmartCommand,
    complete_handles,
    ensure_problems,
    fail,
    hint,
    require_profile,
    say,
    ui_ctx,
)


def sync_action(db: Database, handle: str, *, problems_only: bool = False, solved_only: bool = False) -> None:
    _, th, ic, col = ui_ctx()
    if not solved_only:
        click.echo(fg("Fetching Codeforces problemset…", th.info, enabled=col, is_ansi=th.is_ansi))
        try:
            probs = cf_api.fetch_problemset()
            pn = db.save_problems(probs)
            click.echo(fg(f"{ic['ok']} Saved {pn:,} problems.", th.success, enabled=col, is_ansi=th.is_ansi))
        except cf_api.CFAPIError as exc:
            fail(f"Could not sync problemset: {exc}", "Check your internet connection or try again shortly.")

    if not problems_only and handle:
        click.echo(fg(f"Syncing solved submissions for {handle}…", th.info, enabled=col, is_ansi=th.is_ansi))
        try:
            solved = cf_api.fetch_all_solved(handle)
            sn = db.save_solved(handle, solved)
            info = cf_api.fetch_user_info(handle)
            prof = db.get_profile(handle)
            vr = int(prof["virtual_rating"]) if prof else (info["rating"] or 1200)
            db.upsert_profile(info["handle"], vr, info["rating"], info["max_rating"], info["rank"])
            db.mark_synced(info["handle"])
            click.echo(
                fg(
                    f"{ic['ok']} Cached {sn:,} solved problems for {info['handle']} "
                    f"(CF {info['rating']} / peak {info['max_rating']}).",
                    th.success,
                    enabled=col,
                    is_ansi=th.is_ansi,
                )
            )
        except cf_api.CFAPIError as exc:
            fail(f"Could not sync solved history: {exc}", "Try `eloforces sync --solved-only` later.")


@click.command(cls=SmartCommand)
def ui() -> None:
    """Launch the full-screen interactive dashboard TUI."""
    cfg = load_config()
    db = Database()
    profile = require_profile(db, cfg)
    ensure_problems(db)
    if not sys.stdin.isatty():
        fail("Interactive TUI requires a terminal (TTY).", "Use `eloforces status` or `eloforces stats` in pipes.")
    tui.launch_dashboard(db, cfg, profile)


@click.command(cls=SmartCommand)
@click.argument("handle", required=False, shell_complete=complete_handles)
@click.option(
    "--seed",
    type=click.Choice(VALID_SEED_POLICIES),
    default=None,
    help="Initial virtual rating: current, midpoint (avg current & peak), max, or custom.",
)
@click.option("--rating", type=int, default=None, help="Manual starting virtual rating (implies --seed custom).")
@click.option("--list", "show_list", is_flag=True, help="List all saved handles.")
@click.option("--no-sync", is_flag=True, help="Bind without downloading problemset/solved cache.")
def bind(handle: str | None, seed: str | None, rating: int | None, show_list: bool, no_sync: bool) -> None:
    """Bind your default Codeforces handle and seed your virtual rating."""
    cfg, th, ic, col = ui_ctx()
    db = Database()

    if show_list:
        profiles = db.list_profiles()
        if not profiles:
            say("No handles bound yet. Run `eloforces bind <handle>`.", "muted")
            return
        lines = []
        for p in profiles:
            mark = fg(f"{ic['ok']} ", th.success, enabled=col, is_ansi=th.is_ansi) if p["handle"].lower() == cfg.bound_handle.lower() else "  "
            rcol = cf_rank_color(int(p["virtual_rating"]), th)
            h_pad = f"{p['handle']:<20}"
            lines.append(
                f"{mark}{fg(h_pad, rcol, bold=True, enabled=col, is_ansi=th.is_ansi)} "
                f"virtual {p['virtual_rating']:<4}  CF {p['cf_rating']} (peak {p['cf_max_rating']})  "
                f"duels: {p['matches_played']}"
            )
        click.echo(render_box(lines, title="Bound Profiles", width=68, theme=th, border_style=cfg.ui.border, color_enabled=col))
        return

    if not handle:
        if sys.stdin.isatty():
            handle = click.prompt("Enter your Codeforces handle").strip()
        else:
            fail(
                "Missing Codeforces handle.",
                "Usage: `eloforces bind <your_handle>` (e.g. `eloforces bind tourist`).",
            )
    if not handle:
        fail("Handle cannot be empty.", "Usage: `eloforces bind <your_handle>`.")

    click.echo(fg(f"Looking up '{handle}' on Codeforces…", th.info, enabled=col, is_ansi=th.is_ansi))
    try:
        info = cf_api.fetch_user_info(handle)
    except cf_api.CFAPIError as exc:
        fail(str(exc), "Double-check the spelling of your Codeforces handle.")

    policy = "custom" if rating is not None else (seed or cfg.duel.seed_policy)
    if policy == "custom" and rating is None:
        if sys.stdin.isatty():
            rating = click.prompt("Starting virtual rating", type=int, default=info["rating"] or 1900)
        else:
            fail("--seed custom requires --rating <N>.", "Example: `eloforces bind <handle> --rating 1950`.")

    initial_vr = engine.seed_virtual_rating(info["rating"], info["max_rating"], policy, custom=rating)
    existing = db.get_profile(info["handle"])
    prof = db.upsert_profile(info["handle"], initial_vr, info["rating"], info["max_rating"], info["rank"])
    if existing and rating is not None:
        db.update_virtual_rating(info["handle"], rating, increment_matches=False)
        prof["virtual_rating"] = rating

    cfg.bound_handle = info["handle"]
    save_config(cfg)

    click.echo(
        fg(f"{ic['ok']} Bound handle: ", th.success, bold=True, enabled=col, is_ansi=th.is_ansi)
        + fg(info["handle"], cf_rank_color(info["rating"], th), bold=True, enabled=col, is_ansi=th.is_ansi)
        + f"  (CF {info['rating']} / peak {info['max_rating']} · virtual rating {prof['virtual_rating']})"
    )
    if not no_sync:
        sync_action(db, info["handle"], problems_only=False, solved_only=(db.problem_count() > 0))
    hint("Ready! Run `eloforces duel` to start your first push duel, or `eloforces` for the dashboard.")


@click.command(cls=SmartCommand)
@click.argument("handle", required=False, shell_complete=complete_handles)
def switch(handle: str | None) -> None:
    """Switch the active bound handle between saved profiles."""
    cfg = load_config()
    db = Database()
    profiles = db.list_profiles()
    if not profiles:
        fail("No saved profiles yet.", "Run `eloforces bind <handle>` first.")
    if not handle:
        names = [p["handle"] for p in profiles]
        fail("Missing handle to switch to.", f"Saved handles: {', '.join(names)}. Usage: `eloforces switch <handle>`.")
    prof = db.get_profile(handle)
    if not prof:
        close = difflib.get_close_matches(handle, [p["handle"] for p in profiles], n=2, cutoff=0.4)
        sug = f"Did you mean '{close[0]}'?" if close else f"Saved handles: {', '.join(p['handle'] for p in profiles)}."
        fail(f"Profile '{handle}' not found.", f"{sug} Or run `eloforces bind {handle}`.")
    cfg.bound_handle = prof["handle"]
    save_config(cfg)
    say(f"Switched active handle to {prof['handle']} (virtual rating {prof['virtual_rating']}).", "success", bold=True)


@click.command(cls=SmartCommand)
@click.option("--full", is_flag=True, help="Refresh both problemset and solved history.")
@click.option("--problems-only", is_flag=True, help="Only refresh the Codeforces problemset.")
@click.option("--solved-only", is_flag=True, help="Only refresh solved submissions for your bound handle.")
def sync(full: bool, problems_only: bool, solved_only: bool) -> None:
    """Sync Codeforces problemset and your solved submissions cache."""
    if problems_only and solved_only:
        fail("Choose either --problems-only or --solved-only, not both.", "Use `eloforces sync --full` for both.")
    cfg = load_config()
    db = Database()
    handle = cfg.bound_handle
    if not problems_only and not handle:
        hint("No handle bound yet — syncing problemset only. Bind later with `eloforces bind <handle>`.")
        problems_only = True
    sync_action(db, handle, problems_only=problems_only, solved_only=solved_only and not full)


@click.command(cls=SmartCommand)
def status() -> None:
    """Quick one-glance summary of your profile, DB, and config."""
    cfg, th, ic, col = ui_ctx()
    db = Database()
    prof = db.get_profile(cfg.bound_handle) if cfg.bound_handle else None
    lines = []
    if prof:
        vr = int(prof["virtual_rating"])
        lines.append(
            f"Handle:  {fg(prof['handle'], cf_rank_color(vr, th), bold=True, enabled=col, is_ansi=th.is_ansi)}  "
            f"Virtual: {vr}  CF: {prof['cf_rating']} (peak {prof['cf_max_rating']})"
        )
        ms = db.list_matches(prof["handle"], limit=30)
        st = engine.compute_stats(ms, vr)
        if len(st.rating_curve) >= 2:
            lines.append(f"Trend:   {fg(sparkline(st.rating_curve, 32), th.accent, enabled=col, is_ansi=th.is_ansi)}")
        lines.append(f"Solved:  {db.solved_count(prof['handle']):,} cached   Review queue: {len(db.list_upsolve(prof['handle']))}")
    else:
        lines.append(fg("No handle bound. Run `eloforces bind <handle>`.", th.warning, enabled=col, is_ansi=th.is_ansi))
    media_st = check_media_status()
    gif_state = "ready" if media_st["kitty_gif_ready"] else ("need kitty" if not media_st["kitty"] else "install Pillow")
    lines.extend(
        [
            f"DB:      {db.problem_count():,} rated problems  ({db.path})",
            f"Theme:   {cfg.ui.theme}  ·  Border: {cfg.ui.border}  ·  Icons: {cfg.ui.icons}",
            f"Anim:    {'on' if cfg.ui.animations else 'off'} ({cfg.ui.animation_style})  ·  Kitty GIF: {gif_state}",
            f"Kitty:   {'detected' if is_kitty() else 'not detected'}   Config: {config_path()}",
        ]
    )
    click.echo(render_box(lines, title=f"{ic['sword']} EloForces Status", width=72, theme=th, border_style=cfg.ui.border, color_enabled=col))

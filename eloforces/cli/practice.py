"""Practice commands: duel, review, appeal, notes, and blacklist."""

from __future__ import annotations

import difflib
import sys
from datetime import datetime

import click

from .. import cf_api, engine, tui
from ..config import VALID_MODES, load_config
from ..db import Database
from ..ui.themes import cf_rank_color, fg, osc8_link, render_box
from .helpers import (
    SmartCommand,
    complete_handles,
    complete_tags,
    ensure_problems,
    fail,
    hint,
    require_profile,
    say,
    ui_ctx,
)


@click.command(cls=SmartCommand)
@click.option("--mode", type=click.Choice(VALID_MODES), default=None, help="Matchmaking mode preset.")
@click.option("--tags", default="", shell_complete=complete_tags, help="Comma-separated tags (e.g. dp,trees).")
@click.option("--min", "min_rating", type=int, default=None, help="Minimum problem rating override.")
@click.option("--max", "max_rating", type=int, default=None, help="Maximum problem rating override.")
@click.option("--blind/--no-blind", default=None, help="Hide tags & exact rating during the duel.")
@click.option("--all-contests", is_flag=True, help="Include older contests (ignores min_contest_id).")
@click.option("--time", "time_min", type=int, default=None, help="Override time limit in minutes.")
@click.option("--open", "auto_open", is_flag=True, help="Open the problem URL in browser immediately on start.")
def duel(
    mode: str | None,
    tags: str,
    min_rating: int | None,
    max_rating: int | None,
    blind: bool | None,
    all_contests: bool,
    time_min: int | None,
    auto_open: bool,
) -> None:
    """Start a timed practice duel with live submission tracking."""
    cfg = load_config()
    db = Database()
    profile = require_profile(db, cfg)
    ensure_problems(db)
    if min_rating is not None and max_rating is not None and min_rating > max_rating:
        fail(
            f"--min ({min_rating}) cannot be greater than --max ({max_rating}).",
            f"Did you mean `--min {max_rating} --max {min_rating}`?",
        )
    if time_min is not None and time_min < 1:
        fail("--time must be at least 1 minute.", "Example: `eloforces duel --time 45`.")

    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else None
    if tag_list and not mode:
        mode = "tag"
    if tag_list:
        known = set(db.list_tags())
        if known:
            for t in tag_list:
                if t not in known:
                    close = difflib.get_close_matches(t, sorted(known), n=3, cutoff=0.45)
                    sug = f"Did you mean: {', '.join(close)}?" if close else "Press Tab after `--tags ` to see valid tags."
                    fail(f"Unknown Codeforces tag '{t}'.", sug)

    if auto_open:
        cfg.duel.auto_open_browser = True

    if not sys.stdin.isatty():
        prob, window = engine.pick_problem(
            db, cfg, profile, mode=mode, tags=tag_list,
            min_rating=min_rating, max_rating=max_rating,
            min_contest_id=0 if all_contests else None,
        )
        if not prob:
            fail(f"No unsolved problems found in range {window[0]}–{window[1]}.", "Try `--all-contests` or wider `--min/--max`.")
        url = cf_api.problem_url(prob["contest_id"], prob["problem_index"])
        click.echo(f"{prob['contest_id']}{prob['problem_index']} ({prob['rating']}) {prob['name']}\n{url}")
        return

    ok = tui.launch_duel(
        db,
        cfg,
        profile,
        mode=mode,
        tags=tag_list,
        min_rating=min_rating,
        max_rating=max_rating,
        min_contest_id=0 if all_contests else None,
        blind=blind,
        time_override_min=time_min,
    )
    if not ok:
        fail(
            "No unsolved problems matched your filters.",
            "Try `--all-contests`, removing `--tags`, or widening `--min`/`--max`.",
        )


@click.command(cls=SmartCommand)
@click.option("--all", "show_all", is_flag=True, help="Include already resolved items.")
@click.option("--resolve", default="", help="Mark a problem ID as upsolved after verifying AC on CF (e.g. 2048E).")
@click.option("--editorial", is_flag=True, help="With --resolve, record that you used the editorial.")
@click.option("--note", default="", help="Optional note when resolving a problem.")
@click.option("--force", is_flag=True, help="With --resolve, skip Codeforces AC verification.")
@click.option("--remove", default="", help="Remove a problem ID from the queue.")
def review(show_all: bool, resolve: str, editorial: bool, note: str, force: bool, remove: str) -> None:
    """View and manage your upsolve queue (timed-out / given-up duels)."""
    cfg, th, ic, col = ui_ctx()
    db = Database()
    profile = require_profile(db, cfg)

    if resolve:
        try:
            cid, idx = engine.parse_problem_id(resolve)
        except ValueError as exc:
            fail(str(exc))
        pid = f"{cid}{idx}"
        if not force and not db.is_solved(profile["handle"], cid, idx):
            click.echo(fg(f"Checking Codeforces for AC on {pid}…", th.info, enabled=col, is_ansi=th.is_ansi))
            try:
                solved, ok_ts = cf_api.has_solved_problem(profile["handle"], cid, idx)
            except cf_api.CFAPIError as exc:
                fail(f"Could not verify {pid} on Codeforces: {exc}", "Retry shortly, or pass --force to bypass.")
            if not solved:
                fail(
                    f"{pid} is not solved on Codeforces yet.",
                    f"Submit an AC first, remove it with `eloforces review --remove {pid}`, or pass `--force` to mark it manually.",
                )
            db.save_solved(profile["handle"], [(cid, idx, ok_ts)])
        ok = db.resolve_upsolve(profile["handle"], cid, idx, editorial_used=editorial, notes=note)
        if not ok:
            fail(f"{pid} is not in your upsolve queue.", "Run `eloforces review` to list queued problems.")
        tag = " (verified AC)" if not force else " (forced)"
        say(f"Marked {pid} resolved{' (editorial)' if editorial else ''}{tag}.", "success", bold=True)
        return

    if remove:
        try:
            cid, idx = engine.parse_problem_id(remove)
        except ValueError as exc:
            fail(str(exc))
        ok = db.remove_upsolve(profile["handle"], cid, idx)
        if not ok:
            fail(f"{cid}{idx} is not in your upsolve queue.")
        say(f"Removed {cid}{idx} from upsolve queue.", "warning")
        return

    items = db.list_upsolve(profile["handle"], include_resolved=show_all)
    if not items:
        say(f"{ic['ok']} Upsolve queue is empty!", "success")
        return
    lines = []
    for it in items:
        pid = f"{it['contest_id']}{it['problem_index']}"
        url = cf_api.problem_url(it["contest_id"], it["problem_index"])
        link = osc8_link(url, f"{pid:<8}", enabled=col)
        state = fg("resolved", th.success, enabled=col, is_ansi=th.is_ansi) if it["resolved_at"] else fg(it["reason"], th.warning, enabled=col, is_ansi=th.is_ansi)
        ed = " [ed]" if it["editorial_used"] else ""
        r_str = fg(f"{it['problem_rating']:<4}", cf_rank_color(int(it["problem_rating"]), th), enabled=col, is_ansi=th.is_ansi)
        lines.append(f"{link} {r_str}  {it['problem_name'][:32]:<32}  {state}{ed}")
        item_note = (it.get("display_notes") or "").strip()
        if item_note:
            lines.append(fg(f"    ↳ {item_note}", th.info, enabled=col, is_ansi=th.is_ansi))
    click.echo(render_box(lines, title="Upsolve Queue", width=72, theme=th, border_style=cfg.ui.border, color_enabled=col))
    hint("Resolve (checks CF AC): `eloforces review --resolve <ID> [--editorial] [--note '...']`.")


@click.command(cls=SmartCommand)
@click.argument("match_id", required=False, type=int)
def appeal(match_id: int | None) -> None:
    """Recheck a timed-out duel on Codeforces and recalculate all later rating deltas.

    If MATCH_ID is omitted, appeals your most recent timeout match.
    Only submissions sent strictly between start time and deadline count.
    """
    cfg, th, ic, col = ui_ctx()
    db = Database()
    profile = require_profile(db, cfg)

    if match_id is None:
        target = db.get_latest_timeout_match(profile["handle"])
        if not target:
            say(f"{ic['ok']} No timed-out matches found to appeal.", "success")
            return
    else:
        target = db.get_match(match_id)
        if not target:
            fail(f"Match #{match_id} not found.", "Run `eloforces history` to see valid match IDs.")
        if str(target["handle"]).lower() != profile["handle"].lower():
            fail(
                f"Match #{match_id} belongs to '{target['handle']}', not '{profile['handle']}'.",
                f"Run `eloforces switch {target['handle']}` first.",
            )

    mid = int(target["id"])
    if target["outcome"] != "timeout":
        fail(
            f"Match #{mid} has outcome '{target['outcome']}', not 'timeout'.",
            "Only timed-out duels can be appealed.",
        )

    cid = int(target["contest_id"])
    idx = str(target["problem_index"])
    started = int(target["started_at"])
    deadline = started + int(target["time_limit_sec"])
    pid = f"{cid}{idx}"

    click.echo(
        fg(f"Checking Codeforces submissions for #{mid} ({pid}) within deadline…", th.info, enabled=col, is_ansi=th.is_ansi)
    )
    try:
        subs = cf_api.fetch_submissions_in_window(profile["handle"], cid, idx, started, deadline)
    except cf_api.CFAPIError as exc:
        fail(f"Appeal failed: {exc}")

    ac_att, wa_count, has_testing, attempts = engine.evaluate_appeal(subs, cid, idx, started, deadline)
    if ac_att is None:
        if has_testing:
            fail(f"Appeal failed: {pid} still has a submission judging on Codeforces.")
        tl_str = engine.format_duration(int(target["time_limit_sec"]))
        fail(f"Appeal failed: no AC on {pid} before deadline {tl_str} ({len(attempts)} in-time attempt(s)).")

    summary = db.appeal_match_and_recalculate(mid, ac_att.timestamp, wa_count, cfg)
    lines = [
        fg(
            f"{ic['ok']} Appeal accepted! Match #{mid} ({pid}) flipped: timeout → AC",
            th.success,
            bold=True,
            enabled=col,
            is_ansi=th.is_ansi,
        ),
        f"Virtual rating: {summary['old_virtual']} → {summary['new_virtual']} "
        f"({summary['new_virtual'] - summary['old_virtual']:+d})",
        "---",
        fg("Recalculated Matches:", th.text, bold=True, enabled=col, is_ansi=th.is_ansi),
    ]
    for r in summary["recalculated"]:
        old_d = r["old_after"] - r["old_before"]
        new_d = r["new_after"] - r["new_before"]
        tag = f"  {r['old_outcome']} → {r['new_outcome']}" if r["old_outcome"] != r["new_outcome"] else ""
        lines.append(
            f"  #{r['id']:<3} {r['contest_id']}{r['problem_index']:<5} "
            f"{old_d:+3d} → {new_d:+3d}  ({r['new_before']} → {r['new_after']}){tag}"
        )
    click.echo(render_box(lines, title="Appeal Accepted", width=74, theme=th, border_style=cfg.ui.border, color_enabled=col))


@click.command(cls=SmartCommand)
@click.option("--limit", "-n", type=int, default=30, help="Maximum number of notes to show.")
@click.option("--handle", default=None, shell_complete=complete_handles, help="Inspect another saved handle.")
def notes(limit: int, handle: str | None) -> None:
    """List all saved takeaway notes from duels and upsolve reviews."""
    cfg, th, _, col = ui_ctx()
    db = Database()
    profile = require_profile(db, cfg, handle)
    rows = db.list_notes(profile["handle"], limit=max(1, limit))
    if not rows:
        say("No takeaway notes saved yet.", "muted")
        hint("Press `n` after a duel, or in the History / Review tabs to add a note.")
        return
    lines = []
    for r in rows:
        pid = f"{r['contest_id']}{r['problem_index']}"
        url = cf_api.problem_url(r["contest_id"], r["problem_index"])
        link = osc8_link(url, f"{pid:<7}", enabled=col)
        dt = datetime.fromtimestamp(int(r["ts"])).strftime("%Y-%m-%d")
        r_str = fg(f"{r['problem_rating']:<4}", cf_rank_color(int(r["problem_rating"]), th), enabled=col, is_ansi=th.is_ansi)
        src = fg(f"[{r['source']}:{r['status']}]", th.muted, enabled=col, is_ansi=th.is_ansi)
        lines.append(f"{dt}  {link} {r_str}  {r['problem_name'][:28]}  {src}")
        lines.append(fg(f"    ↳ {r['notes']}", th.info, enabled=col, is_ansi=th.is_ansi))
    click.echo(render_box(lines, title=f"Takeaway Notes ({profile['handle']})", width=76, theme=th, border_style=cfg.ui.border, color_enabled=col))


@click.command(cls=SmartCommand)
@click.option("--add", "add_id", default="", help="Blacklist a problem ID (e.g. 2048E).")
@click.option("--remove", "remove_id", default="", help="Remove a problem ID from blacklist.")
@click.option("--reason", default="", help="Optional reason for blacklisting.")
def blacklist(add_id: str, remove_id: str, reason: str) -> None:
    """Exclude specific problems from future matchmaking."""
    cfg, th, _, col = ui_ctx()
    db = Database()
    profile = require_profile(db, cfg)

    if add_id:
        try:
            cid, idx = engine.parse_problem_id(add_id)
        except ValueError as exc:
            fail(str(exc))
        db.add_blacklist(profile["handle"], cid, idx, reason=reason)
        say(f"Blacklisted {cid}{idx}.", "warning")
        return
    if remove_id:
        try:
            cid, idx = engine.parse_problem_id(remove_id)
        except ValueError as exc:
            fail(str(exc))
        ok = db.remove_blacklist(profile["handle"], cid, idx)
        if not ok:
            fail(f"{cid}{idx} is not in your blacklist.")
        say(f"Removed {cid}{idx} from blacklist.", "success")
        return

    items = db.list_blacklist(profile["handle"])
    if not items:
        say("Blacklist is empty.", "muted")
        return
    lines = [f"{it['contest_id']}{it['problem_index']:<6}  {it['reason'] or '—'}" for it in items]
    click.echo(render_box(lines, title="Blacklisted Problems", width=56, theme=th, border_style=cfg.ui.border, color_enabled=col))

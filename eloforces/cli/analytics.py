"""Analytics and match history CLI commands."""

from __future__ import annotations

from datetime import datetime

import click

from .. import cf_api, engine
from ..db import Database
from ..ui.charts import ascii_line_chart
from ..ui.themes import cf_rank_color, cf_rank_name, fg, osc8_link, render_box
from .helpers import SmartCommand, complete_handles, require_profile, say, ui_ctx


@click.command(cls=SmartCommand)
@click.option("--handle", default=None, shell_complete=complete_handles, help="Inspect another saved handle.")
def stats(handle: str | None) -> None:
    """Show rating chart, tier solve rates, and weak-tag radar."""
    cfg, th, _, col = ui_ctx()
    db = Database()
    profile = require_profile(db, cfg, handle)
    matches = db.list_matches(profile["handle"], limit=300)
    st = engine.compute_stats(matches, int(profile["virtual_rating"]))
    vr = int(profile["virtual_rating"])

    lines = [
        f"Handle: {fg(profile['handle'], cf_rank_color(vr, th), bold=True, enabled=col, is_ansi=th.is_ansi)}   "
        f"Virtual: {vr} ({cf_rank_name(vr)})   CF: {profile['cf_rating']} (peak {profile['cf_max_rating']})",
        "---",
    ]
    lines.extend(ascii_line_chart(st.rating_curve, height=8, width=44, target=cfg.duel.target_rating, theme=th, color_enabled=col))
    lines.append("---")
    if st.total == 0:
        lines.append(fg("No completed duels yet. Run `eloforces duel` to start tracking!", th.muted, enabled=col, is_ansi=th.is_ansi))
    else:
        wr = int(round(100 * st.wins / st.total))
        ft = int(round(100 * st.first_try_ac / st.wins)) if st.wins else 0
        lines.append(
            f"Duels: {st.total}   AC: {st.wins} ({wr}%)   T/O: {st.timeouts}   "
            f"Give-up: {st.gave_ups}   1st-try AC: {ft}%   Avg WA: {st.avg_wa_on_ac:.2f}"
        )
        lines.append(f"Streak: {st.current_streak} (best {st.best_streak})")
        if st.buckets:
            lines.append("---")
            lines.append(fg("Rating Tiers:", th.text, bold=True, enabled=col, is_ansi=th.is_ansi))
            for label, w, t, med in st.buckets:
                pct = int(round(100 * w / t)) if t else 0
                med_s = engine.format_duration(med) if med else "—"
                lines.append(f"  {label}   {w:2d}/{t:<2d} ({pct:3d}%)   median AC: {med_s}")
        if st.weak_tags:
            lines.append("---")
            lines.append(fg("Weakest Tags (recent-weighted):", th.warning, bold=True, enabled=col, is_ansi=th.is_ansi))
            for tag, w, t, rr in st.weak_tags[:8]:
                pct = int(round(100 * rr))
                tcol = th.danger if pct < 40 else (th.warning if pct < 65 else th.success)
                lines.append(f"  {tag:<26} {fg(f'{w}/{t} ({pct}%)', tcol, enabled=col, is_ansi=th.is_ansi)}")
    click.echo(render_box(lines, title="Practice Analytics", width=72, theme=th, border_style=cfg.ui.border, color_enabled=col))


@click.command(cls=SmartCommand)
@click.option("--limit", "-n", type=int, default=20, help="Number of recent duels to show.")
@click.option("--handle", default=None, shell_complete=complete_handles, help="Inspect another saved handle.")
def history(limit: int, handle: str | None) -> None:
    """List past duel results with rating deltas and notes."""
    cfg, th, ic, col = ui_ctx()
    db = Database()
    profile = require_profile(db, cfg, handle)
    matches = db.list_matches(profile["handle"], limit=max(1, limit))
    if not matches:
        say("No duels recorded yet. Run `eloforces duel` to start!", "muted")
        return
    lines = []
    for m in matches:
        pid = f"{m['contest_id']}{m['problem_index']}"
        url = cf_api.problem_url(m["contest_id"], m["problem_index"])
        link = osc8_link(url, f"{pid:<7}", enabled=col)
        delta = int(m["rating_after"]) - int(m["rating_before"])
        sign = "+" if delta >= 0 else ""
        dcol = th.success if delta >= 0 else th.danger
        icon = ic["ok"] if m["outcome"] == "ac" else ic["fail"]
        ocol = th.success if m["outcome"] == "ac" else (th.warning if m["outcome"] == "timeout" else th.danger)
        o_tag = {"ac": "AC ", "timeout": "T/O", "gave_up": "G/U"}.get(str(m["outcome"]), str(m["outcome"])[:3])
        dt = datetime.fromtimestamp(int(m["started_at"])).strftime("%Y-%m-%d")
        dur = engine.format_duration(max(0, int(m["ended_at"] or m["started_at"]) - int(m["started_at"])))
        mid_s = f"#{m['id']:<3}"
        lines.append(
            f"{fg(icon, ocol, enabled=col, is_ansi=th.is_ansi)} {fg(mid_s, th.muted, enabled=col, is_ansi=th.is_ansi)} "
            f"{dt}  {link} {m['problem_rating']:<4} {fg(o_tag, ocol, enabled=col, is_ansi=th.is_ansi)} "
            f"{m['mode']:<7} {dur:>6}  {fg(f'{sign}{delta:>3}', dcol, bold=True, enabled=col, is_ansi=th.is_ansi)}  "
            f"wa:{m['wa_count']} h:{m['hints_used']}"
        )
        if m.get("notes"):
            lines.append(fg(f"    ↳ {m['notes']}", th.muted, enabled=col, is_ansi=th.is_ansi))
    click.echo(render_box(lines, title=f"History ({profile['handle']})", width=84, theme=th, border_style=cfg.ui.border, color_enabled=col))

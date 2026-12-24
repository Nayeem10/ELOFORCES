"""EloForces Click CLI entrypoint assembling modular command groups."""

from __future__ import annotations

import sys

import click

from .. import __version__, tui
from ..config import load_config
from ..db import Database
from ..ui.themes import fg, render_box
from .account import bind, status, switch, sync, ui
from .analytics import history, stats
from .customize import config, gif, make_completion_command, make_shell_command, themes
from .helpers import SmartGroup, ensure_problems, ui_ctx
from .practice import appeal, blacklist, duel, notes, review


@click.group(
    cls=SmartGroup,
    invoke_without_command=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)
@click.version_option(__version__, "-v", "--version", prog_name="eloforces")
@click.pass_context
def cli(ctx: click.Context) -> None:
    """EloForces — Personalized Codeforces duel CLI & Kitty-friendly TUI.

    Run with no arguments to launch the full-screen dashboard.
    Try `eloforces shell` for interactive mode with live Tab autocomplete.
    """
    if ctx.invoked_subcommand is not None:
        return
    cfg = load_config()
    db = Database()
    if not cfg.bound_handle or not db.get_profile(cfg.bound_handle):
        _, th, ic, col = ui_ctx()
        click.echo(
            render_box(
                [
                    fg(f"{ic['sword']} Welcome to EloForces v{__version__}", th.accent, bold=True, enabled=col, is_ansi=th.is_ansi),
                    "",
                    "No Codeforces handle is bound yet. Get started in 2 quick steps:",
                    fg("  1. eloforces bind <your_handle>", th.accent2, bold=True, enabled=col, is_ansi=th.is_ansi),
                    fg("  2. eloforces duel", th.success, bold=True, enabled=col, is_ansi=th.is_ansi),
                    "",
                    fg("Bonus: run `eloforces completion install` for Zsh autotab,", th.muted, enabled=col, is_ansi=th.is_ansi),
                    fg("       or `eloforces shell` for live Tab completion.", th.muted, enabled=col, is_ansi=th.is_ansi),
                ],
                title="EloForces Setup",
                width=70,
                theme=th,
                border_style=cfg.ui.border,
                color_enabled=col,
            )
        )
        return
    profile = db.get_profile(cfg.bound_handle)
    if db.problem_count() == 0:
        ensure_problems(db)
    if sys.stdin.isatty() and sys.stdout.isatty():
        tui.launch_dashboard(db, cfg, profile)
    else:
        ctx.invoke(status)


for _cmd in (ui, bind, switch, sync, duel, review, appeal, notes, blacklist, stats, history, status, themes, config, gif):
    cli.add_command(_cmd)
cli.add_command(make_shell_command(cli))
cli.add_command(make_completion_command(cli))


def main() -> None:
    cli()


__all__ = ["cli", "main"]

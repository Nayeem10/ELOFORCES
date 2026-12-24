"""Shared CLI helpers, smart Click error suggestions, and dynamic Tab completions."""

from __future__ import annotations

import difflib
import re
import sys
from typing import Any

import click
from click.shell_completion import CompletionItem

from ..config import (
    CONFIG_KEY_DOCS,
    VALID_ANIM_STYLES,
    VALID_BORDERS,
    VALID_ICONS,
    VALID_MODES,
    VALID_SEED_POLICIES,
    VALID_THEMES,
    AppConfig,
    load_config,
)
from ..db import Database
from ..ui.themes import fg, get_icons, resolve_theme, supports_color


def ui_ctx():
    cfg = load_config()
    return cfg, resolve_theme(cfg.ui), get_icons(cfg.ui.icons), supports_color()


def say(msg: str, color_attr: str = "text", *, bold: bool = False, err: bool = False) -> None:
    _, th, _, col = ui_ctx()
    click.echo(fg(msg, getattr(th, color_attr, th.text), bold=bold, enabled=col, is_ansi=th.is_ansi), err=err)


def hint(msg: str) -> None:
    _, th, ic, col = ui_ctx()
    click.echo(
        fg(f"{ic['hint']} Tip: ", th.warning, bold=True, enabled=col, is_ansi=th.is_ansi)
        + fg(msg, th.muted, enabled=col, is_ansi=th.is_ansi),
        err=True,
    )


def fail(msg: str, suggestion: str = "", exit_code: int = 1) -> None:
    _, th, ic, col = ui_ctx()
    click.echo(
        fg(f"{ic['fail']} {msg}", th.danger, bold=True, enabled=col, is_ansi=th.is_ansi),
        err=True,
    )
    if suggestion:
        hint(suggestion)
    sys.exit(exit_code)


def require_profile(db: Database, cfg: AppConfig, handle_override: str | None = None) -> dict[str, Any]:
    target = (handle_override or cfg.bound_handle).strip()
    if not target:
        fail(
            "No Codeforces handle is bound yet.",
            "Run `eloforces bind <your_handle>` first (for example: `eloforces bind tourist`).",
        )
    profile = db.get_profile(target)
    if not profile:
        fail(
            f"Handle '{target}' is not registered locally yet.",
            f"Run `eloforces bind {target}` to fetch your rating and solved problems.",
        )
    return profile


def ensure_problems(db: Database) -> None:
    if db.problem_count() == 0:
        fail(
            "Local problem database is empty.",
            "Run `eloforces sync` to download the latest Codeforces problemset (~1 second).",
        )


def complete_handles(ctx, param, incomplete):
    try:
        db = Database()
        return [
            CompletionItem(p["handle"], help=f"virtual {p['virtual_rating']}")
            for p in db.list_profiles()
            if p["handle"].lower().startswith(incomplete.lower())
        ]
    except Exception:
        return []


def complete_tags(ctx, param, incomplete):
    parts = incomplete.split(",")
    prefix = ",".join(parts[:-1])
    cur = parts[-1].lower()
    existing = {p.strip().lower() for p in parts[:-1]}
    try:
        tags = Database().list_tags()
    except Exception:
        tags = [
            "dp", "graphs", "trees", "greedy", "math", "constructive algorithms",
            "binary search", "data structures", "combinatorics", "number theory",
            "bitmasks", "implementation", "brute force", "games", "interactive",
        ]
    items = []
    for t in tags:
        if t.lower().startswith(cur) and t.lower() not in existing:
            val = f"{prefix},{t}" if prefix else t
            items.append(CompletionItem(val))
    return items


def complete_config_keys(ctx, param, incomplete):
    return [
        CompletionItem(k, help=desc)
        for k, (_, desc) in CONFIG_KEY_DOCS.items()
        if k.startswith(incomplete)
    ]


def complete_config_values(ctx, param, incomplete):
    key = ctx.params.get("key", "")
    choices: list[str] = []
    if key == "ui.theme":
        choices = list(VALID_THEMES)
    elif key == "ui.border":
        choices = list(VALID_BORDERS)
    elif key == "ui.icons":
        choices = list(VALID_ICONS)
    elif key == "ui.animation_style":
        choices = list(VALID_ANIM_STYLES)
    elif key == "duel.default_mode":
        choices = list(VALID_MODES)
    elif key == "duel.seed_policy":
        choices = list(VALID_SEED_POLICIES)
    elif key in CONFIG_KEY_DOCS and CONFIG_KEY_DOCS[key][0] == "bool":
        choices = ["true", "false"]
    return [CompletionItem(c) for c in choices if c.startswith(incomplete)]


class SmartMixin:
    def _friendly_error(self, exc: click.ClickException) -> None:
        _, th, ic, col = ui_ctx()
        msg = exc.format_message()
        suggestion = ""

        if isinstance(exc, click.NoSuchOption):
            if "Did you mean" not in msg and exc.ctx and exc.ctx.command:
                opts = []
                for p in getattr(exc.ctx.command, "params", []):
                    opts.extend(getattr(p, "opts", []))
                    opts.extend(getattr(p, "secondary_opts", []))
                matches = difflib.get_close_matches(exc.option_name, opts, n=3, cutoff=0.45)
                if matches:
                    suggestion = f"Did you mean: {', '.join(matches)}?"
                elif opts:
                    suggestion = f"Valid flags here: {', '.join(sorted(set(opts)))}"
        elif isinstance(exc, click.MissingParameter):
            param = exc.param
            name = param.human_readable_name if param else "parameter"
            cmd_path = exc.ctx.command_path if exc.ctx else "eloforces"
            suggestion = f"Missing required {param.param_type_name if param else 'value'} '{name}'. Example: `{cmd_path} --help`"
        elif isinstance(exc, click.BadParameter):
            if hasattr(exc.param, "type") and isinstance(exc.param.type, click.Choice):
                choices = list(exc.param.type.choices)
                m = re.search(r"'([^']+)' is not one of", msg)
                raw_val = m.group(1) if m else ""
                substr = [c for c in choices if raw_val and raw_val.lower() in c.lower()]
                matches = substr or (difflib.get_close_matches(raw_val, choices, n=2, cutoff=0.4) if raw_val else [])
                if matches:
                    suggestion = f"Did you mean '{matches[0]}'? Valid choices: {', '.join(choices)}"
                else:
                    suggestion = f"Valid choices: {', '.join(choices)}"

        click.echo(fg(f"{ic['fail']} {msg}", th.danger, bold=True, enabled=col, is_ansi=th.is_ansi), err=True)
        if suggestion:
            hint(suggestion)
        else:
            cmd_path = exc.ctx.command_path if exc.ctx else "eloforces"
            hint(f"Run `{cmd_path} --help` to see usage and examples.")


class SmartCommand(SmartMixin, click.Command):
    def main(self, *args: Any, **kwargs: Any) -> Any:
        try:
            return super().main(*args, standalone_mode=False, **kwargs)
        except click.ClickException as exc:
            self._friendly_error(exc)
            sys.exit(exc.exit_code)
        except click.exceptions.Exit as exc:
            sys.exit(exc.exit_code)
        except click.Abort:
            say("Cancelled.", "muted", err=True)
            sys.exit(130)


class SmartGroup(SmartMixin, click.Group):
    command_class = SmartCommand

    def resolve_command(self, ctx: click.Context, args: list[str]):
        try:
            return super().resolve_command(ctx, args)
        except click.UsageError as exc:
            if args:
                bad = args[0]
                cmds = self.list_commands(ctx)
                close = difflib.get_close_matches(bad, cmds, n=3, cutoff=0.45)
                if close:
                    raise click.UsageError(
                        f"Unknown command '{bad}'. Did you mean: {', '.join(close)}?", ctx=ctx
                    ) from exc
                raise click.UsageError(
                    f"Unknown command '{bad}'. Available: {', '.join(cmds)}", ctx=ctx
                ) from exc
            raise

    def main(self, *args: Any, **kwargs: Any) -> Any:
        try:
            return super().main(*args, standalone_mode=False, **kwargs)
        except click.ClickException as exc:
            self._friendly_error(exc)
            sys.exit(exc.exit_code)
        except click.exceptions.Exit as exc:
            sys.exit(exc.exit_code)
        except click.Abort:
            say("Cancelled.", "muted", err=True)
            sys.exit(130)

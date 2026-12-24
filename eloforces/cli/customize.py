"""Customization & shell integration commands: config, themes, gif, shell, completion."""

from __future__ import annotations

import difflib
import os
import sys
from pathlib import Path

import click

from .. import shell
from ..config import (
    CONFIG_KEY_DOCS,
    VALID_THEMES,
    AppConfig,
    config_path,
    get_config_value,
    load_config,
    save_config,
    set_config_value,
)
from ..ui.kitty_gif import KittyGifPlayer, check_media_status, resolve_gif_path
from ..ui.themes import THEMES, fg, render_box
from .helpers import (
    SmartCommand,
    SmartGroup,
    complete_config_keys,
    complete_config_values,
    fail,
    hint,
    say,
    ui_ctx,
)


@click.command(cls=SmartCommand)
@click.argument("theme_name", required=False, type=click.Choice(VALID_THEMES))
def themes(theme_name: str | None) -> None:
    """Preview all Kitty color themes or switch to one immediately."""
    cfg, th, ic, col = ui_ctx()
    if theme_name:
        cfg.ui.theme = theme_name
        save_config(cfg)
        _, new_th, _, _ = ui_ctx()
        click.echo(
            fg(f"{ic['ok']} Switched theme to '{theme_name}'.", new_th.accent, bold=True, enabled=col, is_ansi=new_th.is_ansi)
        )
        return
    lines = []
    for name in VALID_THEMES:
        t = THEMES[name]
        active = fg(" (active)", t.success, bold=True, enabled=col, is_ansi=t.is_ansi) if name == cfg.ui.theme else ""
        swatches = " ".join(
            fg("██", getattr(t, k), enabled=col, is_ansi=t.is_ansi)
            for k in ("accent", "accent2", "success", "warning", "danger", "info")
        )
        lines.append(f"{name:<18} {swatches}{active}")
    click.echo(render_box(lines, title="Available Themes", width=62, theme=th, border_style=cfg.ui.border, color_enabled=col))
    hint("Apply with `eloforces themes <name>` (e.g. `eloforces themes tokyo-night`).")


@click.group(cls=SmartGroup, invoke_without_command=True)
@click.pass_context
def config(ctx: click.Context) -> None:
    """View, update, or reset EloForces configuration."""
    if ctx.invoked_subcommand is None:
        ctx.invoke(config_list)


@config.command("list", cls=SmartCommand)
def config_list() -> None:
    """List all settings and their current values."""
    cfg, th, _, col = ui_ctx()
    lines = []
    for key in CONFIG_KEY_DOCS:
        val = get_config_value(cfg, key)
        val_s = str(val) if val != "" else "(empty)"
        lines.append(
            f"{fg(f'{key:<30}', th.accent2, enabled=col, is_ansi=th.is_ansi)} "
            f"{fg(val_s, th.text, bold=True, enabled=col, is_ansi=th.is_ansi)}"
        )
    click.echo(render_box(lines, title=f"Config ({config_path()})", width=74, theme=th, border_style=cfg.ui.border, color_enabled=col))
    hint("Change any setting with `eloforces config set <key> <value>` (Tab completes both!).")


@config.command("get", cls=SmartCommand)
@click.argument("key", shell_complete=complete_config_keys)
def config_get(key: str) -> None:
    """Print the value of a single config key."""
    cfg = load_config()
    if key not in CONFIG_KEY_DOCS:
        close = difflib.get_close_matches(key, list(CONFIG_KEY_DOCS), n=3, cutoff=0.45)
        sug = f"Did you mean: {', '.join(close)}?" if close else "Run `eloforces config list` to see all keys."
        fail(f"Unknown config key '{key}'.", sug)
    click.echo(get_config_value(cfg, key))


@config.command("set", cls=SmartCommand)
@click.argument("key", shell_complete=complete_config_keys)
@click.argument("value", shell_complete=complete_config_values)
def config_set(key: str, value: str) -> None:
    """Update a config key and save to disk."""
    cfg = load_config()
    if key not in CONFIG_KEY_DOCS:
        close = difflib.get_close_matches(key, list(CONFIG_KEY_DOCS), n=3, cutoff=0.45)
        sug = f"Did you mean: {', '.join(close)}?" if close else "Run `eloforces config list` to see all keys."
        fail(f"Unknown config key '{key}'.", sug)
    try:
        parsed = set_config_value(cfg, key, value)
    except ValueError as exc:
        fail(str(exc), f"Key '{key}': {CONFIG_KEY_DOCS[key][1]}")
    save_config(cfg)
    say(f"Updated {key} = {parsed}", "success", bold=True)


@config.command("path", cls=SmartCommand)
def config_path_cmd() -> None:
    """Print the path to config.toml."""
    click.echo(str(config_path()))


@config.command("reset", cls=SmartCommand)
def config_reset() -> None:
    """Reset configuration to defaults (keeps your bound handle)."""
    old = load_config()
    fresh = AppConfig(bound_handle=old.bound_handle)
    path = save_config(fresh)
    say(f"Reset config to defaults at {path} (kept bound handle '{fresh.bound_handle}').", "success")


@click.command(cls=SmartCommand)
@click.argument("path", required=False)
@click.option("--slot", type=click.Choice(["side", "duel", "ac", "wa", "timeout"]), default=None, help="Bind this GIF to a display slot.")
@click.option("--height", type=int, default=None, help="Preview/save GIF height in rows (4..20).")
@click.option("--clear", "clear_slot", is_flag=True, help="Clear the specified --slot.")
def gif(path: str | None, slot: str | None, height: int | None, clear_slot: bool) -> None:
    """Preview or assign a Kitty animated GIF for fullscreen side panel, duels, AC, WA, or timeouts."""
    cfg, th, ic, col = ui_ctx()
    if clear_slot:
        if not slot:
            fail("Specify which slot to clear with --slot.", "Example: `eloforces gif --slot side --clear`.")
        setattr(cfg.ui, f"{slot}_gif", "")
        save_config(cfg)
        say(f"Cleared {slot}_gif.", "success")
        return

    if not path:
        ms = check_media_status()
        lines = [
            f"Kitty detected:  {'yes' if ms['kitty'] else 'no'}",
            f"Pillow installed:{' yes' if ms['pillow'] else ' no'}",
            "---",
            f"side_gif:        {cfg.ui.side_gif or '(built-in pixel art)'}",
            f"duel_gif:        {cfg.ui.duel_gif or '(unset)'}",
            f"ac_gif:          {cfg.ui.ac_gif or '(unset)'}",
            f"wa_gif:          {cfg.ui.wa_gif or '(unset)'}",
            f"timeout_gif:     {cfg.ui.timeout_gif or '(unset)'}",
            f"gif_height:      {cfg.ui.gif_height} rows (compact/below layout)",
            f"side_art:        {'on' if cfg.ui.side_art else 'off'} (min width: {cfg.ui.side_art_min_width} cols)",
        ]
        click.echo(render_box(lines, title="Kitty GIF Slots", width=70, theme=th, border_style=cfg.ui.border, color_enabled=col))
        hint("Assign with `eloforces gif ~/path/to.gif --slot side` (slots: side, duel, ac, wa, timeout).")
        return

    resolved = resolve_gif_path(path)
    if not resolved:
        fail(f"File not found: {path}", "Provide an existing .gif, .png, .jpg, or .webp file path.")

    if height is not None:
        if not (4 <= height <= 20):
            fail("--height must be between 4 and 20 rows.")
        cfg.ui.gif_height = height

    if slot:
        setattr(cfg.ui, f"{slot}_gif", str(resolved))
        save_config(cfg)
        click.echo(
            fg(f"{ic['ok']} Set ui.{slot}_gif = {resolved}", th.success, bold=True, enabled=col, is_ansi=th.is_ansi)
        )
    elif height is not None:
        save_config(cfg)

    player = KittyGifPlayer(image_id=78)
    if not player.is_supported:
        hint("Live preview requires running inside Kitty with Pillow installed.")
        return

    rows = height or cfg.ui.gif_height
    click.echo("\n" * (rows + 1), nl=False)
    click.echo(f"\x1b[{rows + 1}A", nl=False)
    ok, _ = player.show(str(resolved), row=1, col=2, max_rows=rows, max_cols=48, loop=True)
    if ok:
        if sys.stdin.isatty():
            click.echo("\n" * rows + fg("Press Enter to finish preview…", th.muted, enabled=col, is_ansi=th.is_ansi))
            try:
                input()
            except (EOFError, KeyboardInterrupt):
                pass
            player.clear()
    elif player.last_error:
        fail(player.last_error)


def make_shell_command(root_cli: click.Group) -> click.Command:
    @click.command("shell", cls=SmartCommand)
    def repl_shell() -> None:
        """Launch an interactive EloForces prompt with live Tab autocomplete."""
        if not sys.stdin.isatty():
            fail("Interactive shell requires a terminal (TTY).")

        def dispatch(args: list[str]) -> None:
            try:
                root_cli.main(args=args, prog_name="eloforces", standalone_mode=False)
            except SystemExit:
                pass
            except click.ClickException as exc:
                root_cli._friendly_error(exc)
            except Exception as exc:
                say(f"Error: {exc}", "danger")

        shell.run_interactive_shell(dispatch)

    return repl_shell


def make_completion_command(root_cli: click.Group) -> click.Command:
    @click.command("completion", cls=SmartCommand)
    @click.argument("target_shell", type=click.Choice(["zsh", "bash", "fish", "install"]))
    def completion(target_shell: str) -> None:
        """Generate or install shell autotab completion (zsh, bash, fish)."""
        env_var = "_ELOFORCES_COMPLETE"
        from click.shell_completion import get_completion_class

        def _generate(sh: str) -> str:
            comp_cls = get_completion_class(sh)
            if comp_cls is None:
                return ""
            return comp_cls(root_cli, {}, "eloforces", env_var).source()

        if target_shell == "install":
            user_shell = Path(os.environ.get("SHELL", "")).name
            if user_shell not in ("zsh", "bash", "fish"):
                fail(
                    f"Auto-install supports zsh, bash, and fish (detected '{user_shell or 'unknown'}').",
                    "Run `eloforces completion zsh` (or bash/fish) and source the output.",
                )
            dest_map = {
                "zsh": Path.home() / ".local" / "share" / "zsh" / "site-functions" / "_eloforces",
                "bash": Path.home() / ".local" / "share" / "bash-completion" / "completions" / "eloforces",
                "fish": Path.home() / ".config" / "fish" / "completions" / "eloforces.fish",
            }
            dest = dest_map[user_shell]
            dest.parent.mkdir(parents=True, exist_ok=True)
            script = _generate(user_shell)
            if not script.strip():
                fail("Failed to generate completion script.", f"Try `{env_var}={user_shell}_source eloforces` manually.")
            dest.write_text(script, encoding="utf-8")
            say(f"Installed {user_shell} autotab completion to {dest}", "success", bold=True)
            if user_shell == "zsh":
                hint(f"Make sure your ~/.zshrc includes: `fpath=({dest.parent} $fpath)` before `compinit`, then run `exec zsh`.")
            else:
                hint(f"Restart your shell (or `source {dest}`) to activate Tab completion.")
            return

        click.echo(_generate(target_shell), nl=False)

    return completion

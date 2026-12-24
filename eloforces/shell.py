"""Interactive REPL shell with live autotab completion and inline suggestions."""

from __future__ import annotations

import difflib
import shlex
from typing import Callable

from .config import (
    CONFIG_KEY_DOCS,
    VALID_ANIM_STYLES,
    VALID_BORDERS,
    VALID_ICONS,
    VALID_MODES,
    VALID_SEED_POLICIES,
    VALID_THEMES,
    history_path,
    load_config,
)
from .db import Database
from .ui.themes import fg, resolve_theme


COMMANDS = [
    "bind", "switch", "sync", "duel", "review", "appeal", "notes", "blacklist",
    "stats", "history", "status", "config", "themes", "gif", "ui",
    "completion", "help", "exit", "quit",
]

SUB_FLAGS: dict[str, list[str]] = {
    "bind": ["--seed", "--rating", "--list", "--no-sync"],
    "sync": ["--full", "--problems-only", "--solved-only"],
    "duel": ["--mode", "--tags", "--min", "--max", "--blind", "--no-blind", "--all-contests", "--time", "--open"],
    "review": ["--all", "--resolve", "--editorial", "--note", "--force", "--remove"],
    "notes": ["--limit", "--handle"],
    "blacklist": ["--add", "--remove", "--reason"],
    "stats": ["--handle"],
    "history": ["--limit", "--handle"],
    "config": ["list", "get", "set", "path", "reset"],
    "gif": ["--slot", "--height", "--clear"],
    "completion": ["zsh", "bash", "fish", "install"],
}


def run_interactive_shell(dispatch: Callable[[list[str]], None]) -> None:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
    from prompt_toolkit.completion import Completer, Completion
    from prompt_toolkit.history import FileHistory
    from prompt_toolkit.styles import Style

    cfg = load_config()
    db = Database()
    theme = resolve_theme(cfg.ui)
    hist = history_path()
    hist.parent.mkdir(parents=True, exist_ok=True)

    class EloCompleter(Completer):
        def get_completions(self, document, complete_event):
            text = document.text_before_cursor
            try:
                parts = shlex.split(text)
            except ValueError:
                parts = text.split()
            ends_space = text.endswith(" ")
            cur = "" if ends_space else (parts[-1] if parts else "")
            tokens = parts if ends_space else parts[:-1]

            def emit(options: list[str], meta_map: dict[str, str] | None = None):
                for opt in options:
                    if opt.startswith(cur):
                        meta = meta_map.get(opt, "") if meta_map else ""
                        yield Completion(opt, start_position=-len(cur), display_meta=meta)

            if not tokens:
                yield from emit(
                    COMMANDS,
                    {
                        "bind": "Bind your Codeforces handle",
                        "duel": "Start a timed practice duel",
                        "sync": "Sync problems & solved cache",
                        "review": "Upsolve queue",
                        "appeal": "Recheck a timeout duel & recalc ratings",
                        "stats": "Analytics & weak tags",
                        "themes": "Preview/switch Kitty theme",
                        "ui": "Open full-screen dashboard",
                        "config": "View/update settings",
                        "completion": "Install zsh/bash/fish autotab",
                    },
                )
                return

            cmd = tokens[0]
            prev = tokens[-1]
            if cmd == "duel" and prev == "--mode":
                yield from emit(list(VALID_MODES))
                return
            if cmd == "duel" and prev == "--tags":
                yield from emit(db.list_tags())
                return
            if cmd == "bind" and prev == "--seed":
                yield from emit(list(VALID_SEED_POLICIES))
                return
            if cmd == "themes":
                yield from emit(list(VALID_THEMES))
                return
            if cmd == "gif" and prev == "--slot":
                yield from emit(["side", "duel", "ac", "wa", "timeout"])
                return
            if cmd == "switch":
                yield from emit([p["handle"] for p in db.list_profiles()])
                return
            if cmd == "config" and len(tokens) == 2 and tokens[1] in ("get", "set"):
                yield from emit(list(CONFIG_KEY_DOCS), {k: v[1] for k, v in CONFIG_KEY_DOCS.items()})
                return
            if cmd == "config" and len(tokens) == 3 and tokens[1] == "set":
                k = tokens[2]
                if k == "ui.theme":
                    yield from emit(list(VALID_THEMES))
                elif k == "ui.border":
                    yield from emit(list(VALID_BORDERS))
                elif k == "ui.icons":
                    yield from emit(list(VALID_ICONS))
                elif k == "ui.animation_style":
                    yield from emit(list(VALID_ANIM_STYLES))
                elif k == "duel.default_mode":
                    yield from emit(list(VALID_MODES))
                elif k == "duel.seed_policy":
                    yield from emit(list(VALID_SEED_POLICIES))
                elif k in CONFIG_KEY_DOCS and CONFIG_KEY_DOCS[k][0] == "bool":
                    yield from emit(["true", "false"])
                return
            if cmd in SUB_FLAGS:
                yield from emit(SUB_FLAGS[cmd])

    style = Style.from_dict(
        {
            "prompt": f"bold {theme.accent if not theme.is_ansi else 'ansimagenta'}",
            "completion-menu.completion": "bg:#1e1e2e #cdd6f4",
            "completion-menu.completion.current": "bg:#cba6f7 #11111b bold",
        }
    )

    session = PromptSession(
        history=FileHistory(str(hist)),
        auto_suggest=AutoSuggestFromHistory(),
        completer=EloCompleter(),
        complete_while_typing=True,
        style=style,
    )

    print(
        fg("EloForces Interactive Shell", theme.accent, bold=True, is_ansi=theme.is_ansi)
        + fg("  (Tab to autocomplete · 'help' for commands · 'exit' to quit)", theme.muted, is_ansi=theme.is_ansi)
    )
    while True:
        try:
            raw = session.prompt([("class:prompt", "eloforces ❯ ")]).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not raw:
            continue
        if raw in ("exit", "quit", "q"):
            break
        try:
            args = shlex.split(raw)
        except ValueError as exc:
            print(fg(f"Syntax error: {exc}", theme.danger, is_ansi=theme.is_ansi))
            continue

        if args[0] == "help":
            dispatch(["--help"])
            continue
        if args[0] not in COMMANDS and not args[0].startswith("-"):
            close = difflib.get_close_matches(args[0], COMMANDS, n=3, cutoff=0.45)
            hint = f" Did you mean: {', '.join(close)}?" if close else " Type 'help' to see commands."
            print(fg(f"Unknown command '{args[0]}'.{hint}", theme.warning, is_ansi=theme.is_ansi))
            continue
        dispatch(args)


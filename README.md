# EloForces

Personalized Codeforces duel CLI and Kitty-friendly TUI for disciplined competitive programming practice.

- Bind your Codeforces handle once (no login/password needed).
- Contest-paced duels with **automatic live submission polling** (`WA`, `TLE`, `AC`), a post-deadline judging grace window, and `eloforces appeal` with full chronological rating recalculation.
- Modes tailored for climbing past **1900 → 2100+**: `push`, `upsolve`, `contest`, `balanced`, `tag`.
- Tag-blind duels, progressive hints, verified upsolve/review queue (excluded from new duels), takeaway notes, weak-tag radar, and rating trend chart.
- Truecolor Kitty themes (`catppuccin-mocha`, `tokyo-night`, `gruvbox-dark`, `nord`, `rose-pine`, `ansi`), OSC 8 clickable links, compact vertical-split layout, built-in terminal animations, native Kitty GIF slots (`eloforces gif`), and desktop notifications.
- Friendly error hints ("Did you mean…?"), **Zsh/Bash/Fish autotab**, and an interactive REPL shell (`eloforces shell`).

## Quick Start

```bash
# Install `eloforces` into ~/.local/bin (editable install)
pip install --user --break-system-packages --no-build-isolation --no-deps -e .

# Enable Zsh autotab completion (once)
eloforces completion install

# Bind your Codeforces handle & sync problems/solved history
eloforces bind <your_handle>

# Launch dashboard or jump straight into a duel
eloforces
eloforces duel
```

## Project Layout

```text
eloforces/
├── __init__.py          # Package version
├── __main__.py          # `python -m eloforces` entrypoint
├── cf_api.py            # Read-only public Codeforces API client
├── config.py            # XDG TOML config schema, validation, and defaults
├── desktop.py           # Kitty/Arch integrations (notify-send, clipboard, hooks)
├── engine.py            # Elo math, timers, matchmaking, polling, analytics
├── shell.py             # Interactive REPL with live Tab autocomplete
├── cli/                 # Click CLI commands split by domain
│   ├── __init__.py      # Root command group assembly
│   ├── helpers.py       # Smart error suggestions & completion callbacks
│   ├── account.py       # bind, switch, sync, ui, status
│   ├── practice.py      # duel, review, appeal, notes, blacklist
│   ├── analytics.py     # stats, history
│   └── customize.py     # config, themes, gif, shell, completion
├── db/                  # SQLite storage layer split by entity
│   ├── __init__.py      # Composed Database class
│   ├── schema.py        # Schema, connection manager, meta KV
│   ├── profiles.py      # Handle profile queries
│   ├── problems.py      # Problemset catalog, filtering, solved cache
│   ├── matches.py       # Match history & chronological appeal recalc
│   └── queue.py         # Upsolve queue, combined notes, blacklist
├── tui/                 # Full-screen interactive TUI
│   ├── __init__.py      # Public launchers (launch_dashboard, launch_duel)
│   ├── app.py           # Main loop, tab orchestration, GIF layout
│   ├── state.py         # DuelState dataclass
│   ├── terminal.py      # Raw key reader, AltScreen, flicker-free redraw
│   ├── duel_controller.py # Polling loop, grace period, hints, appeals
│   ├── views_duel.py    # Preview, running, judging, finished screens
│   ├── views_dashboard.py # Header, tabs, home, review, stats, history, config
│   └── keys.py          # Keyboard dispatch for duel and dashboard
└── ui/                  # Rendering & media utilities
    ├── __init__.py
    ├── themes.py        # Palettes, borders, icons, boxes, OSC 8 links
    ├── charts.py        # Sparklines, rating chart, progress bar
    ├── animations.py    # Built-in text/Braille sprites and bursts
    └── kitty_gif.py     # Native Kitty graphics protocol GIF player
```

See [USAGE.md](USAGE.md) for the complete command, keybind, theme, and configuration reference.

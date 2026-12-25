# EloForces Usage Guide

Complete reference for installing, configuring, customizing (Arch + Kitty), and running EloForces.

---

## 1. Installation

EloForces runs on Python 3.11+ with `click`, `prompt_toolkit`, and `requests`.

```bash
cd /home/nayeem/Documents/CP/eloforces
pip install --user --break-system-packages -e .
```

Make sure `~/.local/bin` is in your `$PATH`. You can also run it without installing:

```bash
python3 -m eloforces
```

### Data Locations (XDG-compliant)

| Purpose | Path |
| --- | --- |
| Config file | `~/.config/eloforces/config.toml` (override with `ELOFORCES_CONFIG`) |
| SQLite database | `~/.local/share/eloforces/eloforces.db` (override with `ELOFORCES_DB`) |
| Interactive shell history | `~/.local/share/eloforces/repl_history` |

No password, cookie, or API key is ever required — EloForces only reads your public Codeforces data.

---

## 2. Autotab Completion & Interactive Shell

### Shell Autotab (Zsh / Bash / Fish)

Automatically install completion for your detected `$SHELL`:

```bash
eloforces completion install
```

Or generate manually:

```bash
eloforces completion zsh    # Zsh
eloforces completion bash   # Bash
eloforces completion fish   # Fish
```

For **Zsh** (Arch default), ensure your `~/.zshrc` loads `~/.local/share/zsh/site-functions` before `compinit`:

```zsh
fpath=(~/.local/share/zsh/site-functions $fpath)
autoload -Uz compinit && compinit
```

Then reload with `exec zsh`. Tab completes commands, flags, modes, themes, saved handles, config keys/values, and **Codeforces tags directly from your local database**.

### Interactive Shell (Live Autotab Inside EloForces)

```bash
eloforces shell
```

Features:
- Live popup autocomplete as you type (`Tab` to accept).
- Inline gray history suggestions (`→` to accept).
- Typo detection with `Did you mean: …?` hints.
- Type `help` to list commands, `exit` or `Ctrl+D` to quit.

---

## 3. First-Time Setup

```bash
# Bind your handle (auto-fetches CF rating & syncs problems + solved cache)
eloforces bind <your_handle>

# Choose how initial virtual rating is seeded:
eloforces bind <your_handle> --seed current    # use current CF rating (default)
eloforces bind <your_handle> --seed midpoint   # average of current and peak rating
eloforces bind <your_handle> --seed max        # start at peak CF rating
eloforces bind <your_handle> --rating 1950     # manual starting rating

# Other handle commands
eloforces bind --list            # list all saved handles
eloforces bind <alt> --no-sync   # register without syncing yet
eloforces switch <handle>        # switch active bound handle
```

If you omit `<your_handle>` in a terminal, EloForces prompts you interactively.

---

## 4. Command Reference

### Dashboard & Status

| Command | Description |
| --- | --- |
| `eloforces` | Open the full-screen interactive dashboard TUI (shows setup box if unbound). |
| `eloforces ui` | Explicitly open the dashboard TUI. |
| `eloforces status` | One-glance summary: handle, rating trend sparkline, DB size, theme, Kitty status. |
| `eloforces --version` (`-v`) | Print version number. |
| `eloforces --help` (`-h`) | Show help (works on every subcommand). |

### Syncing Codeforces Data

```bash
eloforces sync                  # refresh problemset + solved submissions
eloforces sync --full           # explicitly refresh both
eloforces sync --problems-only  # only update problem catalog
eloforces sync --solved-only    # only update solved cache + CF rating
```

### Starting a Duel

```bash
eloforces duel [OPTIONS]
```

| Option | Values / Default | Purpose |
| --- | --- | --- |
| `--mode` | `push`, `upsolve`, `contest`, `balanced`, `tag` | Matchmaking preset (default from config: `push`). |
| `--tags` | comma-separated, e.g. `dp,trees` | Filter to problems having *all* listed tags (Tab-completed). |
| `--min` | integer | Override minimum problem rating. |
| `--max` | integer | Override maximum problem rating. |
| `--blind` / `--no-blind` | flag | Hide tags and exact rating during duel (default: on). |
| `--all-contests` | flag | Ignore `duel.min_contest_id` and include older contests. |
| `--time` | integer (minutes) | Override countdown time limit. |
| `--open` | flag | Open problem URL in your browser automatically on start. |

**Mode windows** (relative to your virtual rating `R`, floored to the nearest 100, and peak rating `P`):

| Mode | Rating Window | Timer Scale | Purpose |
| --- | --- | --- | --- |
| `push` *(default)* | `[R, R + 200]` | 1.0× | Break plateaus with stretch problems |
| `upsolve` | `[P - 100, P + 200]` | 1.1× | Rebuild comfort at peak (e.g. 2100+) |
| `contest` | `[R - 200, R]` | 0.75× | Speed and low-WA execution |
| `balanced` | `[R - 100, R + 150]` | 1.0× | Mixed practice |
| `tag` | `[R - 100, R + 200]` | 1.0× | Targeted topic drilling |

**Default contest-paced timer table** (linearly interpolated between points):

| Rating | 1500 | 1700 | 1800 | 1900 | 2000 | 2100 | 2200 | 2300 | 2400 | 2600 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Minutes | 20 | 22 | 25 | 30 | 40 | 50 | 60 | 70 | 80 | 95 |

**Examples:**

```bash
eloforces duel                                    # default push duel (blind)
eloforces duel --mode contest                     # faster speed drill
eloforces duel --mode upsolve                     # around your peak 2100+
eloforces duel --tags dp,bitmasks --min 1900 --max 2200
eloforces duel --no-blind --time 45 --open
```

### Automatic Submission Tracking

During an active duel, EloForces polls Codeforces' public `user.status` endpoint every **15 seconds** (configurable via `duel.poll_interval_sec`, minimum 5s):
- Only counts submissions created strictly within **`started_at` → `deadline`** on the exact matched problem.
- Shows live countdown to the next auto-check (`checked 4s ago · next 11s`). Pressing **`r`** immediately shows `checking CF now…`, resets the check countdown, and flashes `checked just now` on completion.
- Shows live wrong attempts (`WA test 6`, `TLE test 19`, `Testing…`, `AC`).
- **Last-second grace period (`judging` phase)**: when the timer hits `00:00`, EloForces polls immediately and keeps checking every 5s:
  - waits up to `duel.judge_timeout_sec` (default **180s**) while any pre-deadline submission is `IN_QUEUE`/`TESTING`,
  - or waits `duel.grace_period_sec` (default **20s**) if no in-flight submission appeared yet (handles API lag).
  - Post-deadline submissions never count. Press `s` / `Esc` to finalize `timeout` immediately if you don't want to wait.
- On `AC`, stops the timer immediately, updates your Elo rating, saves to history, and sends a desktop notification (`notify-send`).
- On `timeout` or `give up`, automatically adds the problem to your upsolve queue. **Problems in your Review/upsolve queue never appear again in new duels.**

### Appealing a Timeout Duel

If a submission sent **before the deadline** was still judging when the duel ended (e.g., CF queue outage or you closed the terminal), appeal it to recheck Codeforces:

```bash
eloforces appeal           # appeals your most recent timeout match
eloforces appeal 12        # appeals match #12 (see IDs in `eloforces history`)
```

When a pre-deadline `AC` is verified:
- Flips the match from `timeout` → `AC` (using the actual submit timestamp).
- **Recalculates every subsequent match's rating and delta chronologically** so your rating history stays exact.
- Removes the problem from your Review/upsolve queue and marks it solved in the local cache.

You can also appeal directly by pressing **`a`** (or **`r`**) on the finished timeout screen, or **`a`** on a timeout row in the **History** tab.

### Review / Upsolve Queue

```bash
eloforces review                                        # list pending items (+ notes)
eloforces review --all                                  # include resolved items
eloforces review --resolve 2048E                        # verifies AC on CF before resolving
eloforces review --resolve 2048E --editorial --note "needed greedy exchange"
eloforces review --resolve 2048E --force                # skip CF verification (manual)
eloforces review --remove 2048E                         # remove from queue
```

### Takeaway Notes

```bash
eloforces notes                  # list all saved notes from duels & reviews
eloforces notes --limit 50       # show more notes (or -n 50)
eloforces history                # also prints notes inline under each duel
```

### Blacklist

```bash
eloforces blacklist                         # list excluded problems
eloforces blacklist --add 1900A --reason "seen in contest"
eloforces blacklist --remove 1900A
```

### Analytics & History

```bash
eloforces stats                 # rating trend chart, tier table, weak-tag radar
eloforces stats --handle <alt>  # inspect another saved profile
eloforces history               # last 20 duels
eloforces history --limit 50    # last 50 duels (or -n 50)
```

---

## 5. TUI Keybindings

### Dashboard (`eloforces`)

| Key | Action |
| --- | --- |
| `1`–`5` | Switch tabs: Home, Review, Stats, History, Config |
| `d` | Start duel (default mode) |
| `p` / `u` / `c` | Quick-start `push` / `upsolve` / `contest` duel |
| `s` | Sync Codeforces problemset & solved cache |
| `t` | Cycle color theme (saves automatically) |
| `q` | Quit |

Inside **Review** tab: `↑`/`↓` move, `o` open in browser, `x` verify AC & mark solved, `e` verify AC & mark solved (editorial), `n` add/edit note, `r` remove without solving, `a` toggle resolved items.
Inside **History** tab: `↑`/`↓` move, `a` appeal/recheck a timeout duel (recalculates later deltas), `n` add/edit takeaway note, `o` open in browser (saved notes display inline under each duel).
Inside **Config** tab: `t` cycle theme, `b` toggle blind mode, `n` toggle desktop notifications, `a` toggle animations, `m` cycle animation sprite (`cat`/`flame`/`pulse`/`none`).

### Duel View

| Phase | Key | Action |
| --- | --- | --- |
| **Preview** | `Enter` / `s` | Start duel and countdown clock |
| | `n` | Reroll a different problem |
| | `b` | Blacklist current problem and roll next |
| | `o` / `y` | Open URL in browser / copy URL |
| | `Esc` / `q` | Cancel and return |
| **Running** | `o` | Open problem in browser (`xdg-open`) |
| | `y` | Copy problem URL (`wl-copy` / `xclip`) |
| | `r` | Force an immediate Codeforces check |
| | `h` | Reveal progressive hint (1: rating, 2: one tag, 3: all tags) |
| | `g` | Give up (asks confirmation `y`/`n`) |
| | `v` | Toggle Kitty GIF display on/off |
| | `t` | Cycle color theme |
| **Finished** | `a` / `r` | Appeal/recheck a `timeout` duel against pre-deadline CF submissions |
| | `Enter` | Match next duel with same options |
| | `n` | Add a one-line takeaway note |
| | `o` | Open problem in browser |
| | `Esc` / `q` | Back to dashboard / exit |

---

## 6. Themes & Configuration

### Built-in Kitty Themes

```bash
eloforces themes                  # preview all themes with color swatches
eloforces themes tokyo-night      # switch immediately
```

Available: `catppuccin-mocha` *(default)*, `tokyo-night`, `gruvbox-dark`, `nord`, `rose-pine`, `ansi` (inherits your `kitty.conf` palette directly).

### Managing Settings

```bash
eloforces config list                      # show all settings
eloforces config get ui.theme              # read one value
eloforces config set ui.border heavy       # update (Tab completes key & value)
eloforces config path                      # print config.toml path
eloforces config reset                     # restore defaults (keeps bound handle)
```

### Full Config Keys

| Key | Default | Notes |
| --- | --- | --- |
| `bound_handle` | `""` | Default Codeforces handle |
| `duel.default_mode` | `"push"` | `push`, `upsolve`, `contest`, `balanced`, `tag` |
| `duel.blind_mode` | `true` | Hide tags & rating during duels |
| `duel.min_contest_id` | `1500` | `0` includes all older contests |
| `duel.poll_interval_sec` | `15` | Automatic submission check interval (min `5`) |
| `duel.grace_period_sec` | `20` | Wait window after `00:00` to catch lagged pre-deadline submissions (`0`–`120`) |
| `duel.judge_timeout_sec` | `180` | Max wait after `00:00` while an in-time submission is judging (`15`–`600`) |
| `duel.k_factor` | `32` | Standard Elo K-factor |
| `duel.provisional_k` | `48` | K-factor during first `provisional_matches` |
| `duel.provisional_matches` | `10` | Provisional duel count |
| `duel.hint_penalty_per_level` | `0.25` | Fraction of positive Elo gain reduced per hint (`0.0`–`1.0`) |
| `duel.seed_policy` | `"current"` | `current`, `midpoint`, `max`, `custom` |
| `duel.target_rating` | `2100` | Goal line drawn on analytics chart |
| `duel.exclude_special_contests` | `true` | Skip `*special` problems |
| `duel.auto_open_browser` | `false` | Open problem URL on duel start |
| `ui.theme` | `"catppuccin-mocha"` | See themes above |
| `ui.border` | `"rounded"` | `rounded`, `heavy`, `double`, `single` |
| `ui.icons` | `"unicode"` | `unicode`, `nerd` (Nerd Font), `ascii` |
| `ui.notifications` | `true` | Uses `notify-send` on verdict & time warnings |
| `ui.kitty_tab_title` | `false` | Updates Kitty tab title during duels (requires `allow_remote_control yes` in `kitty.conf`) |
| `ui.on_duel_start` | `""` | Shell hook run on duel start |
| `ui.on_duel_end` | `""` | Shell hook run on duel end |
| `ui.compact_width` | `72` | Width below which slim split-pane layout activates |
| `ui.show_sparkline` | `true` | Show rating sparkline on Home tab |
| `ui.animations` | `true` | Built-in lightweight terminal animations (spinner, hourglass, radar, sprite, verdict bursts) |
| `ui.animation_style` | `"cat"` | Companion sprite: `cat`, `flame`, `pulse`, `none` |
| `ui.side_art` | `true` | Show borderless fixed-height pixel art on the right in wide/fullscreen windows |
| `ui.side_art_min_width` | `100` | Minimum terminal width (columns) before the right pixel art appears |
| `ui.side_art_height` | `12` | Fixed height (rows) for the borderless right-side pixel art (`4`–`30`) |
| `ui.side_gif` | `""` | Custom GIF/image for the fullscreen right-side panel (blank = built-in animated UFO pixel art) |
| `ui.duel_gif` | `""` | Kitty GIF/image looped during active duel |
| `ui.ac_gif` | `""` | Kitty GIF/image shown on `AC` result |
| `ui.wa_gif` | `""` | Kitty GIF/image flashed briefly (~4s) on new `WA`/`TLE`/`MLE`/`RE` |
| `ui.timeout_gif` | `""` | Kitty GIF/image shown on timeout or give-up |
| `ui.gif_height` | `8` | Kitty GIF display height in rows (`4`–`20`) |

### Animations & Kitty Animated GIFs

Both built-in terminal animations and native Kitty GIFs work together:

- **Built-in animations** (on by default, zero setup, works in narrow splits too):
  - Pulsing Braille spinner and draining hourglass beside the timer.
  - Radar dot while waiting for your first submission.
  - 3-line mood sprite (`cat`, `flame`, `pulse`, or `none`) that reacts to active duel, final 5 minutes, `WA`, and `AC`.
  - Brief sparkle burst on **`AC`** and alert flash on **`WA`/`TLE`**.
- **Kitty-native animated GIFs** (zero-CPU looping via Kitty's graphics protocol; auto-hides in narrow splits):

```bash
eloforces gif                                        # inspect status & slots
eloforces gif ~/Pictures/pixel.gif --slot side       # custom fullscreen right-side panel GIF
eloforces gif ~/Pictures/coding.gif --slot duel      # loop while duel runs
eloforces gif ~/Pictures/party.gif --slot ac         # show on AC
eloforces gif ~/Pictures/bonk.gif --slot wa          # flash briefly on WA/TLE
eloforces gif ~/Pictures/rip.gif --slot timeout      # show on timeout/give-up
eloforces gif --slot side --clear                    # revert to built-in animated pixel art
eloforces gif ~/Pictures/coding.gif --height 10      # preview at 10 rows
```

Supported formats: `.gif`, `.png`, `.jpg`, `.webp`. Requires running in **Kitty** with **Pillow** installed (already available on this machine). Press `v` during a duel to toggle GIFs on/off anytime.

### Custom Hex Colors & Timer Table (in `config.toml`)

```toml
[ui.colors]
accent = "#89b4fa"
success = "#a6e3a1"

[duel.timer_minutes]
"1800" = 25
"1900" = 30
"2000" = 40
"2100" = 50
"2200" = 60
```

### Shell Hooks Example (C++ Template in Kitty)

Available placeholders: `{contest_id}`, `{index}`, `{id}`, `{url}`, `{name}` (and `{outcome}`, `{rating_after}` for `on_duel_end`):

```toml
[ui]
on_duel_start = "cp ~/cp/template.cpp ~/cp/{id}.cpp"
```

### Kitty Split-Pane Tip

Open a narrow vertical split beside Neovim (`Ctrl+Shift+Enter` or `kitty @ launch --location=vsplit`) and run `eloforces duel`. Below `ui.compact_width` (72 columns), EloForces automatically switches to its compact duel widget. Problem IDs are **OSC 8 hyperlinks**, so clicking them opens Codeforces directly.

---

## 7. Friendly Error Handling

- **Mistyped command**: `eloforces deul` → suggests `Did you mean: duel?`
- **Mistyped flag**: `eloforces duel --mde push` → suggests `Did you mean: --mode?`
- **Invalid choice**: `eloforces themes tokyo` → suggests `Did you mean 'tokyo-night'?`
- **Invalid range**: `eloforces duel --min 2200 --max 1900` → suggests swapping values
- **Missing handle / empty DB**: prints exact next command to run (`eloforces bind <handle>`, `eloforces sync`)
- **Unknown CF tag**: suggests the closest valid tag from your synced database

---

## 8. Troubleshooting

- **`zsh` completion doesn't trigger**: Confirm `~/.local/share/zsh/site-functions` is in `$fpath` *before* `compinit` in `~/.zshrc`, delete `~/.zcompdump*`, and run `exec zsh`.
- **Icons show as boxes**: Set `eloforces config set ui.icons unicode` (or `ascii`), or install a Nerd Font for `nerd`.
- **Colors look off**: Try `eloforces themes ansi` to inherit your `kitty.conf` palette.
- **Codeforces API errors/timeouts**: Codeforces sometimes slows down during live contests; EloForces keeps your timer running and retries automatically.


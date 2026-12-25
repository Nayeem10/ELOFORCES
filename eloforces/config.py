"""XDG-compliant configuration management (TOML) for EloForces."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any


APP_NAME = "eloforces"

VALID_MODES = ("push", "upsolve", "contest", "balanced", "tag")
VALID_THEMES = (
    "catppuccin-mocha",
    "tokyo-night",
    "gruvbox-dark",
    "nord",
    "rose-pine",
    "ansi",
)
VALID_BORDERS = ("rounded", "heavy", "double", "single")
VALID_ICONS = ("unicode", "nerd", "ascii")
VALID_ANIM_STYLES = ("cat", "flame", "pulse", "none")
VALID_SEED_POLICIES = ("current", "midpoint", "max", "custom")


def xdg_config_dir() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / APP_NAME


def xdg_data_dir() -> Path:
    base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / APP_NAME


def config_path() -> Path:
    override = os.environ.get("ELOFORCES_CONFIG")
    return Path(override) if override else xdg_config_dir() / "config.toml"


def db_path() -> Path:
    override = os.environ.get("ELOFORCES_DB")
    return Path(override) if override else xdg_data_dir() / "eloforces.db"


def history_path() -> Path:
    return xdg_data_dir() / "repl_history"


@dataclass
class DuelConfig:
    default_mode: str = "push"
    blind_mode: bool = True
    min_contest_id: int = 1500
    poll_interval_sec: int = 15
    grace_period_sec: int = 20
    judge_timeout_sec: int = 180
    k_factor: int = 32
    provisional_k: int = 48
    provisional_matches: int = 10
    hint_penalty_per_level: float = 0.25  # fraction of positive Elo gain removed per hint
    seed_policy: str = "current"  # current | midpoint | max | custom
    target_rating: int = 2100
    exclude_special_contests: bool = True
    auto_open_browser: bool = False
    # Piecewise rating -> minutes map (interpolated linearly)
    timer_minutes: dict[str, int] = field(
        default_factory=lambda: {
            "800": 10,
            "1200": 15,
            "1500": 20,
            "1700": 22,
            "1800": 25,
            "1900": 30,
            "2000": 40,
            "2100": 50,
            "2200": 60,
            "2300": 70,
            "2400": 80,
            "2600": 95,
        }
    )


@dataclass
class UIConfig:
    theme: str = "catppuccin-mocha"
    border: str = "rounded"
    icons: str = "unicode"
    notifications: bool = True
    kitty_tab_title: bool = False
    on_duel_start: str = ""
    on_duel_end: str = ""
    compact_width: int = 72
    show_sparkline: bool = True
    animations: bool = True
    animation_style: str = "cat"  # cat | flame | pulse | none
    side_art: bool = True
    side_art_min_width: int = 100
    side_art_height: int = 12
    side_gif: str = ""
    duel_gif: str = ""
    ac_gif: str = ""
    wa_gif: str = ""
    timeout_gif: str = ""
    gif_height: int = 8
    # Optional custom hex overrides: {"accent": "#89b4fa", ...}
    colors: dict[str, str] = field(default_factory=dict)


@dataclass
class AppConfig:
    bound_handle: str = ""
    duel: DuelConfig = field(default_factory=DuelConfig)
    ui: UIConfig = field(default_factory=UIConfig)


CONFIG_KEY_DOCS: dict[str, tuple[str, str]] = {
    "bound_handle": ("str", "Default bound Codeforces handle"),
    "duel.default_mode": ("mode", f"Default matchmaking mode: {', '.join(VALID_MODES)}"),
    "duel.blind_mode": ("bool", "Hide tags and exact rating during duels"),
    "duel.min_contest_id": ("int", "Minimum contest ID (0 = include all contests)"),
    "duel.poll_interval_sec": ("int", "Seconds between automatic submission checks (min 5)"),
    "duel.grace_period_sec": ("int", "Seconds to keep checking after 00:00 for last-second submissions"),
    "duel.judge_timeout_sec": ("int", "Max seconds to wait after 00:00 while an in-time submission is judging"),
    "duel.k_factor": ("int", "Standard Elo K-factor"),
    "duel.provisional_k": ("int", "Elo K-factor for provisional matches"),
    "duel.provisional_matches": ("int", "Number of initial provisional matches"),
    "duel.hint_penalty_per_level": ("float", "Positive Elo gain fraction reduced per hint (0..1)"),
    "duel.seed_policy": ("seed", f"Initial rating on bind: {', '.join(VALID_SEED_POLICIES)}"),
    "duel.target_rating": ("int", "Goal rating shown on analytics chart"),
    "duel.exclude_special_contests": ("bool", "Skip April Fools / unrated / unusual indices"),
    "duel.auto_open_browser": ("bool", "Open problem URL automatically when duel starts"),
    "ui.theme": ("theme", f"Color theme: {', '.join(VALID_THEMES)}"),
    "ui.border": ("border", f"Box border style: {', '.join(VALID_BORDERS)}"),
    "ui.icons": ("icons", f"Icon style: {', '.join(VALID_ICONS)}"),
    "ui.notifications": ("bool", "Send desktop notifications via notify-send"),
    "ui.kitty_tab_title": ("bool", "Update Kitty tab title while a duel is active"),
    "ui.on_duel_start": ("str", "Optional shell hook run when duel starts ({contest_id}, {index}, {id}, {url}, {name})"),
    "ui.on_duel_end": ("str", "Optional shell hook run when duel ends (+ {outcome}, {rating_after})"),
    "ui.compact_width": ("int", "Terminal width threshold for compact split-pane layout"),
    "ui.show_sparkline": ("bool", "Show rating sparkline on dashboard"),
    "ui.animations": ("bool", "Enable lightweight built-in terminal animations during duels"),
    "ui.animation_style": ("anim", f"Built-in duel sprite style: {', '.join(VALID_ANIM_STYLES)}"),
    "ui.side_art": ("bool", "Show animated pixel-art panel on the right in wide/fullscreen windows"),
    "ui.side_art_min_width": ("int", "Minimum terminal width (cols) to show the right pixel-art panel"),
    "ui.side_art_height": ("int", "Fixed height (rows) for the borderless right-side pixel art (4..30)"),
    "ui.side_gif": ("str", "Optional custom GIF/image for the fullscreen right-side pixel-art panel"),
    "ui.duel_gif": ("str", "Optional GIF/image path looped in Kitty while a duel runs"),
    "ui.ac_gif": ("str", "Optional GIF/image path shown in Kitty on AC"),
    "ui.wa_gif": ("str", "Optional GIF/image path flashed briefly in Kitty on WA/TLE"),
    "ui.timeout_gif": ("str", "Optional GIF/image path shown in Kitty on timeout/give-up"),
    "ui.gif_height": ("int", "Kitty GIF display height in terminal rows (4..20)"),
}


def _apply_section(target: Any, data: dict[str, Any]) -> None:
    valid_names = {f.name for f in fields(target)}
    for key, value in data.items():
        if key not in valid_names:
            continue
        if key == "timer_minutes" and isinstance(value, dict):
            target.timer_minutes = {str(k): int(v) for k, v in value.items()}
        elif key == "colors" and isinstance(value, dict):
            target.colors = {str(k): str(v) for k, v in value.items()}
        else:
            setattr(target, key, value)


def _toml_value(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        return f"{val:.4g}"
    if isinstance(val, str):
        escaped = val.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        return f'"{escaped}"'
    raise TypeError(f"Unsupported TOML value type: {type(val)}")


def load_config() -> AppConfig:
    cfg = AppConfig()
    path = config_path()
    if not path.exists():
        return cfg
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return cfg

    if isinstance(raw.get("bound_handle"), str):
        cfg.bound_handle = raw["bound_handle"].strip()
    if isinstance(raw.get("duel"), dict):
        _apply_section(cfg.duel, raw["duel"])
    if isinstance(raw.get("ui"), dict):
        _apply_section(cfg.ui, raw["ui"])

    # Clamp / sanitize key values
    if cfg.duel.default_mode not in VALID_MODES:
        cfg.duel.default_mode = "push"
    if cfg.duel.seed_policy not in VALID_SEED_POLICIES:
        cfg.duel.seed_policy = "current"
    cfg.duel.poll_interval_sec = max(5, int(cfg.duel.poll_interval_sec))
    cfg.duel.grace_period_sec = max(0, min(120, int(cfg.duel.grace_period_sec)))
    cfg.duel.judge_timeout_sec = max(15, min(600, int(cfg.duel.judge_timeout_sec)))
    cfg.duel.hint_penalty_per_level = max(0.0, min(1.0, float(cfg.duel.hint_penalty_per_level)))
    if cfg.ui.theme not in VALID_THEMES:
        cfg.ui.theme = "catppuccin-mocha"
    if cfg.ui.border not in VALID_BORDERS:
        cfg.ui.border = "rounded"
    if cfg.ui.icons not in VALID_ICONS:
        cfg.ui.icons = "unicode"
    if cfg.ui.animation_style not in VALID_ANIM_STYLES:
        cfg.ui.animation_style = "cat"
    cfg.ui.gif_height = max(4, min(20, int(cfg.ui.gif_height)))
    cfg.ui.compact_width = max(40, int(cfg.ui.compact_width))
    cfg.ui.side_art_min_width = max(84, int(cfg.ui.side_art_min_width))
    cfg.ui.side_art_height = max(4, min(30, int(cfg.ui.side_art_height)))
    return cfg


def save_config(cfg: AppConfig) -> Path:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = [
        "# EloForces configuration (XDG TOML)",
        f"bound_handle = {_toml_value(cfg.bound_handle)}",
        "",
        "[duel]",
        f"default_mode = {_toml_value(cfg.duel.default_mode)}",
        f"blind_mode = {_toml_value(cfg.duel.blind_mode)}",
        f"min_contest_id = {_toml_value(cfg.duel.min_contest_id)}",
        f"poll_interval_sec = {_toml_value(cfg.duel.poll_interval_sec)}",
        f"grace_period_sec = {_toml_value(cfg.duel.grace_period_sec)}",
        f"judge_timeout_sec = {_toml_value(cfg.duel.judge_timeout_sec)}",
        f"k_factor = {_toml_value(cfg.duel.k_factor)}",
        f"provisional_k = {_toml_value(cfg.duel.provisional_k)}",
        f"provisional_matches = {_toml_value(cfg.duel.provisional_matches)}",
        f"hint_penalty_per_level = {_toml_value(cfg.duel.hint_penalty_per_level)}",
        f"seed_policy = {_toml_value(cfg.duel.seed_policy)}",
        f"target_rating = {_toml_value(cfg.duel.target_rating)}",
        f"exclude_special_contests = {_toml_value(cfg.duel.exclude_special_contests)}",
        f"auto_open_browser = {_toml_value(cfg.duel.auto_open_browser)}",
        "",
        "[duel.timer_minutes]",
    ]
    for rating_k, mins in sorted(cfg.duel.timer_minutes.items(), key=lambda kv: int(kv[0])):
        lines.append(f'"{rating_k}" = {int(mins)}')

    lines.extend(
        [
            "",
            "[ui]",
            f"theme = {_toml_value(cfg.ui.theme)}",
            f"border = {_toml_value(cfg.ui.border)}",
            f"icons = {_toml_value(cfg.ui.icons)}",
            f"notifications = {_toml_value(cfg.ui.notifications)}",
            f"kitty_tab_title = {_toml_value(cfg.ui.kitty_tab_title)}",
            f"on_duel_start = {_toml_value(cfg.ui.on_duel_start)}",
            f"on_duel_end = {_toml_value(cfg.ui.on_duel_end)}",
            f"compact_width = {_toml_value(cfg.ui.compact_width)}",
            f"show_sparkline = {_toml_value(cfg.ui.show_sparkline)}",
            f"animations = {_toml_value(cfg.ui.animations)}",
            f"animation_style = {_toml_value(cfg.ui.animation_style)}",
            f"side_art = {_toml_value(cfg.ui.side_art)}",
            f"side_art_min_width = {_toml_value(cfg.ui.side_art_min_width)}",
            f"side_art_height = {_toml_value(cfg.ui.side_art_height)}",
            f"side_gif = {_toml_value(cfg.ui.side_gif)}",
            f"duel_gif = {_toml_value(cfg.ui.duel_gif)}",
            f"ac_gif = {_toml_value(cfg.ui.ac_gif)}",
            f"wa_gif = {_toml_value(cfg.ui.wa_gif)}",
            f"timeout_gif = {_toml_value(cfg.ui.timeout_gif)}",
            f"gif_height = {_toml_value(cfg.ui.gif_height)}",
        ]
    )
    if cfg.ui.colors:
        lines.extend(["", "[ui.colors]"])
        for k, v in sorted(cfg.ui.colors.items()):
            lines.append(f"{k} = {_toml_value(v)}")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def config_value_choices(key: str) -> list[str]:
    """Return autocomplete/validation choices for discrete config keys."""
    if key == "ui.theme":
        return list(VALID_THEMES)
    if key == "ui.border":
        return list(VALID_BORDERS)
    if key == "ui.icons":
        return list(VALID_ICONS)
    if key == "ui.animation_style":
        return list(VALID_ANIM_STYLES)
    if key == "duel.default_mode":
        return list(VALID_MODES)
    if key == "duel.seed_policy":
        return list(VALID_SEED_POLICIES)
    if key in CONFIG_KEY_DOCS and CONFIG_KEY_DOCS[key][0] == "bool":
        return ["true", "false"]
    return []


def parse_bool(raw: str) -> bool:
    v = raw.strip().lower()
    if v in ("true", "1", "yes", "y", "on"):
        return True
    if v in ("false", "0", "no", "n", "off"):
        return False
    raise ValueError(f"Expected a boolean (true/false, on/off, yes/no), got '{raw}'.")


def get_config_value(cfg: AppConfig, dotted_key: str) -> Any:
    if dotted_key == "bound_handle":
        return cfg.bound_handle
    if dotted_key.startswith("duel."):
        return getattr(cfg.duel, dotted_key.split(".", 1)[1])
    if dotted_key.startswith("ui."):
        return getattr(cfg.ui, dotted_key.split(".", 1)[1])
    raise KeyError(dotted_key)


def set_config_value(cfg: AppConfig, dotted_key: str, raw_value: str) -> Any:
    if dotted_key not in CONFIG_KEY_DOCS:
        raise KeyError(dotted_key)
    kind, _ = CONFIG_KEY_DOCS[dotted_key]
    value: Any
    if kind == "bool":
        value = parse_bool(raw_value)
    elif kind == "int":
        value = int(raw_value)
        if dotted_key == "duel.poll_interval_sec" and value < 5:
            raise ValueError("poll_interval_sec must be >= 5 to respect Codeforces rate limits.")
        if dotted_key == "duel.grace_period_sec" and not (0 <= value <= 120):
            raise ValueError("grace_period_sec must be between 0 and 120 seconds.")
        if dotted_key == "duel.judge_timeout_sec" and not (15 <= value <= 600):
            raise ValueError("judge_timeout_sec must be between 15 and 600 seconds.")
        if dotted_key == "duel.min_contest_id" and value < 0:
            raise ValueError("min_contest_id must be >= 0.")
        if dotted_key == "ui.compact_width" and value < 40:
            raise ValueError("compact_width must be >= 40.")
        if dotted_key == "ui.side_art_min_width" and value < 84:
            raise ValueError("side_art_min_width must be >= 84 columns.")
        if dotted_key == "ui.side_art_height" and not (4 <= value <= 30):
            raise ValueError("side_art_height must be between 4 and 30 rows.")
        if dotted_key == "ui.gif_height" and not (4 <= value <= 20):
            raise ValueError("gif_height must be between 4 and 20 rows.")
    elif kind == "float":
        value = float(raw_value)
        if dotted_key == "duel.hint_penalty_per_level" and not (0.0 <= value <= 1.0):
            raise ValueError("hint_penalty_per_level must be between 0.0 and 1.0.")
    elif kind == "mode":
        if raw_value not in VALID_MODES:
            raise ValueError(f"Invalid mode '{raw_value}'. Choose one of: {', '.join(VALID_MODES)}")
        value = raw_value
    elif kind == "theme":
        if raw_value not in VALID_THEMES:
            raise ValueError(f"Invalid theme '{raw_value}'. Choose one of: {', '.join(VALID_THEMES)}")
        value = raw_value
    elif kind == "border":
        if raw_value not in VALID_BORDERS:
            raise ValueError(f"Invalid border '{raw_value}'. Choose one of: {', '.join(VALID_BORDERS)}")
        value = raw_value
    elif kind == "icons":
        if raw_value not in VALID_ICONS:
            raise ValueError(f"Invalid icon set '{raw_value}'. Choose one of: {', '.join(VALID_ICONS)}")
        value = raw_value
    elif kind == "anim":
        if raw_value not in VALID_ANIM_STYLES:
            raise ValueError(
                f"Invalid animation style '{raw_value}'. Choose one of: {', '.join(VALID_ANIM_STYLES)}"
            )
        value = raw_value
    elif kind == "seed":
        if raw_value not in VALID_SEED_POLICIES:
            raise ValueError(
                f"Invalid seed policy '{raw_value}'. Choose one of: {', '.join(VALID_SEED_POLICIES)}"
            )
        value = raw_value
    else:
        value = raw_value

    if dotted_key == "bound_handle":
        cfg.bound_handle = value
    elif dotted_key.startswith("duel."):
        setattr(cfg.duel, dotted_key.split(".", 1)[1], value)
    elif dotted_key.startswith("ui."):
        setattr(cfg.ui, dotted_key.split(".", 1)[1], value)
    return value


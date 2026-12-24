"""Kitty-friendly truecolor themes, box drawing, icons, and OSC 8 links."""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, replace
from typing import Iterable

from ..config import UIConfig


ANSI_RE = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[ -/]*[@-~]")


@dataclass(frozen=True)
class Theme:
    name: str
    accent: str
    accent2: str
    success: str
    warning: str
    danger: str
    info: str
    text: str
    muted: str
    border: str
    surface: str = ""
    is_ansi: bool = False


THEMES: dict[str, Theme] = {
    "catppuccin-mocha": Theme(
        name="catppuccin-mocha",
        accent="#cba6f7",
        accent2="#89b4fa",
        success="#a6e3a1",
        warning="#f9e2af",
        danger="#f38ba8",
        info="#94e2d5",
        text="#cdd6f4",
        muted="#6c7086",
        border="#585b70",
        surface="#313244",
    ),
    "tokyo-night": Theme(
        name="tokyo-night",
        accent="#7aa2f7",
        accent2="#bb9af7",
        success="#9ece6a",
        warning="#e0af68",
        danger="#f7768e",
        info="#7dcfff",
        text="#c0caf5",
        muted="#565f89",
        border="#414868",
        surface="#24283b",
    ),
    "gruvbox-dark": Theme(
        name="gruvbox-dark",
        accent="#fe8019",
        accent2="#d3869b",
        success="#b8bb26",
        warning="#fabd2f",
        danger="#fb4934",
        info="#83a598",
        text="#ebdbb2",
        muted="#928374",
        border="#665c54",
        surface="#3c3836",
    ),
    "nord": Theme(
        name="nord",
        accent="#88c0d0",
        accent2="#b48ead",
        success="#a3be8c",
        warning="#ebcb8b",
        danger="#bf616a",
        info="#81a1c1",
        text="#eceff4",
        muted="#616e88",
        border="#4c566a",
        surface="#3b4252",
    ),
    "rose-pine": Theme(
        name="rose-pine",
        accent="#c4a7e7",
        accent2="#9ccfd8",
        success="#31748f",
        warning="#f6c177",
        danger="#eb6f92",
        info="#ebbcba",
        text="#e0def4",
        muted="#6e6a86",
        border="#524f67",
        surface="#26233a",
    ),
    "ansi": Theme(
        name="ansi",
        accent="35",
        accent2="34",
        success="32",
        warning="33",
        danger="31",
        info="36",
        text="37",
        muted="90",
        border="90",
        surface="",
        is_ansi=True,
    ),
}

BORDERS: dict[str, tuple[str, str, str, str, str, str, str, str]] = {
    "rounded": ("╭", "╮", "╰", "╯", "─", "│", "├", "┤"),
    "heavy": ("┏", "┓", "┗", "┛", "━", "┃", "┣", "┫"),
    "double": ("╔", "╗", "╚", "╝", "═", "║", "╠", "╣"),
    "single": ("┌", "┐", "└", "┘", "─", "│", "├", "┤"),
}

ICON_SETS: dict[str, dict[str, str]] = {
    "unicode": {
        "sword": "⚔",
        "ok": "✔",
        "fail": "✖",
        "warn": "▲",
        "info": "●",
        "clock": "◷",
        "fire": "▲",
        "star": "★",
        "link": "↗",
        "hint": "◈",
        "target": "◎",
        "arrow": "→",
        "bar_full": "█",
        "bar_empty": "░",
    },
    "nerd": {
        "sword": "󰓥",
        "ok": "",
        "fail": "",
        "warn": "",
        "info": "",
        "clock": "",
        "fire": "",
        "star": "",
        "link": "",
        "hint": "",
        "target": "",
        "arrow": "",
        "bar_full": "█",
        "bar_empty": "░",
    },
    "ascii": {
        "sword": "[X]",
        "ok": "[OK]",
        "fail": "[!!]",
        "warn": "[!]",
        "info": "[i]",
        "clock": "[T]",
        "fire": "*",
        "star": "*",
        "link": "->",
        "hint": "[?]",
        "target": "@",
        "arrow": "->",
        "bar_full": "#",
        "bar_empty": "-",
    },
}


def resolve_theme(ui: UIConfig) -> Theme:
    base = THEMES.get(ui.theme, THEMES["catppuccin-mocha"])
    if not ui.colors:
        return base
    valid = {
        k: v
        for k, v in ui.colors.items()
        if hasattr(base, k) and k not in ("name", "is_ansi") and v.startswith("#") and len(v) == 7
    }
    return replace(base, **valid) if valid else base


def get_icons(style: str) -> dict[str, str]:
    return ICON_SETS.get(style, ICON_SETS["unicode"])


def supports_color(stream=None) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    s = stream if stream is not None else sys.stdout
    return hasattr(s, "isatty") and s.isatty()


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def fg(
    text: str,
    color: str,
    *,
    bold: bool = False,
    dim: bool = False,
    italic: bool = False,
    bg: str = "",
    enabled: bool = True,
    is_ansi: bool = False,
) -> str:
    if not enabled:
        return text
    codes: list[str] = []
    if bold:
        codes.append("1")
    if dim:
        codes.append("2")
    if italic:
        codes.append("3")
    if color:
        if is_ansi or not color.startswith("#"):
            codes.append(color)
        else:
            r, g, b = _hex_to_rgb(color)
            codes.append(f"38;2;{r};{g};{b}")
    if bg:
        if bg.startswith("#"):
            r, g, b = _hex_to_rgb(bg)
            codes.append(f"48;2;{r};{g};{b}")
        else:
            codes.append(bg)
    if not codes:
        return text
    return f"\x1b[{';'.join(codes)}m{text}\x1b[0m"


def visible_len(s: str) -> int:
    return len(ANSI_RE.sub("", s))


def truncate_visible(s: str, width: int) -> str:
    if width <= 0:
        return ""
    if visible_len(s) <= width:
        return s
    plain = ANSI_RE.sub("", s)
    if width <= 1:
        return plain[:width]
    return plain[: width - 1] + "…"


def osc8_link(url: str, label: str, *, enabled: bool = True) -> str:
    """Wrap label in an OSC 8 terminal hyperlink (supported natively by Kitty)."""
    if not enabled or os.environ.get("TERM") == "dumb":
        return label
    return f"\x1b]8;;{url}\x1b\\{label}\x1b]8;;\x1b\\"


def is_kitty() -> bool:
    return bool(os.environ.get("KITTY_WINDOW_ID")) or "kitty" in os.environ.get("TERM", "").lower()


def render_box(
    lines: Iterable[str],
    *,
    title: str = "",
    width: int = 68,
    theme: Theme | None = None,
    border_style: str = "rounded",
    color_enabled: bool = True,
    padding: int = 1,
) -> str:
    th = theme or THEMES["catppuccin-mocha"]
    tl, tr, bl, br, h, v, tee_l, tee_r = BORDERS.get(border_style, BORDERS["rounded"])
    inner = max(10, width - 2)
    content_w = max(4, inner - 2 * padding)
    pad = " " * padding

    def c_border(s: str) -> str:
        return fg(s, th.border, enabled=color_enabled, is_ansi=th.is_ansi)

    if title:
        t_clean = f" {title} "
        t_vis = visible_len(t_clean)
        if t_vis > inner - 2:
            t_clean = f" {truncate_visible(title, inner - 4)} "
            t_vis = visible_len(t_clean)
        rem = max(0, inner - t_vis - 1)
        top = (
            c_border(tl + h)
            + fg(t_clean, th.accent, bold=True, enabled=color_enabled, is_ansi=th.is_ansi)
            + c_border(h * rem + tr)
        )
    else:
        top = c_border(tl + h * inner + tr)

    out = [top]
    for raw in lines:
        if raw == "---":
            out.append(c_border(tee_l + h * inner + tee_r))
            continue
        vis = visible_len(raw)
        if vis > content_w:
            raw = truncate_visible(raw, content_w)
            vis = visible_len(raw)
        right_pad = " " * max(0, content_w - vis)
        out.append(c_border(v) + pad + raw + right_pad + pad + c_border(v))

    out.append(c_border(bl + h * inner + br))
    return "\n".join(out)


def cf_rank_color(rating: int, theme: Theme) -> str:
    if rating >= 2400:
        return theme.danger
    if rating >= 2100:
        return theme.warning
    if rating >= 1900:
        return theme.accent
    if rating >= 1600:
        return theme.accent2
    if rating >= 1400:
        return theme.info
    if rating >= 1200:
        return theme.success
    return theme.muted


def cf_rank_name(rating: int) -> str:
    if rating >= 3000:
        return "Legendary GM"
    if rating >= 2600:
        return "International GM"
    if rating >= 2400:
        return "Grandmaster"
    if rating >= 2300:
        return "International Master"
    if rating >= 2100:
        return "Master"
    if rating >= 1900:
        return "Candidate Master"
    if rating >= 1600:
        return "Expert"
    if rating >= 1400:
        return "Specialist"
    if rating >= 1200:
        return "Pupil"
    return "Newbie"

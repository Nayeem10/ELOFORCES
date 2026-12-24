"""Unicode terminal sparklines, rating trend charts, and progress bars."""

from __future__ import annotations

from .themes import ICON_SETS, THEMES, Theme, fg


def sparkline(values: list[int], width: int = 32) -> str:
    if not values:
        return ""
    blocks = "▁▂▃▄▅▆▇█"
    pts = values[-width:] if len(values) > width else values
    lo, hi = min(pts), max(pts)
    if lo == hi:
        return blocks[3] * len(pts)
    out = []
    for v in pts:
        idx = int((v - lo) / (hi - lo) * (len(blocks) - 1))
        out.append(blocks[max(0, min(len(blocks) - 1, idx))])
    return "".join(out)


def ascii_line_chart(
    values: list[int],
    *,
    height: int = 8,
    width: int = 44,
    target: int | None = None,
    theme: Theme | None = None,
    color_enabled: bool = True,
) -> list[str]:
    """Render a crisp Unicode rating trend chart with optional target line."""
    th = theme or THEMES["catppuccin-mocha"]
    if not values:
        return [fg("No rated matches yet.", th.muted, enabled=color_enabled, is_ansi=th.is_ansi)]

    if len(values) > width:
        step = len(values) / width
        pts = [values[int(i * step)] for i in range(width)]
    else:
        pts = list(values)

    lo = min(pts + ([target] if target is not None else []))
    hi = max(pts + ([target] if target is not None else []))
    pad = max(20, (hi - lo) // 8)
    lo -= pad
    hi += pad
    span = max(1, hi - lo)

    grid = [[" " for _ in range(len(pts))] for _ in range(height)]
    target_row = None
    if target is not None:
        target_row = height - 1 - int(round((target - lo) / span * (height - 1)))
        if 0 <= target_row < height:
            for x in range(len(pts)):
                grid[target_row][x] = "┄"

    for x, val in enumerate(pts):
        row = height - 1 - int(round((val - lo) / span * (height - 1)))
        row = max(0, min(height - 1, row))
        grid[row][x] = "●"

    lines: list[str] = []
    for r in range(height):
        label_val = int(hi - (r / max(1, height - 1)) * span)
        lbl = fg(f"{label_val:4d} │", th.muted, enabled=color_enabled, is_ansi=th.is_ansi)
        row_chars = []
        for ch in grid[r]:
            if ch == "●":
                row_chars.append(fg("●", th.accent, bold=True, enabled=color_enabled, is_ansi=th.is_ansi))
            elif ch == "┄":
                row_chars.append(fg("┄", th.warning, dim=True, enabled=color_enabled, is_ansi=th.is_ansi))
            else:
                row_chars.append(" ")
        suffix = ""
        if target_row is not None and r == target_row:
            suffix = fg(f" goal {target}", th.warning, dim=True, enabled=color_enabled, is_ansi=th.is_ansi)
        lines.append(lbl + "".join(row_chars) + suffix)

    axis = fg("     └" + "─" * len(pts), th.muted, enabled=color_enabled, is_ansi=th.is_ansi)
    lines.append(axis)
    return lines


def progress_bar(
    ratio: float,
    width: int = 24,
    *,
    theme: Theme | None = None,
    icons: dict[str, str] | None = None,
    color_enabled: bool = True,
) -> str:
    th = theme or THEMES["catppuccin-mocha"]
    ic = icons or ICON_SETS["unicode"]
    r = max(0.0, min(1.0, ratio))
    filled = int(round(r * width))
    empty = width - filled
    bar_color = th.success if r < 0.6 else (th.warning if r < 0.85 else th.danger)
    return (
        fg(ic["bar_full"] * filled, bar_color, enabled=color_enabled, is_ansi=th.is_ansi)
        + fg(ic["bar_empty"] * empty, th.muted, dim=True, enabled=color_enabled, is_ansi=th.is_ansi)
    )

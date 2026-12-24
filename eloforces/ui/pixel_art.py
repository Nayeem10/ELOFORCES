"""Dynamic UFO pixel-art animation engine (transparent Kitty GIFs + half-block fallback)."""

from __future__ import annotations

import math
from pathlib import Path

from .themes import Theme, fg
from .ufo_art import (
    ART_H,
    ART_W,
    PALETTE,
    draw_circle,
    draw_cloud_cluster,
    draw_crater_ground,
    draw_line,
    draw_satellite,
    draw_smoke_puff,
    draw_star,
    draw_ufo,
    new_canvas,
    put,
)


RGB = tuple[int, int, int]
Pixel = RGB | None

# (frame_count, frame_delay_ms, default_loop)
STATE_SPECS: dict[str, tuple[int, int, bool]] = {
    "idle": (16, 150, True),
    "cruise_0": (12, 120, True),
    "cruise_1": (12, 80, True),
    "cruise_2": (10, 50, True),
    "cruise_3": (8, 30, True),
    "hit": (14, 90, False),
    "crash": (16, 100, False),
    "wreck": (8, 210, True),
    "ac": (14, 90, True),
    "loss": (10, 180, True),
}

# Backwards-compatible aliases
_STATE_ALIASES = {
    "running": "cruise_1",
    "panic": "cruise_3",
    "timeout": "crash",
    "wa": "hit",
}


def resolve_state(mood: str) -> str:
    m = _STATE_ALIASES.get(mood, mood)
    return m if m in STATE_SPECS else "idle"


def cruise_state_for_progress(progress: float) -> str:
    """Map duel elapsed ratio (0.0 .. 1.0+) to an accelerating cruise tier."""
    if progress < 0.35:
        return "cruise_0"
    if progress < 0.65:
        return "cruise_1"
    if progress < 0.85:
        return "cruise_2"
    return "cruise_3"


def _draw_speed_lines(cv: list[list[str]], frame: int, count: int, color: str = "B", length: int = 8) -> None:
    """Draw diagonal streaking speed lines moving down-right (UFO flies up-left)."""
    seeds = (
        (6, 4), (48, 3), (14, 34), (54, 18), (30, 2),
        (58, 32), (8, 20), (38, 40), (22, 12), (44, 24),
    )
    for idx in range(min(count, len(seeds))):
        bx, by = seeds[idx]
        travel = ((frame * (6 + idx % 3) + idx * 9) % 44) - 10
        x0 = bx + travel * 0.65
        y0 = by + travel * 0.42
        draw_line(cv, x0, y0, x0 + length * 0.82, y0 + length * 0.48, color if idx % 2 == 0 else "w")


def _draw_floating_sparkles(cv: list[list[str]], frame: int, color: str = "y") -> None:
    spots = ((10, 9), (53, 11), (12, 37), (52, 35), (26, 5))
    for i, (sx, sy) in enumerate(spots):
        phase = (frame + i * 3) % 12
        if phase in (0, 1):
            put(cv, sx, sy, "w")
            if phase == 0:
                put(cv, sx - 1, sy, color)
                put(cv, sx + 1, sy, color)
                put(cv, sx, sy - 1, color)
                put(cv, sx, sy + 1, color)
        elif phase == 2:
            put(cv, sx, sy, color)


def _render_idle(cv: list[list[str]], f: int) -> None:
    t = 2 * math.pi * f / 16.0
    bob_y = math.sin(t) * 2.8
    sway_x = math.cos(t * 0.5) * 1.1
    tilt = -25.0 + math.sin(t) * 3.5
    _draw_floating_sparkles(cv, f, "y")
    draw_ufo(
        cv,
        30.5 + sway_x,
        22.0 + bob_y,
        angle_deg=tilt,
        flame_power=0.88 + 0.14 * math.sin(t * 2),
        flame_style="fire",
        frame=f,
        spark_on=(f % 8 not in (6, 7)),
    )


def _render_cruise(cv: list[list[str]], f: int, tier: int) -> None:
    n_frames = STATE_SPECS[f"cruise_{tier}"][0]
    t = 2 * math.pi * f / n_frames
    # Progressive acceleration visual profile:
    # pitch steepens, flame roars hotter/longer, denser speed streaks, subtle vibration
    pitches = (-28.0, -32.0, -37.0, -42.0)
    powers = (1.05, 1.38, 1.72, 2.15)
    styles = ("fire", "fire", "overdrive", "overdrive")
    line_counts = (3, 5, 7, 10)
    line_lens = (6, 9, 13, 16)
    line_cols = ("b", "B", "y", "r")

    _draw_speed_lines(cv, f * (tier + 1), line_counts[tier], color=line_cols[tier], length=line_lens[tier])

    # Slight forward lean + bob; overdrive adds tight turbulence jitter
    dx = (-1.5 - tier * 0.9) + math.sin(t) * (1.2 if tier < 2 else 0.7)
    dy = (-0.8 - tier * 0.5) + math.cos(t * 2) * (1.6 if tier < 2 else 0.8)
    if tier >= 2:
        dx += 0.9 if f % 2 == 0 else -0.9
    if tier == 3:
        dy += 0.8 if (f // 1) % 2 == 0 else -0.8

    cx, cy = 30.5 + dx, 22.0 + dy

    # Sleek curved Mach shock-cone ripple arcs hugging the nose at high acceleration!
    if tier >= 2:
        for r_off in (0, 1):
            if (f + r_off) % 2 == 0:
                arc_col = "w" if (tier == 3 and r_off == 0) else ("y" if tier == 3 else "B")
                rad = 18.0 + r_off * 3.5
                for deg in range(138, 224, 6):
                    a_r = math.radians(deg)
                    put(cv, cx - 2.0 + math.cos(a_r) * rad, cy - 2.5 + math.sin(a_r) * rad * 0.56, arc_col)

    # Trailing plasma ember droplets
    for k in range(tier + 2):
        et = ((f * (2 + tier) + k * 5) % 14) / 14.0
        ex = cx + 11.0 + et * (16.0 + tier * 5.0)
        ey = cy + 9.0 + et * (12.0 + tier * 3.0) + math.sin(k * 2.1 + f) * 2.2
        put(cv, ex, ey, "w" if et < 0.25 else ("y" if et < 0.55 else ("a" if tier < 3 else "v")))

    draw_ufo(
        cv,
        cx,
        cy,
        angle_deg=pitches[tier] + math.sin(t) * 2.0,
        flame_power=powers[tier],
        flame_style=styles[tier],
        frame=f,
        spark_on=True,
    )


def _render_hit(cv: list[list[str]], f: int) -> None:
    """14-frame dramatic satellite collision with debris & recoil."""
    if f < 4:
        # Satellite streaks in from top-right toward UFO rim
        p = f / 3.0
        ufo_x, ufo_y = 28.0, 23.0 + math.sin(f) * 0.8
        sat_x = 58.0 - p * 21.0
        sat_y = 6.0 + p * 12.0
        draw_line(cv, sat_x + 6, sat_y - 3, sat_x + 14, sat_y - 8, "w")
        draw_ufo(cv, ufo_x, ufo_y, angle_deg=-26.0, flame_power=1.1, flame_style="fire", frame=f)
        draw_satellite(cv, sat_x, sat_y, angle_deg=24.0 + f * 8.0, frame=f, scale=0.95)
        return

    if f == 4:
        # Hit-freeze flash frame!
        draw_ufo(cv, 26.0, 25.0, angle_deg=-18.0, flame_power=0.5, flame_style="fire", frame=f, flash_white=True)
        draw_star(cv, 37.0, 18.0, 14.0, ch="y", core="x", rays=6)
        draw_circle(cv, 37.0, 18.0, 6.0, "a", outline="w")
        draw_star(cv, 37.0, 18.0, 8.0, ch="w", core="x", rays=4)
        return

    # Recoil + wobbling UFO + exploding satellite shards + smoke
    t = (f - 4) / 9.0  # 0.1 .. 1.0
    recoil = math.sin(min(1.0, t * 1.4) * math.pi)
    wobble = math.sin((f - 4) * 2.4) * 14.0 * (1.0 - t * 0.65)
    ufo_x = 28.0 - recoil * 8.5
    ufo_y = 23.0 + recoil * 5.0
    draw_ufo(
        cv,
        ufo_x,
        ufo_y,
        angle_deg=-26.0 + wobble,
        flame_power=max(0.3, 0.9 - recoil * 0.5),
        flame_style="dim" if f in (5, 6) else "fire",
        frame=f,
        spark_on=(f % 2 == 0),
        cracked=(f >= 6),
        beacon=(f >= 5 and f % 2 == 0),
    )

    # Expanding smoke puffs at impact site
    if f <= 10:
        draw_smoke_puff(cv, 36.0 + t * 5.0, 17.0 - t * 6.0, 2.2 + t * 3.0, light=(f in (5, 6)))
    if f <= 12:
        draw_smoke_puff(cv, 31.0 + t * 2.0, 14.0 - t * 7.0, 1.8 + t * 2.2, light=False)

    # Dissipating comic starburst
    if f <= 7:
        draw_star(cv, 37.0 + t * 4.0, 17.0 - t * 2.0, max(2.0, 11.0 - (f - 4) * 3.0), ch="a" if f == 7 else "y", core="w", rays=5)

    # Broken tumbling satellite careening off top-right
    sat_x = 39.0 + t * 24.0
    sat_y = 16.0 - t * 11.0 + t * t * 16.0
    if -4 <= sat_x <= ART_W + 6:
        draw_satellite(cv, sat_x, sat_y, angle_deg=35.0 + (f - 4) * 38.0, broken=True, frame=f, scale=0.88)

    # Loose spinning solar shard & fiery sparks
    sh_x = 37.0 - t * 14.0
    sh_y = 14.0 - t * 12.0 + t * t * 22.0
    draw_line(cv, sh_x - 2, sh_y - 1, sh_x + 2, sh_y + 1, "t", thick=2)
    put(cv, sh_x, sh_y, "T")
    for k in range(6):
        ang = k * 1.05 + 0.3
        dist = 5.0 + t * 18.0
        put(cv, 37.0 + math.cos(ang) * dist, 18.0 + math.sin(ang) * dist, "y" if k % 2 == 0 else "r")


def _render_crash(cv: list[list[str]], f: int) -> None:
    """16-frame timeout crash: sputter -> nose-dive -> crater impact -> smoking wreck."""
    if f < 3:
        # Engine sputters out
        cx, cy = 29.0 + f * 0.6, 16.0 + f * 1.5
        draw_smoke_puff(cv, cx + 8, cy + 5, 2.0 + f * 0.8, light=(f == 0))
        draw_ufo(
            cv,
            cx,
            cy,
            angle_deg=-30.0 - f * 9.0,
            flame_power=0.35 if f == 0 else 0.0,
            flame_style="dim" if f == 0 else "off",
            frame=f,
            beacon=True,
            spark_on=(f == 0),
        )
        return

    if f < 8:
        # Steep nose-down plummet with thick smoke trail + embers
        p = (f - 3) / 4.0  # 0.0 .. 1.0
        cx = 29.0 + p * 7.0
        cy = 18.0 + p * 20.0
        draw_crater_ground(cv, y_base=42)
        for s in range(4):
            sp = max(0.0, p - s * 0.14)
            sx = 29.0 + sp * 7.0 + (2 if s % 2 else -2)
            sy = 14.0 + sp * 18.0 - s * 4.5
            draw_smoke_puff(cv, sx, sy, 2.4 + s * 0.6, light=(s == 0))
        draw_ufo(
            cv,
            cx,
            cy,
            angle_deg=-52.0 - p * 16.0,
            flame_power=0.55 if f % 2 == 0 else 0.0,
            flame_style="fire",
            frame=f,
            beacon=(f % 2 == 0),
            spark_on=False,
        )
        return

    # Ground impact & aftermath!
    shake_x = (2 if f % 2 == 0 else -2) if f <= 10 else 0
    shake_y = (-1 if f == 8 else 1) if f <= 9 else 0
    draw_crater_ground(cv, y_base=41 + shake_y)

    if f == 8:
        draw_ufo(cv, 35.0 + shake_x, 38.0 + shake_y, angle_deg=18.0, flame_style="off", frame=f, flash_white=True, scale=0.95)
        draw_circle(cv, 35.0, 36.0, 12.0, "a", outline="w")
        draw_circle(cv, 35.0, 36.0, 7.5, "y")
        draw_star(cv, 35.0, 34.0, 18.0, ch="w", core="x", rays=6)
        return

    if f <= 11:
        t = (f - 8) / 3.0
        draw_ufo(cv, 34.0 + shake_x, 38.0 + shake_y, angle_deg=20.0, flame_style="off", frame=f, beacon=True, cracked=True, scale=0.92)
        # Cohesive billowing smoke + spiky comic fireball plume
        draw_cloud_cluster(
            cv,
            [
                (25.0 - t * 3, 33.0 - t * 7, 4.0 + t * 1.5),
                (43.0 + t * 3, 33.0 - t * 7, 4.0 + t * 1.5),
                (34.0, 29.0 - t * 10, 6.5 - t * 1.0),
            ],
            fill="K", hi="k", outline="o",
        )
        draw_cloud_cluster(
            cv,
            [
                (34.0, 31.0 - t * 10, max(3.5, 8.2 - t * 2.2)),
                (29.0, 33.0 - t * 9, max(2.5, 5.2 - t * 1.6)),
                (39.0, 33.0 - t * 9, max(2.5, 5.2 - t * 1.6)),
            ],
            fill="a" if f == 9 else "r", hi="", outline="o",
        )
        draw_cloud_cluster(
            cv,
            [
                (34.0, 31.0 - t * 10, max(2.0, 5.0 - t * 1.6)),
                (31.5, 32.5 - t * 9.5, max(1.5, 3.0 - t * 1.0)),
                (36.5, 32.5 - t * 9.5, max(1.5, 3.0 - t * 1.0)),
            ],
            fill="y", hi="w", outline="",
        )
        for k in range(5):
            ang = math.radians(200 + k * 34)
            dist = 9.0 + t * 15.0
            put(cv, 34.0 + math.cos(ang) * dist, 36.0 + math.sin(ang) * dist, "f" if k % 2 == 0 else "y")
        return

    # Settled tilted smoking wreck (f=12..15)
    _render_wreck(cv, f - 12, show_ground=False)


def _render_wreck(cv: list[list[str]], f: int, *, show_ground: bool = True) -> None:
    """8-frame looping aftermath: crashed saucer smoking in crater with SOS beacon."""
    if show_ground:
        draw_crater_ground(cv, y_base=41)
    # Cohesive billowing smoke plume rising upward
    blobs = []
    for i in range(4):
        prog = ((f + i * 2) % 8) / 8.0
        sx = 31.0 + math.sin(prog * 5.0 + i) * 3.8 + prog * 3.5
        sy = 30.0 - prog * 23.0
        blobs.append((sx, sy, 2.2 + prog * 2.6))
    draw_cloud_cluster(cv, blobs, fill="K", hi="k", outline="o")

    draw_ufo(
        cv,
        34.0,
        37.5,
        angle_deg=20.0,
        flame_style="off",
        frame=f,
        spark_on=False,
        beacon=(f % 4 in (0, 1)),
        cracked=True,
        scale=0.92,
    )
    if f % 3 == 0:
        put(cv, 28, 32, "y")
        put(cv, 29, 31, "a")
    elif f % 3 == 1:
        put(cv, 30, 31, "a")
        put(cv, 38, 33, "y")


def _render_ac(cv: list[list[str]], f: int) -> None:
    """14-frame triumphant emerald warp celebration."""
    t = 2 * math.pi * f / 14.0
    bob_y = -4.0 + math.sin(t * 2) * 3.0
    # Expanding emerald victory ring
    ring_r = 8.0 + ((f * 2.6) % 22.0)
    if ring_r < 26.0:
        for deg in range(0, 360, 15):
            ang = math.radians(deg)
            put(cv, 32.0 + math.cos(ang) * ring_r, 22.0 + bob_y + math.sin(ang) * ring_r * 0.65, "g" if deg % 30 == 0 else "y")
    # Twinkling confetti stars
    _draw_floating_sparkles(cv, f, "g")
    for k, (sx, sy, col) in enumerate(((10, 18, "g"), (54, 15, "y"), (18, 6, "B"), (48, 36, "g"), (16, 38, "y"))):
        if (f + k) % 3 != 2:
            draw_star(cv, sx, sy + (f % 3), 2.2, ch=col, core="w", rays=4)
    draw_ufo(
        cv,
        32.0,
        21.0 + bob_y,
        angle_deg=-10.0 + math.sin(t) * 6.0,
        flame_power=1.55,
        flame_style="ac",
        frame=f,
        spark_on=True,
    )


def _render_loss(cv: list[list[str]], f: int) -> None:
    """10-frame sad sputtering retreat with cool blue drizzle (gave up)."""
    t = 2 * math.pi * f / 10.0
    # Gentle falling blue raindrops
    for i in range(6):
        rx = 10 + i * 9
        ry = (f * 5 + i * 11) % (ART_H - 4)
        draw_line(cv, rx, ry, rx, ry + 2, "b")
    draw_smoke_puff(cv, 39.0 + math.sin(t) * 2, 16.0 - (f % 4) * 2.5, 2.2, light=False)
    draw_ufo(
        cv,
        31.0,
        25.0 + math.sin(t) * 2.0,
        angle_deg=-14.0 + math.sin(t) * 3.0,
        flame_power=0.45,
        flame_style="dim",
        frame=f,
        spark_on=False,
        beacon=(f % 4 == 0),
    )


def build_frame_grid(frame_idx: int, mood: str = "idle") -> list[list[Pixel]]:
    """Return a 64x48 RGB grid where None represents a transparent pixel."""
    state = resolve_state(mood)
    n_frames = STATE_SPECS[state][0]
    f = frame_idx % n_frames
    cv = new_canvas()

    if state == "idle":
        _render_idle(cv, f)
    elif state.startswith("cruise_"):
        _render_cruise(cv, f, int(state.split("_")[1]))
    elif state == "hit":
        _render_hit(cv, f)
    elif state == "crash":
        _render_crash(cv, f)
    elif state == "wreck":
        _render_wreck(cv, f)
    elif state == "ac":
        _render_ac(cv, f)
    else:
        _render_loss(cv, f)

    return [[None if ch == "." else PALETTE[ch] for ch in row] for row in cv]


def _fit_grid(grid: list[list[Pixel]], target_w: int, target_h: int) -> list[list[Pixel]]:
    """Scale preserving 4:3 aspect ratio, centered on transparent canvas."""
    scale = min(target_w / ART_W, target_h / ART_H)
    w, h = max(1, int(round(ART_W * scale))), max(1, int(round(ART_H * scale)))
    left, top = (target_w - w) // 2, (target_h - h) // 2
    out: list[list[Pixel]] = [[None] * target_w for _ in range(target_h)]
    for y in range(h):
        sy = min(ART_H - 1, y * ART_H // h)
        for x in range(w):
            out[top + y][left + x] = grid[sy][min(ART_W - 1, x * ART_W // w)]
    return out


def render_halfblock_art(
    width: int,
    height: int,
    tick: int,
    *,
    mood: str = "idle",
    theme: Theme | None = None,
    color_enabled: bool = True,
) -> list[str]:
    """Render transparent-background animated UFO pixel art using Unicode half-blocks."""
    if width <= 0 or height <= 0:
        return []
    state = resolve_state(mood)
    n_frames, delay_ms, loop = STATE_SPECS[state]
    # Advance faster for accelerating cruise tiers
    speed_div = 1 if delay_ms <= 85 else 2
    frame_i = (tick // speed_div) % n_frames if loop else min(n_frames - 1, tick)

    if theme and theme.is_ansi:
        color_enabled = False
    if not color_enabled:
        chars = ".:-=+*#%@"
        grid = _fit_grid(build_frame_grid(frame_i, state), width, height * 2)[::2]
        lines = []
        for row in grid:
            s = "".join(
                " " if px is None else chars[min(len(chars) - 1, sum(px) * len(chars) // 766)]
                for px in row
            )
            lines.append(fg(s, theme.accent if theme else "", enabled=bool(theme), is_ansi=bool(theme and theme.is_ansi)))
        return lines

    grid = _fit_grid(build_frame_grid(frame_i, state), width, height * 2)
    lines: list[str] = []
    for y in range(0, height * 2, 2):
        parts: list[str] = []
        for top, bot in zip(grid[y], grid[y + 1]):
            if top is None and bot is None:
                parts.append(" ")
            elif bot is None:
                parts.append(f"\x1b[38;2;{top[0]};{top[1]};{top[2]}m▀\x1b[0m")
            elif top is None:
                parts.append(f"\x1b[38;2;{bot[0]};{bot[1]};{bot[2]}m▄\x1b[0m")
            else:
                parts.append(
                    f"\x1b[38;2;{top[0]};{top[1]};{top[2]};48;2;{bot[0]};{bot[1]};{bot[2]}m▀\x1b[0m"
                )
        lines.append("".join(parts))
    return lines


def ensure_builtin_gif(cache_dir: Path, mood: str = "idle", scale: int = 4) -> Path | None:
    """Create (or reuse) a transparent-background animated UFO pixel-art GIF for Kitty."""
    try:
        from PIL import Image
    except ImportError:
        return None

    state = resolve_state(mood)
    n_frames, delay_ms, _ = STATE_SPECS[state]
    out_dir = cache_dir / "art"
    out_dir.mkdir(parents=True, exist_ok=True)
    gif_path = out_dir / f"ufo_{state}_v2.gif"
    if gif_path.is_file() and gif_path.stat().st_size > 0:
        return gif_path

    # Clean up older cached sprites once
    for old in list(out_dir.glob("coder_cat_*.gif")) + list(out_dir.glob(f"ufo_{state}_v1.gif")):
        try:
            old.unlink(missing_ok=True)
        except OSError:
            pass

    color_order = sorted(set(PALETTE.values()))
    color_to_idx = {rgb: i + 1 for i, rgb in enumerate(color_order)}
    flat_palette: list[int] = [0, 0, 0]
    for rgb in color_order:
        flat_palette.extend(rgb)
    flat_palette.extend([0] * (768 - len(flat_palette)))

    frames = []
    for i in range(n_frames):
        grid = build_frame_grid(i, state)
        img = Image.new("P", (ART_W, ART_H))
        img.putpalette(flat_palette)
        img.putdata([0 if px is None else color_to_idx[px] for row in grid for px in row])
        resized = img.resize((ART_W * scale, ART_H * scale), Image.Resampling.NEAREST)
        resized.info["transparency"] = 0
        frames.append(resized)

    frames[0].save(
        gif_path,
        save_all=True,
        append_images=frames[1:],
        duration=delay_ms,
        loop=0,
        transparency=0,
        disposal=2,
        optimize=False,
    )
    return gif_path

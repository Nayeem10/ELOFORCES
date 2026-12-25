"""Dynamic UFO pixel-art animation engine (transparent Kitty GIFs + half-block fallback)."""

from __future__ import annotations

from functools import lru_cache
import math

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


def resolve_state(mood: str) -> str:
    return mood if mood in STATE_SPECS else "idle"


def cruise_state_for_progress(progress: float) -> str:
    """Map duel elapsed ratio (0.0 .. 1.0+) to an accelerating cruise tier."""
    if progress < 0.35:
        return "cruise_0"
    if progress < 0.65:
        return "cruise_1"
    if progress < 0.85:
        return "cruise_2"
    return "cruise_3"


def _draw_speed_lines(
    cv: list[list[str]],
    progress: float,
    count: int,
    color: str = "B",
    length: int = 8,
    cycles: int = 1,
) -> None:
    """Draw seamless diagonal streaking speed lines moving down-right (UFO flies up-left)."""
    seeds = (
        (0, 2), (34, 0), (6, 26), (44, 14), (18, 0),
        (46, 28), (2, 14), (26, 32), (12, 6), (38, 20),
    )
    span_x, span_y = 26.0, 18.0
    for idx in range(min(count, len(seeds))):
        bx, by = seeds[idx]
        # Integer cycle multiplier guarantees exact match at loop boundary (0.0 == 1.0).
        phase = (progress * (cycles + (idx % 2)) + idx * 0.27) % 1.0
        travel = phase - 0.35
        x0 = bx + travel * span_x
        y0 = by + travel * span_y
        draw_line(cv, x0, y0, x0 + length * 0.82, y0 + length * 0.48, color if idx % 2 == 0 else "w")


def _draw_floating_sparkles(cv: list[list[str]], frame: int, n_frames: int, color: str = "y") -> None:
    spots = ((10, 9), (53, 11), (12, 37), (52, 35), (26, 5))
    n = max(1, n_frames)
    for i, (sx, sy) in enumerate(spots):
        phase = (frame + (i * n) // len(spots)) % n
        if phase == 0:
            put(cv, sx, sy, "w")
            put(cv, sx - 1, sy, color)
            put(cv, sx + 1, sy, color)
            put(cv, sx, sy - 1, color)
            put(cv, sx, sy + 1, color)
        elif phase == 1:
            put(cv, sx, sy, "w")
        elif phase == 2:
            put(cv, sx, sy, color)


def _render_idle(cv: list[list[str]], f: int) -> None:
    n_frames = STATE_SPECS["idle"][0]
    t = 2 * math.pi * f / n_frames
    bob_y = math.sin(t) * 2.8
    sway_x = math.cos(t) * 1.1
    tilt = -25.0 + math.sin(t) * 3.5
    flicker = 1.0 + 0.10 * math.sin(t * 4)
    _draw_floating_sparkles(cv, f, n_frames, "y")
    draw_ufo(
        cv,
        30.5 + sway_x,
        22.0 + bob_y,
        angle_deg=tilt,
        flame_power=0.88 + 0.14 * math.sin(t * 2),
        flame_style="fire",
        frame=f,
        spark_on=(f % 8 not in (6, 7)),
        flicker=flicker,
    )


def _render_cruise(cv: list[list[str]], f: int, tier: int) -> None:
    n_frames = STATE_SPECS[f"cruise_{tier}"][0]
    prog = f / n_frames
    t = 2 * math.pi * prog
    # Progressive acceleration visual profile:
    # pitch steepens, flame roars hotter/longer, denser speed streaks, subtle vibration
    pitches = (-28.0, -32.0, -37.0, -42.0)
    powers = (1.05, 1.35, 1.65, 1.88)
    styles = ("fire", "fire", "overdrive", "overdrive")
    line_counts = (3, 5, 7, 10)
    line_lens = (6, 9, 13, 16)
    line_cols = ("b", "B", "y", "r")
    line_cycles = (1, 1, 2, 2)

    _draw_speed_lines(cv, prog, line_counts[tier], color=line_cols[tier], length=line_lens[tier], cycles=line_cycles[tier])

    # Slight forward lean + bob; overdrive adds tight turbulence jitter
    dx = (-1.5 - tier * 0.9) + math.sin(t) * (1.2 if tier < 2 else 0.7)
    dy = (-0.8 - tier * 0.8) + math.cos(t * 2) * (1.6 if tier < 2 else 0.8)
    if tier >= 2:
        dx += 0.9 if f % 2 == 0 else -0.9
    if tier == 3:
        dy += 0.8 if f % 2 == 0 else -0.8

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

    # Trailing plasma ember droplets (integer cycles -> seamless loop)
    ember_n = tier + 2
    for k in range(ember_n):
        et = (prog * (1 + (tier >= 2)) + k / ember_n) % 1.0
        ex = cx + 11.0 + et * (16.0 + tier * 4.5)
        ey = cy + 9.0 + et * (10.5 + tier * 2.5) + math.sin(k * 2.1 + t * 2) * 2.0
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
        flicker=1.0 + 0.10 * math.sin(t * (2 if tier < 2 else 3)),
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
        # Engine sputters out as crater comes into view below
        cx, cy = 29.0 + f * 0.6, 16.0 + f * 1.5
        draw_crater_ground(cv, y_base=46 - f)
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
        cy = 18.0 + p * 16.5
        draw_crater_ground(cv, y_base=42)
        for s in range(4):
            sp = max(0.0, p - s * 0.14)
            sx = 29.0 + sp * 7.0 + (2 if s % 2 else -2)
            sy = 14.0 + sp * 16.0 - s * 4.5
            draw_smoke_puff(cv, sx, sy, 2.4 + s * 0.6, light=(s == 0))
        draw_ufo(
            cv,
            cx,
            cy,
            angle_deg=-52.0 - p * 14.0,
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
    if f % 4 == 0:
        put(cv, 28, 32, "y")
        put(cv, 29, 31, "a")
    elif f % 4 == 2:
        put(cv, 30, 31, "a")
        put(cv, 38, 33, "y")


def _render_ac(cv: list[list[str]], f: int) -> None:
    """14-frame triumphant emerald warp celebration."""
    n_frames = STATE_SPECS["ac"][0]
    prog = f / n_frames
    t = 2 * math.pi * prog
    bob_y = -4.0 + math.sin(t * 2) * 3.0
    # Continuous expanding emerald victory ring (seamless loop)
    ring_r = 8.0 + prog * 18.0
    for deg in range(0, 360, 15):
        ang = math.radians(deg)
        put(cv, 32.0 + math.cos(ang) * ring_r, 22.0 + bob_y + math.sin(ang) * ring_r * 0.65, "g" if deg % 30 == 0 else "y")
    # Twinkling confetti stars
    _draw_floating_sparkles(cv, f, n_frames, "g")
    for k, (sx, sy, col) in enumerate(((10, 18, "g"), (54, 15, "y"), (18, 6, "B"), (48, 36, "g"), (16, 38, "y"))):
        if (f + k) % 2 == 0:
            draw_star(cv, sx, sy + math.sin(t + k) * 1.2, 2.2, ch=col, core="w", rays=4)
    draw_ufo(
        cv,
        32.0,
        21.0 + bob_y,
        angle_deg=-10.0 + math.sin(t) * 6.0,
        flame_power=1.50,
        flame_style="ac",
        frame=f,
        spark_on=True,
        flicker=1.0 + 0.10 * math.sin(t * 3),
    )


def _render_loss(cv: list[list[str]], f: int) -> None:
    """10-frame sad sputtering retreat with cool blue drizzle (gave up)."""
    n_frames = STATE_SPECS["loss"][0]
    prog = f / n_frames
    t = 2 * math.pi * prog
    # Seamless falling blue raindrops
    for i in range(6):
        rx = 10 + i * 9
        ry = ((prog + i * 0.19) % 1.0) * (ART_H - 4)
        draw_line(cv, rx, ry, rx, ry + 2, "b")
    draw_smoke_puff(cv, 39.0 + math.sin(t) * 2, 16.0 - prog * 9.0, 2.2, light=False)
    draw_ufo(
        cv,
        31.0,
        25.0 + math.sin(t) * 2.0,
        angle_deg=-14.0 + math.sin(t) * 3.0,
        flame_power=0.45,
        flame_style="dim",
        frame=f,
        spark_on=False,
        beacon=(f % 5 == 0),
        flicker=1.0 + 0.08 * math.sin(t * 2),
    )


@lru_cache(maxsize=128)
def _render_char_rows(state: str, frame_i: int) -> tuple[str, ...]:
    """Cached raw 64x48 palette-char rows for a single (state, frame) pair."""
    cv = new_canvas()
    if state == "idle":
        _render_idle(cv, frame_i)
    elif state.startswith("cruise_"):
        _render_cruise(cv, frame_i, int(state.split("_")[1]))
    elif state == "hit":
        _render_hit(cv, frame_i)
    elif state == "crash":
        _render_crash(cv, frame_i)
    elif state == "wreck":
        _render_wreck(cv, frame_i)
    elif state == "ac":
        _render_ac(cv, frame_i)
    else:
        _render_loss(cv, frame_i)
    return tuple("".join(row) for row in cv)


def _fit_rows(rows: tuple[str, ...], target_w: int, target_h: int) -> list[list[str]]:
    """Scale palette-char rows preserving 4:3 aspect ratio, centered on '.' canvas."""
    scale = min(target_w / ART_W, target_h / ART_H)
    w, h = max(1, int(round(ART_W * scale))), max(1, int(round(ART_H * scale)))
    left, top = (target_w - w) // 2, (target_h - h) // 2
    x_map = [min(ART_W - 1, x * ART_W // w) for x in range(w)]
    out: list[list[str]] = [["."] * target_w for _ in range(target_h)]
    for y in range(h):
        src_row = rows[min(ART_H - 1, y * ART_H // h)]
        dst_row = out[top + y]
        for x, sx in enumerate(x_map):
            dst_row[left + x] = src_row[sx]
    return out


@lru_cache(maxsize=64)
def _render_halfblock_cached(
    state: str,
    frame_i: int,
    width: int,
    height: int,
    theme_name: str,
    theme_accent: str,
    theme_is_ansi: bool,
    color_enabled: bool,
) -> tuple[str, ...]:
    src = _render_char_rows(state, frame_i)
    if not color_enabled:
        chars = ".:-=+*#%@"
        grid = _fit_rows(src, width, height * 2)[::2]
        lines = []
        for row in grid:
            s = "".join(
                " " if ch == "." else chars[min(len(chars) - 1, sum(PALETTE[ch]) * len(chars) // 766)]
                for ch in row
            )
            lines.append(fg(s, theme_accent, enabled=bool(theme_name), is_ansi=theme_is_ansi))
        return tuple(lines)

    grid = _fit_rows(src, width, height * 2)
    lines_c: list[str] = []
    for y in range(0, height * 2, 2):
        top_row = grid[y]
        bot_row = grid[y + 1]
        parts: list[str] = []
        # Track active SGR state to emit escape sequences only when colors change.
        cur_fg = ""
        cur_bg = ""
        for top_c, bot_c in zip(top_row, bot_row):
            if top_c == "." and bot_c == ".":
                if cur_fg or cur_bg:
                    parts.append("\x1b[0m")
                    cur_fg = cur_bg = ""
                parts.append(" ")
            elif bot_c == ".":
                if cur_fg != top_c or cur_bg:
                    if cur_bg:
                        parts.append("\x1b[0m")
                        cur_bg = ""
                    r, g, b = PALETTE[top_c]
                    parts.append(f"\x1b[38;2;{r};{g};{b}m")
                    cur_fg = top_c
                parts.append("▀")
            elif top_c == ".":
                if cur_fg != bot_c or cur_bg:
                    if cur_bg:
                        parts.append("\x1b[0m")
                        cur_bg = ""
                    r, g, b = PALETTE[bot_c]
                    parts.append(f"\x1b[38;2;{r};{g};{b}m")
                    cur_fg = bot_c
                parts.append("▄")
            else:
                if cur_fg != top_c or cur_bg != bot_c:
                    codes: list[str] = []
                    if cur_fg != top_c:
                        r, g, b = PALETTE[top_c]
                        codes.append(f"38;2;{r};{g};{b}")
                    if cur_bg != bot_c:
                        r, g, b = PALETTE[bot_c]
                        codes.append(f"48;2;{r};{g};{b}")
                    parts.append(f"\x1b[{';'.join(codes)}m")
                    cur_fg, cur_bg = top_c, bot_c
                parts.append("▀")
        if cur_fg or cur_bg:
            parts.append("\x1b[0m")
        lines_c.append("".join(parts))
    return tuple(lines_c)


def frame_index_for_mood(mood: str, tick: int, *, elapsed_sec: float | None = None) -> int:
    """Resolve the active frame index using elapsed seconds (preferred) or tick count."""
    state = resolve_state(mood)
    n_frames, delay_ms, loop = STATE_SPECS[state]
    if elapsed_sec is not None:
        raw_i = max(0, int((elapsed_sec * 1000.0) // max(1, delay_ms)))
        return raw_i % n_frames if loop else min(n_frames - 1, raw_i)
    speed_div = 1 if delay_ms <= 85 else 2
    return (tick // speed_div) % n_frames if loop else min(n_frames - 1, tick)


def render_halfblock_art(
    width: int,
    height: int,
    tick: int,
    *,
    mood: str = "idle",
    elapsed_sec: float | None = None,
    theme: Theme | None = None,
    color_enabled: bool = True,
) -> list[str]:
    """Render transparent-background animated UFO pixel art using Unicode half-blocks."""
    if width <= 0 or height <= 0:
        return []
    state = resolve_state(mood)
    frame_i = frame_index_for_mood(state, tick, elapsed_sec=elapsed_sec)
    if theme and theme.is_ansi:
        color_enabled = False
    return list(
        _render_halfblock_cached(
            state,
            frame_i,
            width,
            height,
            theme.name if theme else "",
            theme.accent if theme else "",
            bool(theme and theme.is_ansi),
            color_enabled,
        )
    )


def build_encoded_media(mood: str = "idle", scale: int = 4):
    """Build Kitty EncodedMedia directly in memory without disk GIF round-trips."""
    import base64
    import io

    from .kitty_gif import EncodedFrame, EncodedMedia

    try:
        from PIL import Image
    except ImportError:
        return None

    state = resolve_state(mood)
    n_frames, delay_ms, _ = STATE_SPECS[state]
    out_w, out_h = ART_W * scale, ART_H * scale
    rgba_lut = {".": (0, 0, 0, 0), **{k: (r, g, b, 255) for k, (r, g, b) in PALETTE.items()}}
    frames: list[EncodedFrame] = []
    for i in range(n_frames):
        rows = _render_char_rows(state, i)
        img = Image.new("RGBA", (ART_W, ART_H))
        img.putdata([rgba_lut[ch] for row in rows for ch in row])
        if scale != 1:
            img = img.resize((out_w, out_h), Image.Resampling.NEAREST)
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=False)
        frames.append(EncodedFrame(png_b64=base64.b64encode(buf.getvalue()), delay_ms=delay_ms))
    return EncodedMedia(width=out_w, height=out_h, frames=frames)

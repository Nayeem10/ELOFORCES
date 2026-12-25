"""Low-level raster primitives and comic pixel-art sprites (UFO, satellite, FX)."""

from __future__ import annotations

import math

ART_W, ART_H = 64, 48  # 4:3 transparent canvas

# Palette indices (stored as single chars in canvas; '.' is transparent).
PALETTE: dict[str, tuple[int, int, int]] = {
    "o": (20, 22, 34),     # comic ink outline
    "w": (245, 248, 255),  # pure highlight / glint
    "d": (116, 120, 152),  # dome base slate
    "D": (78, 82, 112),    # dome shadow
    "m": (166, 202, 194),  # mint-silver rim flange
    "M": (214, 236, 228),  # rim flange bright highlight
    "n": (112, 144, 138),  # rim flange shade
    "h": (122, 126, 160),  # hull belly slate-lavender
    "H": (88, 92, 124),    # hull belly shade
    "s": (42, 44, 64),     # hull speckles / rivets
    "b": (156, 212, 255),  # ice-blue radial stripe
    "B": (216, 242, 255),  # ice-blue stripe bright core
    "f": (152, 158, 184),  # conical fin lit
    "F": (84, 88, 116),    # conical fin dark
    "p": (64, 22, 110),    # nozzle deep indigo-violet
    "v": (222, 36, 140),   # nozzle magenta-pink ring
    "V": (255, 92, 180),   # nozzle hot pink inner rim
    "r": (235, 58, 48),    # flame crimson tip / SOS beacon
    "a": (255, 136, 28),   # flame orange
    "y": (255, 230, 78),   # flame yellow / comic spark
    "g": (142, 232, 168),  # AC emerald plasma
    "G": (68, 178, 120),   # AC deep green plasma
    "k": (110, 116, 134),  # smoke light grey
    "K": (64, 68, 86),     # smoke dark grey
    "u": (238, 186, 64),   # satellite gold foil
    "U": (176, 120, 32),   # satellite gold shade
    "t": (64, 118, 216),   # satellite solar panel blue
    "T": (124, 176, 248),  # satellite solar cell grid
    "e": (108, 92, 92),    # crater ground top
    "E": (68, 56, 62),     # crater ground dark
    "c": (188, 150, 126),  # crater rim highlight
    "x": (255, 255, 255),  # pure white hit-flash
}

# Deterministic speckle offsets on the UFO underside (relative to center, unrotated).
_SPECKLES = (
    (-14, 1), (-11, 3), (-6, 5), (-13, -1), (12, -1), (15, 1), (9, 4),
    (-9, 4), (7, 5), (13, 3), (-4, 6), (4, 6), (-15, 2), (16, 2),
    (-7, 1), (8, 0), (-11, 1), (11, 2),
)


def new_canvas() -> list[list[str]]:
    return [["."] * ART_W for _ in range(ART_H)]


def put(cv: list[list[str]], x: float, y: float, ch: str) -> None:
    ix, iy = int(round(x)), int(round(y))
    if 0 <= ix < ART_W and 0 <= iy < ART_H and ch != ".":
        cv[iy][ix] = ch


def draw_line(cv: list[list[str]], x0: float, y0: float, x1: float, y1: float, ch: str, thick: int = 1) -> None:
    steps = max(1, int(max(abs(x1 - x0), abs(y1 - y0)) * 2.0))
    r = (thick - 1) // 2
    for i in range(steps + 1):
        t = i / steps
        x = x0 + (x1 - x0) * t
        y = y0 + (y1 - y0) * t
        if thick <= 1:
            put(cv, x, y, ch)
        else:
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    put(cv, x + dx, y + dy, ch)


def draw_circle(cv: list[list[str]], cx: float, cy: float, radius: float, ch: str, outline: str = "") -> None:
    r = max(0.5, radius)
    lim = int(math.ceil(r + 1.5))
    r_out = r + 0.9
    for y in range(max(0, int(cy - lim)), min(ART_H, int(cy + lim + 1))):
        for x in range(max(0, int(cx - lim)), min(ART_W, int(cx + lim + 1))):
            dist = math.hypot(x - cx, y - cy)
            if outline and r < dist <= r_out:
                cv[y][x] = outline
            elif dist <= r:
                cv[y][x] = ch


def draw_star(cv: list[list[str]], cx: float, cy: float, radius: float, ch: str = "y", core: str = "w", rays: int = 4) -> None:
    for k in range(rays * 2):
        ang = k * math.pi / rays + 0.25
        length = radius if k % 2 == 0 else max(1.0, radius * 0.42)
        draw_line(cv, cx, cy, cx + math.cos(ang) * length, cy + math.sin(ang) * length, ch)
    if core:
        draw_circle(cv, cx, cy, max(0.8, radius * 0.2), core)


def draw_cloud_cluster(
    cv: list[list[str]],
    blobs: list[tuple[float, float, float]],
    fill: str,
    hi: str = "",
    outline: str = "o",
) -> None:
    """Draw a cohesive multi-blob cloud/smoke/fireball with ONE clean outer outline."""
    if not blobs:
        return
    min_x = max(0, int(math.floor(min(bx - br - 2 for bx, _, br in blobs))))
    max_x = min(ART_W - 1, int(math.ceil(max(bx + br + 2 for bx, _, br in blobs))))
    min_y = max(0, int(math.floor(min(by - br - 2 for _, by, br in blobs))))
    max_y = min(ART_H - 1, int(math.ceil(max(by + br + 2 for _, by, br in blobs))))

    mask = [[False] * (max_x - min_x + 1) for _ in range(max_y - min_y + 1)]
    for y in range(min_y, max_y + 1):
        for x in range(min_x, max_x + 1):
            for bx, by, br in blobs:
                if (x - bx) ** 2 + (y - by) ** 2 <= br * br:
                    mask[y - min_y][x - min_x] = True
                    break

    h_m = len(mask)
    w_m = len(mask[0])
    for ry in range(h_m):
        for rx in range(w_m):
            x, y = min_x + rx, min_y + ry
            if mask[ry][rx]:
                cv[y][x] = fill
            elif outline:
                if (
                    (ry > 0 and mask[ry - 1][rx])
                    or (ry + 1 < h_m and mask[ry + 1][rx])
                    or (rx > 0 and mask[ry][rx - 1])
                    or (rx + 1 < w_m and mask[ry][rx + 1])
                ):
                    cv[y][x] = outline

    if hi:
        for bx, by, br in blobs:
            if br >= 2.2:
                put(cv, bx - br * 0.35, by - br * 0.35, hi)
                put(cv, bx - br * 0.1, by - br * 0.48, hi)


def draw_smoke_puff(cv: list[list[str]], cx: float, cy: float, radius: float, *, light: bool = False) -> None:
    blobs = [
        (cx, cy, radius),
        (cx - radius * 0.55, cy + radius * 0.25, radius * 0.65),
        (cx + radius * 0.55, cy + radius * 0.18, radius * 0.62),
    ]
    draw_cloud_cluster(cv, blobs, fill="k" if light else "K", hi="w" if light else "k", outline="o")


def _rot(lx: float, ly: float, cos_a: float, sin_a: float) -> tuple[float, float]:
    return lx * cos_a - ly * sin_a, lx * sin_a + ly * cos_a


def _draw_poly_rot(
    cv: list[list[str]],
    cx: float,
    cy: float,
    cos_a: float,
    sin_a: float,
    pts: list[tuple[float, float]],
    fill: str,
    outline: str = "o",
) -> None:
    world = [(cx + _rot(px, py, cos_a, sin_a)[0], cy + _rot(px, py, cos_a, sin_a)[1]) for px, py in pts]
    xs = [p[0] for p in world]
    ys = [p[1] for p in world]
    min_x, max_x = max(0, int(math.floor(min(xs)))), min(ART_W - 1, int(math.ceil(max(xs))))
    min_y, max_y = max(0, int(math.floor(min(ys)))), min(ART_H - 1, int(math.ceil(max(ys))))
    n = len(world)
    for y in range(min_y, max_y + 1):
        for x in range(min_x, max_x + 1):
            inside = False
            j = n - 1
            for i in range(n):
                xi, yi = world[i]
                xj, yj = world[j]
                if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-6) + xi):
                    inside = not inside
                j = i
            if inside:
                cv[y][x] = fill
    if outline:
        for i in range(n):
            p0, p1 = world[i], world[(i + 1) % n]
            draw_line(cv, p0[0], p0[1], p1[0], p1[1], outline)


def _draw_ellipse_inverse(
    cv: list[list[str]],
    cx: float,
    cy: float,
    cos_a: float,
    sin_a: float,
    rx: float,
    ry: float,
    offset_y: float,
    shader,
) -> None:
    """Inverse-mapped rotated ellipse: ZERO pinhole gaps, crisp comic outlines."""
    # Bound tightly around the actual rotated ellipse center instead of (cx, cy).
    scale_out = 1.12  # sqrt(1.24)
    erx, ery = rx * scale_out, ry * scale_out
    ecx = cx - offset_y * sin_a
    ecy = cy + offset_y * cos_a
    hx = math.hypot(erx * cos_a, ery * sin_a) + 1.5
    hy = math.hypot(erx * sin_a, ery * cos_a) + 1.5
    min_x, max_x = max(0, int(math.floor(ecx - hx))), min(ART_W - 1, int(math.ceil(ecx + hx)))
    min_y, max_y = max(0, int(math.floor(ecy - hy))), min(ART_H - 1, int(math.ceil(ecy + hy)))
    inv_rx = 1.0 / rx
    inv_ry = 1.0 / ry
    for y in range(min_y, max_y + 1):
        row = cv[y]
        dy = y - cy
        dy_sa = dy * sin_a
        dy_ca = dy * cos_a
        for x in range(min_x, max_x + 1):
            dx = x - cx
            # Inverse rotate into local UFO coordinates
            lx = dx * cos_a + dy_sa
            ly = -dx * sin_a + dy_ca
            ny = (ly - offset_y) * inv_ry
            nx = lx * inv_rx
            d = nx * nx + ny * ny
            if d <= 1.24:
                ch = shader(lx, ly, d)
                if ch:
                    row[x] = ch


def draw_ufo(
    cv: list[list[str]],
    cx: float,
    cy: float,
    angle_deg: float = -26.0,
    *,
    flame_power: float = 1.0,
    flame_style: str = "fire",  # fire | overdrive | ac | dim | off
    frame: int = 0,
    spark_on: bool = True,
    flash_white: bool = False,
    beacon: bool = False,
    cracked: bool = False,
    scale: float = 1.0,
    flicker: float | None = None,
) -> None:
    """Draw the comic saucer UFO faithfully inspired by the reference image."""
    ang = math.radians(angle_deg)
    ca, sa = math.cos(ang), math.sin(ang)
    s = scale

    def tp(lx: float, ly: float) -> tuple[float, float]:
        rx, ry = _rot(lx * s, ly * s, ca, sa)
        return cx + rx, cy + ry

    # 1. Thruster flame shooting cleanly out of the belly nozzle (+y local)
    if flame_style != "off" and flame_power > 0.05:
        flk = (0.90, 1.08, 0.96, 1.15)[frame % 4] if flicker is None else flicker
        flen = 10.5 * flame_power * flk * s
        if flame_style == "ac":
            outer_c, mid_c, core_c, tip_c = "G", "g", "w", "y"
        elif flame_style == "overdrive":
            outer_c, mid_c, core_c, tip_c = "v", "a", "w", "y"
        elif flame_style == "dim":
            outer_c, mid_c, core_c, tip_c = "H", "b", "B", "b"
        else:
            outer_c, mid_c, core_c, tip_c = "r", "a", "y", "r"

        _draw_poly_rot(
            cv, cx, cy, ca, sa,
            [
                (-4.6 * s, 5.2 * s),
                (4.6 * s, 5.2 * s),
                (2.4 * s, 5.2 * s + flen * 0.52),
                (0.0, 5.2 * s + flen * 1.18),
                (-2.4 * s, 5.2 * s + flen * 0.52),
            ],
            "x" if flash_white else outer_c,
            outline="o" if not flash_white else "",
        )
        if not flash_white:
            _draw_poly_rot(
                cv, cx, cy, ca, sa,
                [
                    (-3.1 * s, 5.2 * s),
                    (3.1 * s, 5.2 * s),
                    (0.8 * s, 5.2 * s + flen * 0.68),
                    (-0.8 * s, 5.2 * s + flen * 0.60),
                ],
                mid_c, outline="",
            )
            _draw_poly_rot(
                cv, cx, cy, ca, sa,
                [(-1.8 * s, 5.0 * s), (1.8 * s, 5.0 * s), (0.0, 5.0 * s + flen * 0.44)],
                core_c, outline="",
            )
            tip0 = tp(0.0, 5.2 * s + flen * 0.52)
            tip1 = tp(0.0, 5.2 * s + flen * 1.24)
            draw_line(cv, tip0[0], tip0[1], tip1[0], tip1[1], tip_c)

            if flame_style in ("overdrive", "ac"):
                for k in range(3):
                    off_y = 6.2 * s + flen * (0.45 + 0.28 * ((frame + k) % 3))
                    off_x = (-3.4 + k * 3.4 + (1.0 if frame % 2 else -1.0)) * s
                    px, py = tp(off_x, off_y)
                    put(cv, px, py, "w" if k == 1 else core_c)

    # 2. Iconic domed cockpit clearly rising above the mint flange (inverse-mapped)
    def dome_shader(lx: float, ly: float, d: float) -> str:
        if ly > -3.2 * s:
            return ""
        if flash_white:
            return "x" if d <= 1.0 else ""
        if d > 0.96:
            return "o"
        if lx > 2.2 * s:
            return "D"
        return "d"

    _draw_ellipse_inverse(cv, cx, cy, ca, sa, 9.2 * s, 7.6 * s, -4.2 * s, dome_shader)

    if not flash_white:
        # Curved white highlight glint on left of dome
        gl0 = tp(-5.6 * s, -6.2 * s)
        gl1 = tp(-3.0 * s, -9.2 * s)
        draw_line(cv, gl0[0], gl0[1], gl1[0], gl1[1], "w", thick=2)
        # Yellow porthole dot (or blinking red SOS beacon!)
        bx, by = tp(2.8 * s, -7.8 * s)
        if beacon:
            draw_circle(cv, bx, by, 1.4 * s, "r", outline="o")
            put(cv, bx, by, "y")
        else:
            draw_circle(cv, bx, by, 1.0 * s, "y")
        if cracked:
            c0 = tp(-1.2 * s, -10.5 * s)
            c1 = tp(0.6 * s, -7.5 * s)
            c2 = tp(-0.9 * s, -5.2 * s)
            draw_line(cv, c0[0], c0[1], c1[0], c1[1], "o")
            draw_line(cv, c1[0], c1[1], c2[0], c2[1], "o")

    # 3. Main thick saucer body + mint-silver upper flange rim (inverse-mapped!)
    stripe_color = "g" if flame_style == "ac" else "b"
    stripe_core = "B" if flame_style != "ac" else "w"
    if flame_style in ("overdrive", "ac") and frame % 2 == 0:
        stripe_color, stripe_core = stripe_core, "w"

    def hull_shader(lx: float, ly: float, d: float) -> str:
        if flash_white:
            return "x" if d <= 1.04 else ""
        if d > 0.96:
            return "o"
        # Seam between mint upper flange and slate belly
        seam_y = -2.2 * s + (lx * lx) / (210.0 * s)
        if abs(ly - seam_y) < 0.72 * s:
            return "o"
        if ly < seam_y:
            if ly < seam_y - 2.3 * s and lx < 7.0 * s:
                return "M"
            if ly < seam_y - 1.1 * s:
                return "m"
            return "n"
        # Underside belly: check 4 radial ice-blue glowing stripe panels!
        # Exclude the nozzle region (drawn cleanly right after).
        if -17.5 * s <= lx <= 17.5 * s:
            # Left horizontal panel & right horizontal panel
            if abs(ly - (0.8 * s + 0.08 * abs(lx))) < 1.25 * s and abs(lx) > 8.2 * s:
                return stripe_core if abs(ly - (0.8 * s + 0.08 * abs(lx))) < 0.5 * s else stripe_color
            # Diagonal upper-left & upper-right panels fanning upward toward rim
            for sign in (-1.0, 1.0):
                px = lx * sign
                if 3.2 * s <= px <= 13.8 * s and ly < 4.5 * s:
                    dist_line = abs((ly - 2.2 * s) + (px - 6.0 * s) * 0.52)
                    if dist_line < 1.15 * s:
                        return stripe_core if dist_line < 0.45 * s else stripe_color
        # Belly base shading
        return "H" if (ly > 3.2 * s or lx > 8.5 * s) else "h"

    _draw_ellipse_inverse(cv, cx, cy, ca, sa, 19.6 * s, 8.8 * s, 0.0, hull_shader)

    if not flash_white:
        # Comic speckles / rivets on belly
        for lx, ly in _SPECKLES:
            px, py = tp(lx * s, ly * s)
            ix, iy = int(round(px)), int(round(py))
            if 0 <= ix < ART_W and 0 <= iy < ART_H and cv[iy][ix] in ("h", "H"):
                cv[iy][ix] = "s"

        # Tiny pale yellow side light on left belly
        ylx, yly = tp(-11.2 * s, 3.6 * s)
        draw_circle(cv, ylx, yly, 0.9 * s, "y")

        # 4. Circular open nozzle maw (inverse-mapped: deep indigo + hot magenta teeth!)
        def nozzle_shader(lx: float, ly: float, d: float) -> str:
            if d > 0.96:
                return "o"
            if d > 0.68:
                ang_n = math.atan2(ly - 3.8 * s, lx)
                tooth = (int((ang_n + math.pi) * 6.0) + frame) % 2
                return "V" if tooth == 0 else "v"
            return "G" if flame_style == "ac" else "p"

        _draw_ellipse_inverse(cv, cx, cy, ca, sa, 7.2 * s, 4.1 * s, 3.8 * s, nozzle_shader)

        # Bright flame throat core inside nozzle
        if flame_style != "off" and flame_power > 0.05:
            inner_col = "g" if flame_style == "ac" else ("b" if flame_style == "dim" else "y")
            inner_org = "G" if flame_style == "ac" else ("H" if flame_style == "dim" else "a")

            def throat_shader(lx: float, ly: float, d: float) -> str:
                if d > 1.0:
                    return ""
                return inner_col if d < 0.45 else inner_org

            _draw_ellipse_inverse(cv, cx, cy, ca, sa, 3.6 * s, 2.3 * s, 4.2 * s, throat_shader)

        # 5. Three conical metallic landing fins jutting around underside rim
        fins = [
            [(-10.8 * s, 3.8 * s), (-7.8 * s, 5.2 * s), (-12.8 * s, 10.8 * s)],  # left fin
            [(-1.2 * s, 0.2 * s), (1.4 * s, 0.2 * s), (0.0, 5.0 * s)],           # center fin
            [(10.2 * s, 2.4 * s), (12.2 * s, 4.6 * s), (17.8 * s, 7.6 * s)],     # right fin
        ]
        for idx, fin in enumerate(fins):
            _draw_poly_rot(cv, cx, cy, ca, sa, fin, "f" if idx != 1 else "F", outline="o")
            tip = tp(fin[2][0], fin[2][1])
            base = tp((fin[0][0] + fin[1][0]) * 0.5, (fin[0][1] + fin[1][1]) * 0.5)
            draw_line(cv, base[0], base[1], tip[0], tip[1], "M" if idx == 0 else "f")

    # 6. Signature comic yellow star-spark on left rim edge!
    if spark_on and not flash_white:
        sp_x, sp_y = tp(-19.8 * s, -0.4 * s)
        draw_star(cv, sp_x, sp_y, (3.2 + (frame % 2) * 1.1) * s, ch="y", core="w", rays=4)


def draw_satellite(
    cv: list[list[str]],
    cx: float,
    cy: float,
    angle_deg: float = 20.0,
    *,
    broken: bool = False,
    frame: int = 0,
    scale: float = 1.0,
) -> None:
    """Draw a retro pixel-art satellite with gold foil core, blue solar wings, and dish."""
    ang = math.radians(angle_deg)
    ca, sa = math.cos(ang), math.sin(ang)
    s = scale

    def tp(lx: float, ly: float) -> tuple[float, float]:
        rx, ry = _rot(lx * s, ly * s, ca, sa)
        return cx + rx, cy + ry

    _draw_poly_rot(cv, cx, cy, ca, sa, [(-11 * s, -2.5 * s), (-3.5 * s, -2.5 * s), (-3.5 * s, 2.5 * s), (-11 * s, 2.5 * s)], "t", outline="o")
    if not broken:
        _draw_poly_rot(cv, cx, cy, ca, sa, [(3.5 * s, -2.5 * s), (11 * s, -2.5 * s), (11 * s, 2.5 * s), (3.5 * s, 2.5 * s)], "t", outline="o")
    for wx in (-9, -6, 6, 9):
        if broken and wx > 0:
            continue
        p0, p1 = tp(wx * s, -2.0 * s), tp(wx * s, 2.0 * s)
        draw_line(cv, p0[0], p0[1], p1[0], p1[1], "T")

    _draw_poly_rot(cv, cx, cy, ca, sa, [(-3.0 * s, -3.2 * s), (3.0 * s, -3.2 * s), (3.0 * s, 3.2 * s), (-3.0 * s, 3.2 * s)], "u", outline="o")
    for lx in (-1.0, 1.0):
        p0, p1 = tp(lx * s, -2.6 * s), tp(lx * s, 2.6 * s)
        draw_line(cv, p0[0], p0[1], p1[0], p1[1], "U")

    d0, d1 = tp(0, -3.2 * s), tp(0, -5.8 * s)
    draw_line(cv, d0[0], d0[1], d1[0], d1[1], "o")
    dish_c = tp(0, -6.5 * s)
    draw_circle(cv, dish_c[0], dish_c[1], 1.6 * s, "w", outline="o")
    if frame % 2 == 0:
        put(cv, dish_c[0], dish_c[1] - 1, "r")


def draw_crater_ground(cv: list[list[str]], y_base: int = 41) -> None:
    """Draw a compact foreground-only pixel-art crater mound at the bottom."""
    for x in range(8, 56):
        edge = min(x - 8, 55 - x)
        hill = min(5, edge // 3)
        dist_c = abs(x - 34)
        dip = 2 if dist_c < 7 else (1 if dist_c < 10 else 0)
        top_y = y_base + 5 - hill + dip
        for y in range(top_y, ART_H):
            if y == top_y:
                cv[y][x] = "c" if dist_c < 11 else "e"
            elif y <= top_y + 1:
                cv[y][x] = "e"
            else:
                cv[y][x] = "E"
    for px, py in ((21, y_base + 2), (45, y_base + 2), (24, y_base + 1), (42, y_base + 1)):
        put(cv, px, py, "c")
        put(cv, px + 1, py, "o")

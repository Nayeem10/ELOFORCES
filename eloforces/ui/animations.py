"""Built-in lightweight text and Braille terminal animations."""

from __future__ import annotations


SPINNER_UNICODE = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")
SPINNER_ASCII = ("|", "/", "-", "\\")

HOURGLASS_UNICODE = ("◴", "◷", "◶", "◵")
HOURGLASS_ASCII = ("|", "/", "-", "\\")

RADAR_UNICODE = ("◦", "○", "◎", "●", "◎", "○")
RADAR_ASCII = (".", "o", "O", "o")

CAT_IDLE: tuple[tuple[str, str, str], ...] = (
    (r" /\_/\  ", r"( o.o ) ", r" > ^ <  "),
    (r" /\_/\  ", r"( -.- ) ", r" > ^ <  "),
    (r" /\_/\  ", r"( o.o ) ", r" > ^ <  "),
    (r" /\_/\  ", r"( o.o ) ", r" > ~ <  "),
)

CAT_CODING: tuple[tuple[str, str, str], ...] = (
    (r" /\_/\  ", r"( •.• ) ", r" /⌨_\  "),
    (r" /\_/\  ", r"( •.• ) ", r" \_⌨\  "),
    (r" /\_/\  ", r"( -.- ) ", r" /⌨_\  "),
    (r" /\_/\  ", r"( •.• ) ", r" \_⌨\  "),
)

CAT_PANIC: tuple[tuple[str, str, str], ...] = (
    (r" /\_/\ !", r"( O_O;)", r" /⌨⌨\  "),
    (r" /\_/\  ", r"( >_<;)", r" \⌨⌨/  "),
)

CAT_AC: tuple[tuple[str, str, str], ...] = (
    (r"✦/\_/\✦", r"( ^w^ ) ", r" \o/   "),
    (r"✧/\_/\✧", r"( ★w★ ) ", r"  \o/  "),
)

CAT_WA: tuple[tuple[str, str, str], ...] = (
    (r" /\_/\  ", r"( x_x ) ", r" /   \  "),
    (r" /\_/\ !", r"( T_T ) ", r" /   \  "),
)

FLAME_IDLE: tuple[tuple[str, str, str], ...] = (
    ("   )    ", "  ( )   ", " (___)  "),
    ("   (    ", "  ( )   ", " (___)  "),
    ("    )   ", "  (o)   ", " (___)  "),
)

FLAME_HOT: tuple[tuple[str, str, str], ...] = (
    ("  ) (   ", " ( * )  ", " (███)  "),
    (" ( ) )  ", " ( # )  ", " (███)  "),
    ("  ( )   ", " ( * )  ", " (▓▓▓)  "),
)

PULSE_FRAMES: tuple[tuple[str, str, str], ...] = (
    ("   ·    ", "  · ·   ", "   ·    "),
    ("  ╭─╮   ", "  │·│   ", "  ╰─╯   "),
    (" ╭───╮  ", " │ ◎ │  ", " ╰───╯  "),
    ("  ╭─╮   ", "  │·│   ", "  ╰─╯   "),
)

ASCII_IDLE: tuple[tuple[str, str, str], ...] = (
    ("  . .   ", " [o o]  ", "  ===   "),
    ("  . .   ", " [- -]  ", "  ===   "),
)

AC_BURST: tuple[str, ...] = (
    "✦ · ✧ ★ · ✦ ✧ · ★ ✦",
    "· ✧ ✦ · ★ ✧ · ✦ ★ ·",
    "★ ✦ · ✧ ✦ ★ · ✧ · ✦",
)


def spinner_frame(tick: int, icons_style: str = "unicode") -> str:
    seq = SPINNER_ASCII if icons_style == "ascii" else SPINNER_UNICODE
    return seq[tick % len(seq)]


def hourglass_frame(tick: int, icons_style: str = "unicode") -> str:
    seq = HOURGLASS_ASCII if icons_style == "ascii" else HOURGLASS_UNICODE
    return seq[tick % len(seq)]


def radar_frame(tick: int, icons_style: str = "unicode") -> str:
    seq = RADAR_ASCII if icons_style == "ascii" else RADAR_UNICODE
    return seq[tick % len(seq)]


def sprite_frames(style: str, mood: str, icons_style: str = "unicode"):
    """Return 3-line sprite frame(s) for the requested style & mood."""
    if style == "none":
        return ("", "", "")
    if icons_style == "ascii":
        if mood == "ac":
            return (" * * *  ", " [^ ^]  ", "  \\o/   ")
        if mood in ("wa", "loss"):
            return ("   !    ", " [x x]  ", "  ===   ")
        return ASCII_IDLE[0]
    if style == "flame":
        return FLAME_HOT if mood in ("panic", "ac") else FLAME_IDLE
    if style == "pulse":
        return PULSE_FRAMES
    if mood == "ac":
        return CAT_AC
    if mood in ("wa", "loss"):
        return CAT_WA
    if mood == "panic":
        return CAT_PANIC
    if mood == "running":
        return CAT_CODING
    return CAT_IDLE


def get_sprite_lines(style: str, mood: str, tick: int, icons_style: str = "unicode") -> tuple[str, str, str]:
    if style == "none":
        return ("", "", "")
    seq = sprite_frames(style, mood, icons_style)
    if not seq:
        return ("", "", "")
    if isinstance(seq[0], str):
        return seq  # type: ignore[return-value]
    return seq[tick % len(seq)]  # type: ignore[return-value]


def ac_burst_line(tick: int, icons_style: str = "unicode") -> str:
    if icons_style == "ascii":
        return "* * * ACCEPTED * * *" if tick % 2 == 0 else "+ + + ACCEPTED + + +"
    return AC_BURST[tick % len(AC_BURST)]


def wa_burst_line(tick: int, label: str, icons_style: str = "unicode") -> str:
    if icons_style == "ascii":
        return f"! {label} !" if tick % 2 == 0 else f"  {label}  "
    return f"▸ ! ◂  {label}  ▸ ! ◂" if tick % 2 == 0 else f"  !    {label}    !  "

"""Low-level terminal input, sizing, and flicker-free rendering helpers."""

from __future__ import annotations

import os
import select
import shutil
import signal
import sys
import termios
import tty


_resize_pending = False


def _on_sigwinch(signum, frame) -> None:
    global _resize_pending
    _resize_pending = True


def consume_resize_flag() -> bool:
    global _resize_pending
    if _resize_pending:
        _resize_pending = False
        return True
    return False


def read_key(timeout: float = 0.2) -> str | None:
    """Read a single keypress or arrow/escape sequence with timeout."""
    fd = sys.stdin.fileno()
    try:
        rlist, _, _ = select.select([fd], [], [], timeout)
    except (InterruptedError, OSError):
        return None
    if not rlist:
        return None
    try:
        ch = os.read(fd, 1)
    except (InterruptedError, OSError):
        return None
    if not ch:
        return None
    if ch == b"\x1b":
        try:
            r2, _, _ = select.select([fd], [], [], 0.03)
            if not r2:
                return "ESC"
            seq = os.read(fd, 16)
        except (InterruptedError, OSError):
            return "ESC"
        if seq.startswith(b"[A"):
            return "UP"
        if seq.startswith(b"[B"):
            return "DOWN"
        if seq.startswith(b"[C"):
            return "RIGHT"
        if seq.startswith(b"[D"):
            return "LEFT"
        return "ESC"
    if ch in (b"\r", b"\n"):
        return "ENTER"
    if ch == b"\t":
        return "TAB"
    if ch in (b"\x7f", b"\x08"):
        return "BACKSPACE"
    if ch == b"\x03":
        return "CTRL_C"
    try:
        return ch.decode("utf-8")
    except UnicodeDecodeError:
        return None


def term_size() -> tuple[int, int]:
    sz = shutil.get_terminal_size((90, 28))
    return sz.columns, sz.lines


def clear_write(content: str, *, full_clear: bool = False) -> None:
    if full_clear:
        sys.stdout.write("\x1b[H\x1b[2J" + content)
    else:
        lines = content.split("\n")
        painted = "\n".join(line + "\x1b[K" for line in lines)
        sys.stdout.write("\x1b[H" + painted + "\x1b[J")
    sys.stdout.flush()


class AltScreen:
    """Manages alternate screen buffer and cbreak/cooked terminal modes."""

    def __init__(self) -> None:
        self._old_termios = None
        self._old_sigwinch = None

    def enter(self) -> None:
        fd = sys.stdin.fileno()
        self._old_termios = termios.tcgetattr(fd)
        try:
            self._old_sigwinch = signal.signal(signal.SIGWINCH, _on_sigwinch)
        except (ValueError, OSError):
            self._old_sigwinch = None
        tty.setcbreak(fd)
        sys.stdout.write("\x1b[?1049h\x1b[?25l")
        sys.stdout.flush()

    def leave(self) -> None:
        sys.stdout.write("\x1b[?25h\x1b[?1049l")
        sys.stdout.flush()
        if self._old_sigwinch is not None:
            try:
                signal.signal(signal.SIGWINCH, self._old_sigwinch)
            except (ValueError, OSError):
                pass
            self._old_sigwinch = None
        if self._old_termios is not None:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self._old_termios)
            self._old_termios = None

    def prompt_line(self, styled_prompt: str) -> str:
        """Temporarily switch to cooked mode for entering a short note."""
        if self._old_termios is None:
            return ""
        fd = sys.stdin.fileno()
        saved = termios.tcgetattr(fd)
        termios.tcsetattr(fd, termios.TCSADRAIN, self._old_termios)
        sys.stdout.write("\x1b[?25h\n" + styled_prompt)
        sys.stdout.flush()
        try:
            return input().strip()
        except (EOFError, KeyboardInterrupt):
            return ""
        finally:
            sys.stdout.write("\x1b[?25l")
            sys.stdout.flush()
            termios.tcsetattr(fd, termios.TCSADRAIN, saved)

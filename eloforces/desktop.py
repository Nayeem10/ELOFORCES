"""Arch Linux + Kitty desktop integration helpers."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from typing import Any

from .ui.themes import is_kitty


def notify(title: str, body: str, *, urgency: str = "normal", enabled: bool = True) -> None:
    if not enabled:
        return
    if shutil.which("notify-send"):
        try:
            subprocess.Popen(
                ["notify-send", "-a", "EloForces", "-u", urgency, title, body],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            pass


def open_url(url: str) -> bool:
    if not shutil.which("xdg-open"):
        return False
    try:
        subprocess.Popen(
            ["xdg-open", url],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except OSError:
        return False


def copy_to_clipboard(text: str) -> bool:
    """Copy text using wl-copy (Wayland) or xclip (X11)."""
    if shutil.which("wl-copy"):
        try:
            subprocess.run(["wl-copy"], input=text.encode("utf-8"), check=True, timeout=3)
            return True
        except (OSError, subprocess.SubprocessError):
            pass
    if shutil.which("xclip"):
        try:
            subprocess.run(
                ["xclip", "-selection", "clipboard"],
                input=text.encode("utf-8"),
                check=True,
                timeout=3,
            )
            return True
        except (OSError, subprocess.SubprocessError):
            pass
    return False


def set_kitty_tab_title(title: str, *, enabled: bool = False) -> None:
    if not enabled or not is_kitty() or not shutil.which("kitty"):
        return
    # Only works when allow_remote_control is enabled in kitty.conf; fail silently otherwise
    if not os.environ.get("KITTY_LISTEN_ON") and not os.environ.get("KITTY_WINDOW_ID"):
        return
    try:
        subprocess.Popen(
            ["kitty", "@", "set-tab-title", title],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass


def reset_kitty_tab_title(*, enabled: bool = False) -> None:
    if not enabled or not is_kitty() or not shutil.which("kitty"):
        return
    try:
        subprocess.Popen(
            ["kitty", "@", "set-tab-title", ""],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass


def run_hook(command_template: str, variables: dict[str, Any]) -> tuple[bool, str]:
    """Run user-configured shell hook safely with quoted template variables."""
    if not command_template.strip():
        return True, ""
    safe_vars = {k: shlex.quote(str(v)) for k, v in variables.items()}
    try:
        cmd = command_template.format(**safe_vars)
    except (KeyError, ValueError) as exc:
        return False, f"Hook format error: {exc}"
    try:
        subprocess.Popen(
            cmd,
            shell=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True, ""
    except OSError as exc:
        return False, str(exc)


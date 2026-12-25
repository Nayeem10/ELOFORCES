"""Native Kitty graphics protocol decoder and zero-CPU animated GIF player."""

from __future__ import annotations

import base64
from collections import OrderedDict
import io
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .themes import is_kitty


_PILLOW_AVAILABLE: bool | None = None


def pillow_available() -> bool:
    global _PILLOW_AVAILABLE
    if _PILLOW_AVAILABLE is None:
        try:
            import PIL.Image  # noqa: F401
            _PILLOW_AVAILABLE = True
        except ImportError:
            _PILLOW_AVAILABLE = False
    return _PILLOW_AVAILABLE


def resolve_gif_path(raw: str) -> Path | None:
    if not raw or not raw.strip():
        return None
    p = Path(raw).expanduser()
    return p if p.is_file() else None


@dataclass
class EncodedFrame:
    png_b64: bytes
    delay_ms: int


@dataclass
class EncodedMedia:
    width: int
    height: int
    frames: list[EncodedFrame]


def _encode_media(path: Path, max_px: int = 256, max_frames: int = 48) -> EncodedMedia:
    """Decode GIF/PNG/JPG/WEBP via Pillow into full-canvas RGBA PNG base64 chunks."""
    from PIL import Image, ImageSequence

    raw_frames: list[tuple[Image.Image, int]] = []
    with Image.open(path) as im:
        n_frames = getattr(im, "n_frames", 1)
        step = max(1, (n_frames + max_frames - 1) // max_frames)
        base_size = im.size
        scale = min(1.0, max_px / max(1, max(base_size)))
        out_w = max(1, int(round(base_size[0] * scale)))
        out_h = max(1, int(round(base_size[1] * scale)))

        # Pillow already applies GIF/WEBP frame disposal when converting to RGBA.
        accum_delay = 0
        for idx, frame in enumerate(ImageSequence.Iterator(im)):
            dur = max(20, min(int(frame.info.get("duration", 100) or 100), 2000))
            rgba = frame.convert("RGBA")
            if rgba.size != base_size:
                full = Image.new("RGBA", base_size, (0, 0, 0, 0))
                full.paste(rgba, (0, 0))
                rgba = full

            accum_delay += dur
            if idx % step == 0 or idx == n_frames - 1:
                resized = rgba.resize((out_w, out_h), Image.Resampling.LANCZOS) if scale < 1.0 else rgba
                raw_frames.append((resized, max(20, min(accum_delay, 2500))))
                accum_delay = 0
            if len(raw_frames) >= max_frames:
                break

    if not raw_frames:
        raise ValueError(f"No readable frames found in {path}")

    encoded: list[EncodedFrame] = []
    for img, delay in raw_frames:
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=False)
        encoded.append(EncodedFrame(png_b64=base64.b64encode(buf.getvalue()), delay_ms=delay))

    return EncodedMedia(width=out_w, height=out_h, frames=encoded)


def _chunk_escape(params: str, payload: bytes) -> str:
    """Emit Kitty graphics protocol sequence split into <=4096-byte base64 chunks."""
    chunk_size = 4096
    if not payload:
        return f"\x1b_G{params};\x1b\\"
    out: list[str] = []
    total = len(payload)
    for offset in range(0, total, chunk_size):
        chunk = payload[offset : offset + chunk_size].decode("ascii")
        more = 1 if (offset + chunk_size) < total else 0
        if offset == 0:
            out.append(f"\x1b_G{params},m={more};{chunk}\x1b\\")
        else:
            out.append(f"\x1b_Gm={more};{chunk}\x1b\\")
    return "".join(out)


def _delete_seq(img_id: int) -> str:
    return f"\x1b_Ga=d,d=I,i={img_id},q=2;\x1b\\"


def estimate_cols(media_w: int, media_h: int, rows: int) -> int:
    """Estimate terminal columns needed to preserve aspect ratio (assuming ~2:1 cell ratio)."""
    if media_h <= 0:
        return rows * 2
    return max(4, int(round((media_w / media_h) * rows * 2.0)))


class KittyGifPlayer:
    """Manages a single Kitty graphics protocol image slot with zero-CPU looping."""

    def __init__(self, image_id: int = 77, max_cache_entries: int = 12) -> None:
        self.image_id = image_id
        self._max_cache_entries = max(1, max_cache_entries)
        self._cache: OrderedDict[tuple[str, float, int], EncodedMedia] = OrderedDict()
        self._active_key: tuple[tuple[str, float, int], int, int, int, int, bool] | None = None
        self.last_error: str = ""

    def _cache_get(self, key: tuple[str, float, int]) -> EncodedMedia | None:
        media = self._cache.get(key)
        if media is not None:
            self._cache.move_to_end(key)
        return media

    def _cache_put(self, key: tuple[str, float, int], media: EncodedMedia) -> None:
        self._cache[key] = media
        self._cache.move_to_end(key)
        while len(self._cache) > self._max_cache_entries:
            self._cache.popitem(last=False)

    @property
    def is_supported(self) -> bool:
        return is_kitty() and pillow_available() and sys.stdout.isatty()

    def _load(self, path: Path, max_px: int = 256) -> tuple[tuple[str, float, int], EncodedMedia] | tuple[None, None]:
        try:
            mtime = path.stat().st_mtime
        except OSError as exc:
            self.last_error = f"Cannot access GIF '{path}': {exc}"
            return None, None
        ck = (str(path), mtime, max_px)
        cached = self._cache_get(ck)
        if cached is not None:
            return ck, cached
        try:
            media = _encode_media(path, max_px=max_px)
        except Exception as exc:
            self.last_error = f"Failed to decode '{path}': {exc}"
            return None, None
        self._cache_put(ck, media)
        self.last_error = ""
        return ck, media

    def _display_media(
        self,
        cache_key: tuple[str, float, int],
        media: EncodedMedia,
        *,
        row: int,
        col: int,
        max_rows: int = 8,
        max_cols: int = 36,
        loop: bool = True,
        center_in_cols: int = 0,
    ) -> tuple[bool, int]:
        rows = max(2, min(40, max_rows))
        cols = estimate_cols(media.width, media.height, rows)
        if cols > max_cols:
            cols = max_cols
            rows = max(2, int(round((media.height / max(1, media.width)) * cols * 0.5)))

        draw_col = col + (center_in_cols - cols) // 2 if center_in_cols > cols else col
        draw_row = row + (max_rows - rows) // 2 if max_rows > rows else row

        state_key = (cache_key, draw_row, draw_col, cols, rows, loop)
        if self._active_key == state_key:
            return True, cols

        parts: list[str] = [_delete_seq(self.image_id), f"\x1b7\x1b[{draw_row};{draw_col}H"]
        f0 = media.frames[0]
        parts.append(
            _chunk_escape(
                f"a=T,f=100,i={self.image_id},c={cols},r={rows},C=1,q=2",
                f0.png_b64,
            )
        )
        if len(media.frames) > 1:
            parts.append(f"\x1b_Ga=a,i={self.image_id},r=1,z={f0.delay_ms},q=2;\x1b\\")
            for fr in media.frames[1:]:
                parts.append(
                    _chunk_escape(
                        f"a=f,f=100,i={self.image_id},X=1,z={fr.delay_ms},q=2",
                        fr.png_b64,
                    )
                )
            v_flag = 1 if loop else 2
            parts.append(f"\x1b_Ga=a,i={self.image_id},s=3,v={v_flag},q=2;\x1b\\")
        parts.append("\x1b8")

        try:
            sys.stdout.write("".join(parts))
            sys.stdout.flush()
        except OSError:
            return False, 0
        self._active_key = state_key
        return True, cols

    def show_media(
        self,
        cache_id: str,
        builder: Callable[[], EncodedMedia | None],
        *,
        row: int,
        col: int,
        max_rows: int = 8,
        max_cols: int = 36,
        loop: bool = True,
        center_in_cols: int = 0,
    ) -> tuple[bool, int]:
        """Display in-memory encoded media (LRU-cached) with zero disk I/O."""
        if not self.is_supported:
            return False, 0
        ck = (cache_id, 0.0, 0)
        media = self._cache_get(ck)
        if media is None:
            try:
                media = builder()
            except Exception as exc:
                self.last_error = f"Failed to build '{cache_id}': {exc}"
                self.clear()
                return False, 0
            if media is None:
                self.clear()
                return False, 0
            self._cache_put(ck, media)
            self.last_error = ""
        return self._display_media(
            ck,
            media,
            row=row,
            col=col,
            max_rows=max_rows,
            max_cols=max_cols,
            loop=loop,
            center_in_cols=center_in_cols,
        )

    def show(
        self,
        raw_path: str,
        *,
        row: int,
        col: int,
        max_rows: int = 8,
        max_cols: int = 36,
        loop: bool = True,
        center_in_cols: int = 0,
    ) -> tuple[bool, int]:
        """Transmit and display image/GIF at (row, col). Returns (displayed, cols_used)."""
        if not self.is_supported:
            return False, 0
        path = resolve_gif_path(raw_path)
        if not path:
            if raw_path:
                self.last_error = f"GIF file not found: {raw_path}"
            self.clear()
            return False, 0

        ck, media = self._load(path)
        if ck is None or media is None:
            self.clear()
            return False, 0

        return self._display_media(
            ck,
            media,
            row=row,
            col=col,
            max_rows=max_rows,
            max_cols=max_cols,
            loop=loop,
            center_in_cols=center_in_cols,
        )

    def clear(self) -> None:
        if self._active_key is None:
            return
        try:
            sys.stdout.write(_delete_seq(self.image_id))
            sys.stdout.flush()
        except OSError:
            pass
        self._active_key = None


def check_media_status() -> dict[str, bool]:
    """Quick diagnostic dict for `eloforces status`."""
    return {
        "kitty": is_kitty(),
        "pillow": pillow_available(),
        "kitty_gif_ready": is_kitty() and pillow_available(),
    }

"""Native Kitty graphics protocol decoder and zero-CPU animated GIF player."""

from __future__ import annotations

import base64
import io
import sys
from dataclasses import dataclass
from pathlib import Path

from .themes import is_kitty


def pillow_available() -> bool:
    try:
        import PIL.Image  # noqa: F401
        return True
    except ImportError:
        return False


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
    path: str
    mtime: float
    width: int
    height: int
    frames: list[EncodedFrame]


def _encode_media(path: Path, max_px: int = 256, max_frames: int = 48, pixelated: bool = False) -> EncodedMedia:
    """Decode GIF/PNG/JPG/WEBP via Pillow into full-canvas RGBA PNG base64 chunks."""
    from PIL import Image, ImageSequence

    st = path.stat()
    raw_frames: list[tuple[Image.Image, int]] = []
    resample = Image.Resampling.NEAREST if pixelated else Image.Resampling.LANCZOS
    with Image.open(path) as im:
        n_frames = getattr(im, "n_frames", 1)
        step = max(1, (n_frames + max_frames - 1) // max_frames)
        base_size = im.size
        scale = min(1.0, max_px / max(1, max(base_size)))
        out_w = max(1, int(round(base_size[0] * scale)))
        out_h = max(1, int(round(base_size[1] * scale)))

        canvas = Image.new("RGBA", base_size, (0, 0, 0, 0))
        accum_delay = 0
        for idx, frame in enumerate(ImageSequence.Iterator(im)):
            dur = max(20, min(int(frame.info.get("duration", 100) or 100), 2000))
            rgba = frame.convert("RGBA")
            disposal = frame.info.get("disposal", 0)
            prev_canvas = canvas.copy() if disposal == 3 else None
            canvas = Image.alpha_composite(canvas, rgba) if rgba.mode == "RGBA" else rgba
            if disposal == 2:
                next_canvas = Image.new("RGBA", base_size, (0, 0, 0, 0))
            elif disposal == 3 and prev_canvas is not None:
                next_canvas = prev_canvas
            else:
                next_canvas = canvas

            accum_delay += dur
            if idx % step == 0 or idx == n_frames - 1:
                resized = canvas.resize((out_w, out_h), resample) if scale < 1.0 else canvas.copy()
                raw_frames.append((resized, max(20, min(accum_delay, 2500))))
                accum_delay = 0
            canvas = next_canvas
            if len(raw_frames) >= max_frames:
                break

    if not raw_frames:
        raise ValueError(f"No readable frames found in {path}")

    encoded: list[EncodedFrame] = []
    for img, delay in raw_frames:
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=False)
        encoded.append(EncodedFrame(png_b64=base64.b64encode(buf.getvalue()), delay_ms=delay))

    return EncodedMedia(path=str(path), mtime=st.st_mtime, width=out_w, height=out_h, frames=encoded)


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

    def __init__(self, image_id: int = 77) -> None:
        self.image_id = image_id
        self._cache: dict[tuple[str, float, int], EncodedMedia] = {}
        self._active_key: tuple[str, int, int, int, int] | None = None
        self.last_error: str = ""

    @property
    def is_supported(self) -> bool:
        return is_kitty() and pillow_available() and sys.stdout.isatty()

    def _load(self, path: Path, max_px: int = 256, pixelated: bool = False) -> EncodedMedia | None:
        try:
            mtime = path.stat().st_mtime
        except OSError as exc:
            self.last_error = f"Cannot access GIF '{path}': {exc}"
            return None
        ck = (str(path), mtime, max_px)
        if ck in self._cache:
            return self._cache[ck]
        try:
            media = _encode_media(path, max_px=max_px, pixelated=pixelated)
        except Exception as exc:
            self.last_error = f"Failed to decode '{path}': {exc}"
            return None
        self._cache[ck] = media
        self.last_error = ""
        return media

    def show(
        self,
        raw_path: str,
        *,
        row: int,
        col: int,
        max_rows: int = 8,
        max_cols: int = 36,
        loop: bool = True,
        pixelated: bool = False,
        exact_fill: bool = False,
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

        media = self._load(path, pixelated=pixelated)
        if not media:
            self.clear()
            return False, 0

        rows = max(2, min(40, max_rows))
        if exact_fill:
            cols = max(4, max_cols)
        else:
            cols = estimate_cols(media.width, media.height, rows)
            if cols > max_cols:
                cols = max_cols
                rows = max(2, int(round((media.height / max(1, media.width)) * cols * 0.5)))

        draw_col = col
        if center_in_cols > cols:
            draw_col = col + (center_in_cols - cols) // 2
        draw_row = row
        if not exact_fill and max_rows > rows:
            draw_row = row + (max_rows - rows) // 2

        state_key = (str(path), draw_row, draw_col, cols, rows)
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

        sys.stdout.write("".join(parts))
        sys.stdout.flush()
        self._active_key = state_key
        return True, cols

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

"""Printshop Optical & Look Engine: risograph overprint, ink misregistration, halftone screens,
3-act color grading, filmic halation, tactile paper stocks, stop-motion on-twos, raking/rim light,
and film gate weave. Pure Skia + NumPy on a logical 1600 x 900 stage.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from inspect import signature
from math import cos, floor, pi, radians, sin
from pathlib import Path
import numpy as np
import skia as sk

from .core import FPS
from .draw import clamp, color, ease, lerp
from . import press
from .press import INK, IVORY, RED, SAMPLE, cut, plate
from .printshop import blend as blend_hex, rand

_SAMP0 = sk.SamplingOptions()
_LINEAR = sk.SamplingOptions(sk.FilterMode.kLinear)

# Reusable scratch surfaces keyed by (w, h) to avoid per-frame allocations during halation.
_SCRATCH_SURFACES: dict[tuple[int, int], sk.Surface] = {}


def _scratch(w: int, h: int) -> sk.Surface:
    key = (max(1, int(w)), max(1, int(h)))
    surf = _SCRATCH_SURFACES.get(key)
    if surf is None:
        if len(_SCRATCH_SURFACES) >= 12:
            _SCRATCH_SURFACES.clear()
        surf = sk.Surface(key[0], key[1])
        _SCRATCH_SURFACES[key] = surf
    return surf


BLEND_MODES = {
    'normal': sk.BlendMode.kSrcOver,
    'multiply': sk.BlendMode.kMultiply,
    'screen': sk.BlendMode.kScreen,
    'overlay': sk.BlendMode.kOverlay,
    'soft_light': sk.BlendMode.kSoftLight,
    'hard_light': sk.BlendMode.kHardLight,
    'darken': sk.BlendMode.kDarken,
    'lighten': sk.BlendMode.kLighten,
    'plus': sk.BlendMode.kPlus,
    'color_dodge': sk.BlendMode.kColorDodge,
    'color_burn': sk.BlendMode.kColorBurn,
    'difference': sk.BlendMode.kDifference,
}

PAPER_STOCKS = ('cotton', 'newsprint', 'coldpress', 'kraft', 'archival')

GRADE_PRESETS = {
    'neutral': {
        'temp': 0.0, 'tint': 0.0, 'exposure': 0.0, 'contrast': 1.0,
        'saturation': 1.0, 'shadows': None, 'highlights': None,
        'split_strength': 0.0, 'black_lift': 0.0, 'white_roll': 0.0,
    },
    'warm_nostalgia': {
        'temp': 0.14, 'tint': 0.02, 'exposure': 0.03, 'contrast': 1.06,
        'saturation': 1.04, 'shadows': '2A2438', 'highlights': 'FFE8C2',
        'split_strength': 0.24, 'black_lift': 0.02, 'white_roll': 0.08,
    },
    'cool_tension': {
        'temp': -0.16, 'tint': -0.03, 'exposure': -0.04, 'contrast': 1.14,
        'saturation': 0.92, 'shadows': '122242', 'highlights': 'DCEAF0',
        'split_strength': 0.28, 'black_lift': 0.01, 'white_roll': 0.06,
    },
    'cathartic_gold': {
        'temp': 0.20, 'tint': 0.03, 'exposure': 0.06, 'contrast': 1.10,
        'saturation': 1.08, 'shadows': '261A30', 'highlights': 'FFD88A',
        'split_strength': 0.30, 'black_lift': 0.015, 'white_roll': 0.10,
    },
    'midnight_riso': {
        'temp': -0.18, 'tint': 0.04, 'exposure': -0.08, 'contrast': 1.18,
        'saturation': 0.96, 'shadows': '0B1433', 'highlights': 'F5D8C0',
        'split_strength': 0.32, 'black_lift': 0.02, 'white_roll': 0.06,
    },
    'archival_sepia': {
        'temp': 0.22, 'tint': 0.01, 'exposure': 0.0, 'contrast': 1.08,
        'saturation': 0.72, 'shadows': '2E2018', 'highlights': 'F6E6C6',
        'split_strength': 0.34, 'black_lift': 0.03, 'white_roll': 0.10,
    },
    'overcast_slate': {
        'temp': -0.10, 'tint': -0.01, 'exposure': -0.02, 'contrast': 1.04,
        'saturation': 0.84, 'shadows': '1E2B38', 'highlights': 'E2ECEC',
        'split_strength': 0.22, 'black_lift': 0.025, 'white_roll': 0.07,
    },
    'vermilion_dream': {
        'temp': 0.12, 'tint': 0.06, 'exposure': 0.02, 'contrast': 1.12,
        'saturation': 1.12, 'shadows': '261326', 'highlights': 'FFCCAA',
        'split_strength': 0.28, 'black_lift': 0.015, 'white_roll': 0.09,
    },
}


def _blend(mode) -> sk.BlendMode:
    if isinstance(mode, sk.BlendMode):
        return mode
    key = str(mode).lower()
    if key not in BLEND_MODES:
        raise KeyError(f'Unknown blend mode {mode!r}; expected one of {tuple(BLEND_MODES)}')
    return BLEND_MODES[key]


def _hex_rgb(c) -> tuple[int, int, int]:
    val = int(c, 16) if isinstance(c, str) else int(c)
    return (val >> 16) & 255, (val >> 8) & 255, val & 255


def _invoke(fn, d, *args):
    if fn is None:
        return
    try:
        params = [
            p for p in signature(fn).parameters.values()
            if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
        ]
        has_var = any(p.kind == p.VAR_POSITIONAL for p in signature(fn).parameters.values())
    except (TypeError, ValueError):
        return fn(d, *args)
    if has_var:
        return fn(d, *args)
    n = len(params)
    if n == 0:
        return fn()
    if n == 1:
        return fn(d)
    return fn(d, *args[: n - 1])


# ---------------------------------------------------------------------------
# 1. Risograph Overprint & Ink Compositing
# ---------------------------------------------------------------------------

def ink_paint(c, alpha: float = 1.0, width: float = 0.0, mode: str = 'multiply') -> sk.Paint:
    """Create a Skia Paint configured with a real risograph/printshop blend mode."""
    p = sk.Paint(AntiAlias=True, BlendMode=_blend(mode))
    if isinstance(c, sk.Shader):
        p.setShader(c)
        p.setAlphaf(clamp(alpha))
    else:
        p.setColor(color(c, alpha))
    if width:
        p.setStrokeWidth(float(width))
        p.setStyle(sk.Paint.kStroke_Style)
        p.setStrokeCap(sk.Paint.kRound_Cap)
        p.setStrokeJoin(sk.Paint.kRound_Join)
    return p


@contextmanager
def overprint(d, mode: str = 'multiply', alpha: float = 1.0,
              bounds: tuple[float, float, float, float] | None = None):
    """Composite nested drawings with a true Skia blend mode (multiply, screen, overlay, etc.).

    Pass tight logical `bounds=(x, y, w, h)` to keep 1080p saveLayer cost ~2 ms instead of ~22 ms.
    """
    p = sk.Paint(AntiAlias=True, BlendMode=_blend(mode))
    p.setAlphaf(clamp(alpha))
    rect = sk.Rect.MakeXYWH(*bounds) if bounds is not None else None
    d.c.saveLayer(rect, p)
    try:
        yield
    finally:
        d.c.restore()


def ink_cut(d, file, x: float, y: float, width: float, *, pin=(0.5, 0.5), angle: float = 0.0,
            alpha: float = 1.0, blur: float = 0.0, shadow: float = 0.0, tint=None, nominal=None,
            mode: str = 'multiply', misreg: tuple[float, float] = (0.0, 0.0),
            misreg_tint: str | None = None, misreg_alpha: float = 0.35):
    """Draw a transparent plate using direct Skia BlendMode (zero saveLayer overhead) + optional drum misregistration."""
    if alpha <= 0 or width <= 0:
        return
    if getattr(d, 'plates', None) is not None and file not in d.plates:
        raise ValueError(f'List {file!r} in this shot’s art dependencies in SHOTS.')
    scale = d.w / (900.0 if d.h > d.w else 1600.0)
    w0 = max(2, round((nominal or width) * scale))
    im, w, h, pad = plate(file, w0, round(blur * scale, 1), round(shadow * scale, 1), tint)
    mdx, mdy = misreg
    if (mdx or mdy) and misreg_alpha > 0:
        gim, gw, gh, gpad = (
            plate(file, w0, round(blur * scale, 1), 0.0, misreg_tint)
            if misreg_tint is not None else (im, w, h, pad)
        )
        with d.group(x + mdx, y + mdy, width / gw, angle):
            gp = sk.Paint(AntiAlias=True, BlendMode=_blend(mode))
            gp.setAlphaf(clamp(alpha * misreg_alpha))
            d.c.drawImage(gim, -gw * pin[0] - gpad, -gh * pin[1] - gpad, SAMPLE, gp)
    with d.group(x, y, width / w, angle):
        p = sk.Paint(AntiAlias=True, BlendMode=_blend(mode))
        p.setAlphaf(clamp(alpha))
        d.c.drawImage(im, -w * pin[0] - pad, -h * pin[1] - pad, SAMPLE, p)


def ink_ghost(d, draw_fn, *, dx: float = 2.2, dy: float = 1.2, col: str | None = None,
              mode: str = 'multiply', alpha: float = 0.38):
    """Print a slightly misregistered second soy-ink pass behind a procedural callback `draw_fn`."""
    if draw_fn is None:
        return
    if (dx or dy) and alpha > 0:
        p = sk.Paint(AntiAlias=True, BlendMode=_blend(mode))
        p.setAlphaf(clamp(alpha))
        if col is not None:
            p.setColorFilter(sk.ColorFilters.Blend(color(col), sk.BlendMode.kSrcIn))
        d.c.save()
        layered = False
        try:
            d.c.translate(dx, dy)
            d.c.saveLayer(None, p)
            layered = True
            _invoke(draw_fn, d)
        finally:
            if layered:
                d.c.restore()
            d.c.restore()
    _invoke(draw_fn, d)


# ---------------------------------------------------------------------------
# 2. Authentic CMYK / Risograph Ink-Plate Misregistration
# ---------------------------------------------------------------------------

def _scale_shift(val: float, scale: float) -> int:
    if val == 0:
        return 0
    s = int(round(val * scale))
    if s == 0:
        return 1 if val > 0 else -1
    return s


def _shift_channel(ch: np.ndarray, dx: int, dy: int) -> np.ndarray:
    """Edge-clamped integer channel shift with zero wraparound artifacts."""
    if dx == 0 and dy == 0:
        return ch.copy()
    h, w = ch.shape
    out = np.empty_like(ch)
    # Vertical slice
    if dy > 0:
        src_y0, src_y1 = 0, max(0, h - dy)
        dst_y0, dst_y1 = min(h, dy), h
    elif dy < 0:
        src_y0, src_y1 = min(h, -dy), h
        dst_y0, dst_y1 = 0, max(0, h + dy)
    else:
        src_y0, src_y1 = 0, h
        dst_y0, dst_y1 = 0, h
    # Horizontal slice
    if dx > 0:
        src_x0, src_x1 = 0, max(0, w - dx)
        dst_x0, dst_x1 = min(w, dx), w
    elif dx < 0:
        src_x0, src_x1 = min(w, -dx), w
        dst_x0, dst_x1 = 0, max(0, w + dx)
    else:
        src_x0, src_x1 = 0, w
        dst_x0, dst_x1 = 0, w

    if dst_y1 > dst_y0 and dst_x1 > dst_x0:
        out[dst_y0:dst_y1, dst_x0:dst_x1] = ch[src_y0:src_y1, src_x0:src_x1]
        if dst_y0 > 0:
            out[:dst_y0, dst_x0:dst_x1] = out[dst_y0:dst_y0 + 1, dst_x0:dst_x1]
        if dst_y1 < h:
            out[dst_y1:, dst_x0:dst_x1] = out[dst_y1 - 1:dst_y1, dst_x0:dst_x1]
        if dst_x0 > 0:
            out[:, :dst_x0] = out[:, dst_x0:dst_x0 + 1]
        if dst_x1 < w:
            out[:, dst_x1:] = out[:, dst_x1 - 1:dst_x1]
    else:
        out[:] = ch
    return out


@lru_cache(maxsize=6)
def _radial_edge_weight(w: int, h: int) -> np.ndarray:
    y, x = np.ogrid[:h, :w]
    rx = (x / max(1.0, w - 1.0) - 0.5) * 2.0
    ry = (y / max(1.0, h - 1.0) - 0.5) * 2.0
    r2 = np.clip((rx * rx + ry * ry) * 0.55, 0.0, 1.0)
    return (r2 * 255.0).astype(np.uint16)


def misregister(d, dx: float = 2.0, dy: float = 1.0, *, mode: str = 'riso',
                strength: float = 0.65,
                channels: tuple[tuple[float, float], ...] | None = None):
    """Apply authentic 1-3 px risograph/CMYK ink-plate misregistration directly to `d.pix` (BGRA).

    `mode`: `'riso'` (vermilion + cyan plates), `'cmyk'` (3-plate C/M/Y offsets), or
    `'chromatic'` (edge-weighted optical lateral chromatic aberration).
    """
    s = clamp(strength)
    if s <= 0.001 or (dx == 0 and dy == 0 and channels is None):
        return
    d.surface.flushAndSubmit()
    scale = d.w / 1600.0
    if channels is not None:
        # Expect 3 (dx, dy) pairs in (R, G, B) logical order -> map to BGRA indices (2, 1, 0).
        if len(channels) != 3:
            raise ValueError('channels must be a 3-tuple of (dx, dy) pairs for (R, G, B)')
        shifts = [
            (2, _scale_shift(channels[0][0], scale), _scale_shift(channels[0][1], scale)),
            (1, _scale_shift(channels[1][0], scale), _scale_shift(channels[1][1], scale)),
            (0, _scale_shift(channels[2][0], scale), _scale_shift(channels[2][1], scale)),
        ]
    elif mode == 'riso':
        sdx, sdy = _scale_shift(dx, scale), _scale_shift(dy, scale)
        shifts = [
            (2, sdx, sdy),
            (0, -_scale_shift(dx * 0.7, scale), -_scale_shift(dy * 0.7, scale)),
        ]
    elif mode == 'cmyk':
        shifts = [
            (2, _scale_shift(dx, scale), _scale_shift(dy, scale)),
            (1, _scale_shift(-dx * 0.55, scale), _scale_shift(dy * 0.65, scale)),
            (0, _scale_shift(-dx * 0.85, scale), _scale_shift(-dy * 0.75, scale)),
        ]
    elif mode == 'chromatic':
        sdx = _scale_shift(dx, scale)
        shifts = [(2, sdx, 0), (0, -sdx, 0)]
    else:
        raise KeyError(f'Unknown misregistration mode {mode!r}')

    if mode == 'chromatic':
        w_map = (_radial_edge_weight(d.w, d.h) * int(round(s * 255))) >> 8
        inv_map = 255 - w_map
        for ch_idx, sx, sy in shifts:
            if sx == 0 and sy == 0:
                continue
            orig = d.pix[:, :, ch_idx]
            sh = _shift_channel(orig, sx, sy)
            d.pix[:, :, ch_idx] = ((orig.astype(np.uint16) * inv_map + sh.astype(np.uint16) * w_map + 128) >> 8).astype(np.uint8)
        return

    w1 = int(round(s * 255))
    w0 = 255 - w1
    for ch_idx, sx, sy in shifts:
        if sx == 0 and sy == 0:
            continue
        orig = d.pix[:, :, ch_idx]
        sh = _shift_channel(orig, sx, sy)
        if w1 >= 254:
            d.pix[:, :, ch_idx] = sh
        else:
            d.pix[:, :, ch_idx] = ((orig.astype(np.uint16) * w0 + sh.astype(np.uint16) * w1 + 128) >> 8).astype(np.uint8)


# ---------------------------------------------------------------------------
# 3. Procedural Halftone Dot & Line Screen Shading
# ---------------------------------------------------------------------------

def _halftone_mask(w: int, h: int, style: str, pitch_px: float,
                   angle_deg: float, dot_scale: float) -> np.ndarray:
    """Vectorized rotated screen mask in [0, 255] uint8."""
    pitch = max(2.0, float(pitch_px))
    rad = radians(angle_deg)
    ca, sa = cos(rad), sin(rad)
    x = np.arange(w, dtype=np.float32)[None, :]
    y = np.arange(h, dtype=np.float32)[:, None]
    inv_p = np.float32(1.0 / pitch)
    u = (x * ca + y * sa) * inv_p
    v = (-x * sa + y * ca) * inv_p
    fu = u - np.floor(u) - 0.5
    fv = v - np.floor(v) - 0.5
    aa = np.float32(max(0.06, 1.1 / pitch))
    ds = np.float32(clamp(dot_scale))
    if style == 'dot':
        dist = np.hypot(fu, fv)
        m = np.clip((ds - dist) / aa + 0.5, 0.0, 1.0)
    elif style == 'line':
        dist = np.abs(fv)
        m = np.clip((ds * 0.65 - dist) / aa + 0.5, 0.0, 1.0)
    elif style == 'crosshatch':
        dist = np.minimum(np.abs(fu), np.abs(fv))
        m = np.clip((ds * 0.50 - dist) / aa + 0.5, 0.0, 1.0)
    elif style == 'diamond':
        dist = np.abs(fu) + np.abs(fv)
        m = np.clip((ds * 1.25 - dist) / aa + 0.5, 0.0, 1.0)
    else:
        raise KeyError(f'Unknown halftone style {style!r}')
    return (m * 255.0 + 0.5).astype(np.uint8)


@lru_cache(maxsize=16)
def _halftone_plate(w: int, h: int, style: str, pitch_q: float,
                    angle_q: float, ink_hex: str, dot_q: float):
    mask = _halftone_mask(w, h, style, pitch_q, angle_q, dot_q)
    r, g, b = _hex_rgb(ink_hex)
    arr = np.empty((h, w, 4), dtype=np.uint8)
    m16 = mask.astype(np.uint16)
    arr[:, :, 0] = ((m16 * b + 128) >> 8).astype(np.uint8)
    arr[:, :, 1] = ((m16 * g + 128) >> 8).astype(np.uint8)
    arr[:, :, 2] = ((m16 * r + 128) >> 8).astype(np.uint8)
    arr[:, :, 3] = mask
    im = sk.Image.fromarray(arr, colorType=sk.kBGRA_8888_ColorType, alphaType=sk.kPremul_AlphaType)
    return im, mask


def halftone_screen(d, *, style: str = 'dot', pitch: float = 7.0, angle: float = 22.5,
                    ink: str = INK, alpha: float = 0.22, dot_scale: float = 0.42,
                    mode: str = 'multiply', shadow_only: bool = False,
                    threshold: float = 0.58,
                    bounds: tuple[float, float, float, float] | None = None):
    """Overlay a cached risograph dot/line/crosshatch/diamond halftone screen.

    When `shadow_only=True`, dots break up shadows smoothly while keeping ivory highlights pristine.
    """
    a = clamp(alpha)
    if a <= 0.001:
        return
    scale = d.w / 1600.0
    pitch_q = max(2.0, round(float(pitch) * scale * 2.0) / 2.0)
    angle_q = round(float(angle) * 2.0) / 2.0
    dot_q = round(clamp(dot_scale) * 40.0) / 40.0
    ink_hex = f'{ink:06X}' if isinstance(ink, int) else str(ink).upper()
    im, mask = _halftone_plate(d.w, d.h, style, pitch_q, angle_q, ink_hex, dot_q)

    if shadow_only:
        d.surface.flushAndSubmit()
        if bounds is not None:
            bx0 = max(0, int(round(bounds[0] * scale)))
            by0 = max(0, int(round(bounds[1] * scale)))
            bx1 = min(d.w, int(round((bounds[0] + bounds[2]) * scale)))
            by1 = min(d.h, int(round((bounds[1] + bounds[3]) * scale)))
            if bx1 <= bx0 or by1 <= by0:
                return
            region = d.pix[by0:by1, bx0:bx1]
            m_sub = mask[by0:by1, bx0:bx1]
        else:
            region = d.pix
            m_sub = mask
        # Rec.709 integer luminance in [0..255]
        luma = (
            region[:, :, 2].astype(np.uint16) * 77
            + region[:, :, 1].astype(np.uint16) * 150
            + region[:, :, 0].astype(np.uint16) * 29
        ) >> 8
        thr = max(16, int(round(clamp(threshold) * 255)))
        # Shadow weight ramps from 1 in dark ink to 0 above threshold.
        sh_w = np.clip((thr - luma.astype(np.int16)) * 255 // thr, 0, 255).astype(np.uint16)
        eff = (m_sub.astype(np.uint16) * sh_w * int(round(a * 255))) >> 16
        inv = 255 - eff
        r, g, b = _hex_rgb(ink_hex)
        # Subtractive multiply blend toward ink color in shadow dots
        region[:, :, 0] = ((region[:, :, 0].astype(np.uint16) * (inv + ((eff * b) >> 8)) + 128) >> 8).astype(np.uint8)
        region[:, :, 1] = ((region[:, :, 1].astype(np.uint16) * (inv + ((eff * g) >> 8)) + 128) >> 8).astype(np.uint8)
        region[:, :, 2] = ((region[:, :, 2].astype(np.uint16) * (inv + ((eff * r) >> 8)) + 128) >> 8).astype(np.uint8)
        return

    d.c.save()
    try:
        if bounds is not None:
            d.c.clipRect(sk.Rect.MakeXYWH(*bounds), doAntiAlias=True)
        d.c.resetMatrix()
        p = sk.Paint(AntiAlias=True, BlendMode=_blend(mode))
        p.setAlphaf(a)
        d.c.drawImage(im, 0, 0, _SAMP0, p)
    finally:
        d.c.restore()


@lru_cache(maxsize=32)
def _halftone_grad_plate(pw: int, ph: int, direction: str, pitch_q: float,
                         angle_q: float, col_hex: str, d0_q: float, d1_q: float, shape: str):
    pitch = max(2.0, float(pitch_q))
    rad = radians(angle_q)
    ca, sa = cos(rad), sin(rad)
    x = np.arange(pw, dtype=np.float32)[None, :]
    y = np.arange(ph, dtype=np.float32)[:, None]
    inv_p = np.float32(1.0 / pitch)
    u = (x * ca + y * sa) * inv_p
    v = (-x * sa + y * ca) * inv_p
    fu = u - np.floor(u) - 0.5
    fv = v - np.floor(v) - 0.5

    if direction == 'down':
        t = y / max(1.0, ph - 1.0)
    elif direction == 'up':
        t = 1.0 - y / max(1.0, ph - 1.0)
    elif direction == 'right':
        t = x / max(1.0, pw - 1.0)
    elif direction == 'left':
        t = 1.0 - x / max(1.0, pw - 1.0)
    elif direction == 'radial':
        rx = (x / max(1.0, pw - 1.0) - 0.5) * 2.0
        ry = (y / max(1.0, ph - 1.0) - 0.5) * 2.0
        t = np.clip(np.hypot(rx, ry), 0.0, 1.0)
    else:
        raise KeyError(f'Unknown halftone_gradient direction {direction!r}')

    rad_field = (d0_q + (d1_q - d0_q) * t) * 0.56
    aa = np.float32(max(0.06, 1.15 / pitch))
    if shape == 'line':
        dist = np.abs(fv)
    elif shape == 'diamond':
        dist = (np.abs(fu) + np.abs(fv)) * 0.72
    else:
        dist = np.hypot(fu, fv)
    mask = (np.clip((rad_field - dist) / aa + 0.5, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    r, g, b = _hex_rgb(col_hex)
    arr = np.empty((ph, pw, 4), dtype=np.uint8)
    m16 = mask.astype(np.uint16)
    arr[:, :, 0] = ((m16 * b + 128) >> 8).astype(np.uint8)
    arr[:, :, 1] = ((m16 * g + 128) >> 8).astype(np.uint8)
    arr[:, :, 2] = ((m16 * r + 128) >> 8).astype(np.uint8)
    arr[:, :, 3] = mask
    return sk.Image.fromarray(arr, colorType=sk.kBGRA_8888_ColorType, alphaType=sk.kPremul_AlphaType)


def halftone_gradient(d, x: float, y: float, w: float, h: float, *,
                      direction: str = 'down', pitch: float = 12.0, angle: float = 15.0,
                      col: str = INK, alpha: float = 0.45,
                      density: tuple[float, float] = (0.85, 0.0),
                      shape: str = 'dot', mode: str = 'multiply'):
    """Draw a cached directional halftone dot/line/diamond gradient fill inside `(x, y, w, h)`."""
    a = clamp(alpha)
    if a <= 0.001 or w <= 0 or h <= 0:
        return
    scale = d.w / 1600.0
    pw = max(4, round(w * scale))
    ph = max(4, round(h * scale))
    pitch_q = max(2.0, round(float(pitch) * scale * 2.0) / 2.0)
    angle_q = round(float(angle) * 2.0) / 2.0
    col_hex = f'{col:06X}' if isinstance(col, int) else str(col).upper()
    d0_q = round(clamp(density[0]) * 40.0) / 40.0
    d1_q = round(clamp(density[1]) * 40.0) / 40.0
    im = _halftone_grad_plate(pw, ph, direction, pitch_q, angle_q, col_hex, d0_q, d1_q, shape)
    p = sk.Paint(AntiAlias=True, BlendMode=_blend(mode))
    p.setAlphaf(a)
    d.c.drawImageRect(im, sk.Rect.MakeXYWH(x, y, w, h), _LINEAR, p)


# ---------------------------------------------------------------------------
# 4. 3-Act Color Grading, Split-Toning & Filmic Halation
# ---------------------------------------------------------------------------

def _resolve_grade(spec) -> dict:
    base = dict(GRADE_PRESETS['neutral'])
    if spec is None:
        return base
    if isinstance(spec, str):
        if spec not in GRADE_PRESETS:
            raise KeyError(f'Unknown grade preset {spec!r}; expected one of {tuple(GRADE_PRESETS)}')
        base.update(GRADE_PRESETS[spec])
    elif isinstance(spec, dict):
        base.update(spec)
    else:
        raise TypeError('preset must be a preset name str, dict, or None')
    return base


def grade_lerp(preset_a, preset_b, q: float, *, easing: bool = True) -> dict:
    """Smoothly interpolate between two `GRADE_PRESETS` or parameter dicts across act/shot boundaries."""
    a = _resolve_grade(preset_a)
    b = _resolve_grade(preset_b)
    u = ease(q) if easing else clamp(q)
    out = {}
    for k in ('temp', 'tint', 'exposure', 'contrast', 'saturation', 'split_strength', 'black_lift', 'white_roll'):
        out[k] = round(lerp(float(a[k]), float(b[k]), u), 4)
    for ck in ('shadows', 'highlights'):
        ca, cb = a.get(ck), b.get(ck)
        if ca is None and cb is None:
            out[ck] = None
        elif ca is None:
            out[ck] = cb
        elif cb is None:
            out[ck] = ca
        else:
            out[ck] = blend_hex(ca, cb, u)
    return out


@lru_cache(maxsize=64)
def _grade_luts(temp_q: float, tint_q: float, exp_q: float, cont_q: float,
                sh_hex: str | None, hi_hex: str | None, split_q: float,
                lift_q: float, roll_q: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    v = np.linspace(0.0, 1.0, 256, dtype=np.float32)
    # 1. Exposure
    if exp_q != 0.0:
        v = v * np.float32(2.0 ** exp_q)
    # 2. Filmic highlight roll-off (soft shoulder preserves bright paper highlights)
    if roll_q > 0.0:
        v = (v / (1.0 + roll_q * v * v)) * (1.0 + roll_q)
    v = np.clip(v, 0.0, 1.0)
    # 3. S-curve contrast around mid-tone
    if cont_q != 1.0:
        lin = np.clip(0.5 + (v - 0.5) * cont_q, 0.0, 1.0)
        scurve = 0.5 + 0.5 * np.tanh((v - 0.5) * 2.0 * cont_q) / np.tanh(cont_q)
        v = 0.55 * scurve + 0.45 * lin
    # 4. Black lift
    if lift_q > 0.0:
        v = lift_q + v * (1.0 - lift_q)
    v = np.clip(v, 0.0, 1.0)

    # Midtone bell keeps black point & white point anchored during temp/tint shifts
    mid_bell = np.maximum(0.0, np.sin(v * np.float32(pi))) ** np.float32(0.65)
    r = v + temp_q * 0.22 * mid_bell + tint_q * 0.12 * mid_bell
    g = v - tint_q * 0.18 * mid_bell
    b = v - temp_q * 0.22 * mid_bell + tint_q * 0.10 * mid_bell

    # 5. Luminance-weighted shadow/highlight split-toning (hue-neutral luminance)
    if split_q > 0.0:
        if sh_hex:
            sr, sg, sb = [c / 255.0 for c in _hex_rgb(sh_hex)]
            sm = (sr + sg + sb) / 3.0
            sw = (np.maximum(1.0 - v, 0.0) ** 1.8) * (np.maximum(v, 1e-4) ** 0.35) * 3.1 * split_q
            r = r + (sr - sm) * sw
            g = g + (sg - sm) * sw
            b = b + (sb - sm) * sw
        if hi_hex:
            hr, hg, hb = [c / 255.0 for c in _hex_rgb(hi_hex)]
            hm = (hr + hg + hb) / 3.0
            hw = (np.maximum(v, 0.0) ** 1.8) * (np.maximum(1.0 - v, 1e-4) ** 0.25) * 2.4 * split_q
            r = r + (hr - hm) * hw
            g = g + (hg - hm) * hw
            b = b + (hb - hm) * hw

    lut_b = np.clip(np.round(b * 255.0), 0, 255).astype(np.uint8)
    lut_g = np.clip(np.round(g * 255.0), 0, 255).astype(np.uint8)
    lut_r = np.clip(np.round(r * 255.0), 0, 255).astype(np.uint8)
    return lut_b, lut_g, lut_r


def color_grade(d, *, preset: str | dict | None = None, temp: float | None = None,
                tint: float | None = None, exposure: float | None = None,
                contrast: float | None = None, saturation: float | None = None,
                shadows: str | None = None, highlights: str | None = None,
                split_strength: float | None = None, black_lift: float | None = None,
                white_roll: float | None = None):
    """Apply fused 3-act color temperature, S-curve contrast, filmic roll-off, and split-toning via cached 256-LUTs."""
    cfg = _resolve_grade(preset)
    overrides = dict(
        temp=temp, tint=tint, exposure=exposure, contrast=contrast,
        saturation=saturation, shadows=shadows, highlights=highlights,
        split_strength=split_strength, black_lift=black_lift, white_roll=white_roll,
    )
    for k, val in overrides.items():
        if val is not None:
            cfg[k] = val

    t_q = round(max(-1.0, min(1.0, float(cfg['temp']))) * 50.0) / 50.0
    ti_q = round(max(-1.0, min(1.0, float(cfg['tint']))) * 50.0) / 50.0
    ex_q = round(max(-2.0, min(2.0, float(cfg['exposure']))) * 50.0) / 50.0
    co_q = round(max(0.4, min(2.2, float(cfg['contrast']))) * 50.0) / 50.0
    sat = max(0.0, min(2.0, float(cfg['saturation'])))
    sp_q = round(clamp(float(cfg['split_strength'])) * 50.0) / 50.0
    lf_q = round(clamp(float(cfg['black_lift'])) * 100.0) / 100.0
    wr_q = round(max(0.0, min(0.8, float(cfg['white_roll']))) * 50.0) / 50.0
    sh_hex = cfg['shadows'].upper() if isinstance(cfg['shadows'], str) else None
    hi_hex = cfg['highlights'].upper() if isinstance(cfg['highlights'], str) else None

    if (t_q == 0.0 and ti_q == 0.0 and ex_q == 0.0 and co_q == 1.0
            and abs(sat - 1.0) < 1e-3 and sp_q == 0.0 and lf_q == 0.0 and wr_q == 0.0):
        return

    d.surface.flushAndSubmit()
    lut_b, lut_g, lut_r = _grade_luts(t_q, ti_q, ex_q, co_q, sh_hex, hi_hex, sp_q, lf_q, wr_q)
    d.pix[:, :, 0] = lut_b[d.pix[:, :, 0]]
    d.pix[:, :, 1] = lut_g[d.pix[:, :, 1]]
    d.pix[:, :, 2] = lut_r[d.pix[:, :, 2]]

    if abs(sat - 1.0) >= 1e-3:
        b = d.pix[:, :, 0].astype(np.int16)
        g = d.pix[:, :, 1].astype(np.int16)
        r = d.pix[:, :, 2].astype(np.int16)
        luma = (r * 77 + g * 150 + b * 29) >> 8
        k = int(round((sat - 1.0) * 256.0))
        d.pix[:, :, 0] = np.clip(b + (((b - luma) * k) >> 8), 0, 255).astype(np.uint8)
        d.pix[:, :, 1] = np.clip(g + (((g - luma) * k) >> 8), 0, 255).astype(np.uint8)
        d.pix[:, :, 2] = np.clip(r + (((r - luma) * k) >> 8), 0, 255).astype(np.uint8)


def halation(d, *, threshold: float = 0.72, radius: float = 18.0,
             strength: float = 0.38, col: str = 'FF5A36', scale_div: int = 6):
    """Apply filmic warm red-orange highlight halation using a fast downscaled Skia blur + `kScreen` composite."""
    s = clamp(strength)
    if s <= 0.001 or radius <= 0.1:
        return
    d.surface.flushAndSubmit()
    step = max(2, int(scale_div))
    sub = d.pix[::step, ::step]
    sh, sw = sub.shape[:2]
    if sw < 2 or sh < 2:
        return

    luma = (
        sub[:, :, 2].astype(np.float32) * 0.299
        + sub[:, :, 1].astype(np.float32) * 0.587
        + sub[:, :, 0].astype(np.float32) * 0.114
    ) / 255.0
    thr = clamp(threshold)
    excess = np.clip((luma - thr) / max(0.05, 1.0 - thr), 0.0, 1.0) ** 1.35
    if float(excess.max()) <= 0.002:
        return

    hr, hg, hb = _hex_rgb(col)
    hi = np.empty((sh, sw, 4), dtype=np.uint8)
    # Blend warm halation tint with local highlight color for natural film bloom.
    hi[:, :, 2] = np.clip((0.68 * hr + 0.32 * sub[:, :, 2]) * excess, 0, 255).astype(np.uint8)
    hi[:, :, 1] = np.clip((0.68 * hg + 0.32 * sub[:, :, 1]) * excess, 0, 255).astype(np.uint8)
    hi[:, :, 0] = np.clip((0.68 * hb + 0.32 * sub[:, :, 0]) * excess, 0, 255).astype(np.uint8)
    hi[:, :, 3] = 255

    src_im = sk.Image.fromarray(hi, colorType=sk.kBGRA_8888_ColorType, alphaType=sk.kOpaque_AlphaType)
    sigma = max(0.8, float(radius) * (d.w / 1600.0) / step)
    scratch = _scratch(sw, sh)
    sc = scratch.getCanvas()
    sc.clear(0)
    sc.drawImage(src_im, 0, 0, _SAMP0, sk.Paint(ImageFilter=sk.ImageFilters.Blur(sigma, sigma)))
    glow_im = scratch.makeImageSnapshot()

    d.c.save()
    try:
        d.c.resetMatrix()
        p = sk.Paint(AntiAlias=True, BlendMode=sk.BlendMode.kScreen)
        p.setAlphaf(s)
        d.c.drawImageRect(glow_im, sk.Rect.MakeWH(d.w, d.h), _LINEAR, p)
    finally:
        d.c.restore()


# ---------------------------------------------------------------------------
# 5. Tactile Paper-Stock Grain & Deckle-Edge Lighting
# ---------------------------------------------------------------------------

_STOCK_PARAMS = {
    'cotton':    dict(tooth=10.5, h_fiber=6.5, v_fiber=3.2, fleck=0.0018, tint=(255, 252, 245)),
    'newsprint': dict(tooth=16.0, h_fiber=8.5, v_fiber=4.5, fleck=0.0055, tint=(246, 242, 232)),
    'coldpress': dict(tooth=18.5, h_fiber=11.0, v_fiber=9.5, fleck=0.0022, tint=(255, 253, 248)),
    'kraft':     dict(tooth=15.0, h_fiber=13.0, v_fiber=4.0, fleck=0.0070, tint=(242, 224, 198)),
    'archival':  dict(tooth=7.5,  h_fiber=4.2, v_fiber=2.6, fleck=0.0010, tint=(255, 254, 250)),
}


@lru_cache(maxsize=8)
def _paper_plate(w: int, h: int, stock: str, strength_q: float,
                 vignette_q: float, warmth_q: float, seed: int) -> sk.Image:
    if stock not in _STOCK_PARAMS:
        raise KeyError(f'Unknown paper stock {stock!r}; expected one of {PAPER_STOCKS}')
    cfg = _STOCK_PARAMS[stock]
    rng = np.random.default_rng(int(seed))

    # Fine isotropic grain tooth
    tooth = rng.normal(0.0, cfg['tooth'], (h, w)).astype(np.float32)

    # Laid horizontal cellulose fibers (low-res along X, smoothly tiled/interpolated)
    hx = max(8, w // 14)
    hf_raw = rng.normal(0.0, cfg['h_fiber'], (h, hx)).astype(np.float32)
    h_idx = np.linspace(0, hx - 1, w, dtype=np.float32)
    h_lo = np.floor(h_idx).astype(np.int32)
    h_hi = np.minimum(hx - 1, h_lo + 1)
    h_frac = (h_idx - h_lo)[None, :]
    h_fib = hf_raw[:, h_lo] * (1.0 - h_frac) + hf_raw[:, h_hi] * h_frac

    # Subtle vertical weave fibers
    vy = max(8, h // 14)
    vf_raw = rng.normal(0.0, cfg['v_fiber'], (vy, w)).astype(np.float32)
    v_idx = np.linspace(0, vy - 1, h, dtype=np.float32)
    v_lo = np.floor(v_idx).astype(np.int32)
    v_hi = np.minimum(vy - 1, v_lo + 1)
    v_frac = (v_idx - v_lo)[:, None]
    v_fib = vf_raw[v_lo, :] * (1.0 - v_frac) + vf_raw[v_hi, :] * v_frac

    # Organic dark pulp flecks (newsprint / kraft / cotton)
    flecks = (rng.random((h, w), dtype=np.float32) < cfg['fleck']).astype(np.float32) * (-26.0)

    delta = (tooth + h_fib + v_fib + flecks) * strength_q

    # Smooth elliptical cinema vignette
    yy, xx = np.ogrid[:h, :w]
    r2 = ((xx / max(1.0, w - 1.0) - 0.5) * 1.85) ** 2 + ((yy / max(1.0, h - 1.0) - 0.5) * 1.85) ** 2
    vig = np.clip(1.0 - np.maximum(0.0, r2 - 0.35) * 0.58 * vignette_q, 0.42, 1.0).astype(np.float32)

    tr, tg, tb = cfg['tint']
    # Apply warmth offset gently
    tr = min(255.0, tr + warmth_q * 12.0)
    tb = max(210.0, tb - warmth_q * 18.0)

    # Neutral multiply base is 255; blend stock tint toward 255 by strength so strength=0 is identity.
    s_tint = min(1.0, strength_q * 1.15)
    br = 255.0 - (255.0 - tr) * s_tint
    bg = 255.0 - (255.0 - tg) * s_tint
    bb = 255.0 - (255.0 - tb) * s_tint

    arr = np.empty((h, w, 4), dtype=np.uint8)
    arr[:, :, 2] = np.clip((br + delta) * vig, 120, 255).astype(np.uint8)
    arr[:, :, 1] = np.clip((bg + delta) * vig, 120, 255).astype(np.uint8)
    arr[:, :, 0] = np.clip((bb + delta) * vig, 120, 255).astype(np.uint8)
    arr[:, :, 3] = 255
    return sk.Image.fromarray(arr, colorType=sk.kBGRA_8888_ColorType, alphaType=sk.kOpaque_AlphaType)


def paper_stock(d, *, stock: str = 'cotton', strength: float = 0.35, vignette: float = 0.22,
                warmth: float = 0.0, mode: str = 'multiply', seed: int = 24,
                boil_frame: int | None = None):
    """Apply cached tactile paper-stock fibers, tooth, and optical vignette in a single Skia blit.

    Pass `boil_frame=stepped_frame(t, 12)` to cycle 4 zero-copy mirror flips for stop-motion boil.
    """
    s_q = round(clamp(strength) * 40.0) / 40.0
    v_q = round(clamp(vignette) * 40.0) / 40.0
    w_q = round(max(-1.0, min(1.0, float(warmth))) * 20.0) / 20.0
    if s_q <= 0.0 and v_q <= 0.0 and w_q == 0.0:
        return
    im = _paper_plate(d.w, d.h, stock, s_q, v_q, w_q, int(seed))
    d.c.save()
    try:
        d.c.resetMatrix()
        if boil_frame is not None:
            m = int(boil_frame) % 4
            sx = -1.0 if (m & 1) else 1.0
            sy = -1.0 if (m & 2) else 1.0
            if sx < 0 or sy < 0:
                d.c.translate(d.w * 0.5, d.h * 0.5)
                d.c.scale(sx, sy)
                d.c.translate(-d.w * 0.5, -d.h * 0.5)
        p = sk.Paint(AntiAlias=False, BlendMode=_blend(mode))
        d.c.drawImage(im, 0, 0, _SAMP0, p)
    finally:
        d.c.restore()


def deckle_frame(d, *, margin: float = 24.0, roughness: float = 4.5, col: str = INK,
                 rim_col: str = IVORY, shadow_alpha: float = 0.28, rim_alpha: float = 0.24,
                 angle: float = -45.0, seed: int = 7):
    """Draw a hand-torn deckle-edge paper matte frame with directional cardstock bevel lighting."""
    m = max(4.0, float(margin))
    r = max(0.0, float(roughness))
    step = 18

    def deckle_ring(inset: float, seed_off: int = 0) -> list[tuple[float, float]]:
        x0, y0, x1, y1 = inset, inset, 1600.0 - inset, 900.0 - inset
        pts = []
        # Top edge (left -> right)
        for x in range(int(x0), int(x1), step):
            wob = r * (0.62 * sin(x * 0.041 + seed + seed_off) + 0.38 * sin(x * 0.137 + seed * 3.1))
            pts.append((float(x), y0 + wob))
        # Right edge (top -> bottom)
        for y in range(int(y0), int(y1), step):
            wob = r * (0.62 * sin(y * 0.047 + seed * 2.3 + seed_off) + 0.38 * cos(y * 0.129 + seed))
            pts.append((x1 + wob, float(y)))
        # Bottom edge (right -> left)
        for x in range(int(x1), int(x0), -step):
            wob = r * (0.62 * cos(x * 0.039 + seed * 1.7 + seed_off) + 0.38 * sin(x * 0.143 + seed * 2.1))
            pts.append((float(x), y1 + wob))
        # Left edge (bottom -> top)
        for y in range(int(y1), int(y0), -step):
            wob = r * (0.62 * cos(y * 0.043 + seed * 4.1 + seed_off) + 0.38 * sin(y * 0.131 + seed * 1.9))
            pts.append((x0 + wob, float(y)))
        return pts

    inner = deckle_ring(m)
    path = sk.Path()
    path.setFillType(sk.PathFillType.kEvenOdd)
    path.addRect(sk.Rect.MakeXYWH(-40, -40, 1680, 980))
    path.moveTo(*inner[0])
    for pt in inner[1:]:
        path.lineTo(*pt)
    path.close()

    # Soft cast drop shadow from the torn paper mat onto the art beneath.
    if shadow_alpha > 0.001:
        rad = radians(angle)
        sdx, sdy = cos(rad) * 7.0, sin(rad) * 7.0
        sh_p = sk.Paint(AntiAlias=True, BlendMode=sk.BlendMode.kMultiply)
        sh_p.setColor(color(INK, shadow_alpha))
        sh_p.setImageFilter(sk.ImageFilters.Blur(5.0, 5.0))
        d.c.save()
        try:
            d.c.translate(sdx, sdy)
            d.c.drawPath(path, sh_p)
        finally:
            d.c.restore()

    # Main torn matte frame
    d.c.drawPath(path, sk.Paint(AntiAlias=True, Color=color(col, 1.0)))

    # Raking cardstock bevel highlight along the torn edge
    if rim_alpha > 0.001:
        edge = sk.Path()
        edge.moveTo(*inner[0])
        for pt in inner[1:]:
            edge.lineTo(*pt)
        edge.close()
        rad = radians(angle)
        d.c.save()
        try:
            d.c.translate(-cos(rad) * 1.6, -sin(rad) * 1.6)
            d.c.drawPath(edge, ink_paint(rim_col, rim_alpha, width=2.4, mode='screen'))
        finally:
            d.c.restore()


# ---------------------------------------------------------------------------
# 6. Stop-Motion "On Twos", Directional Raking/Rim Light & Gate Weave
# ---------------------------------------------------------------------------

_smooth = ContextVar("smooth_motion", default=False)


def is_smooth():
    return _smooth.get()


@contextmanager
def smooth_motion():
    """Keep shot transforms continuous, including nested custom shots and transitions."""
    token = _smooth.set(True)
    try:
        yield
    finally:
        _smooth.reset(token)


def smooth_draw(draw):
    """Wrap a film callback once, whether invoked directly or via the CLI."""
    if getattr(draw, '_rt_smooth', False):
        return draw
    wrapped = smooth_motion()(draw)
    wrapped._rt_smooth = True
    return wrapped


def stepped_frame(t: float, fps: float = 12.0) -> int:
    """Return deterministic integer stop-motion step index at `fps` (e.g. 12 or 15 fps on-twos)."""
    if fps <= 0:
        return int(floor(t * FPS + 1e-6))
    return int(floor(float(t) * float(fps) + 1e-6))


def stepped_t(t: float, fps: float = 12.0, *, phase: float = 0.0) -> float:
    """Quantize continuous time `t` onto a stop-motion grid (`fps=12` or `15` inside a 30 fps render)."""
    if fps <= 0 or _smooth.get():
        return float(t)
    step = 1.0 / float(fps)
    idx = floor((float(t) - float(phase)) * float(fps) + 1e-6)
    return idx * step + float(phase)


def stepped_q(q: float, frames: int, *, fps: float = 12.0, source_fps: int = FPS) -> float:
    """Quantize normalized shot progress `q` in [0, 1] to `fps` while preserving exact 0.0 and 1.0 endpoints."""
    q = clamp(q)
    if q <= 0.0 or q >= 1.0 or fps <= 0 or frames <= 1 or _smooth.get():
        return q
    duration = max(1, int(frames) - 1) / float(source_fps)
    n_steps = max(1, int(round(duration * float(fps))))
    return clamp(floor(q * n_steps + 1e-6) / n_steps)


@contextmanager
def paper_boil(d, t: float, *, fps: float = 12.0, pos_px: float = 1.1,
               angle_deg: float = 0.25, scale_var: float = 0.004,
               pivot: tuple[float, float] = (800.0, 450.0), seed: int = 1):
    """Apply subtle stop-motion cutout registration jitter ('on twos' paper boil) inside smooth camera dollies."""
    if fps <= 0 or _smooth.get():
        # stepped_frame(t, 0) returns the output frame index. Using it as
        # the random seed would actually increase jitter when disabling boil.
        yield stepped_frame(t, 0)
        return
    idx = stepped_frame(t, fps)
    k = idx * 17 + int(seed) * 53
    dx = (rand(k) * 2.0 - 1.0) * float(pos_px)
    dy = (rand(k + 7) * 2.0 - 1.0) * float(pos_px)
    ang = (rand(k + 19) * 2.0 - 1.0) * float(angle_deg)
    sc = 1.0 + (rand(k + 31) * 2.0 - 1.0) * float(scale_var)
    px, py = pivot
    d.c.save()
    try:
        d.c.translate(px + dx, py + dy)
        if ang:
            d.c.rotate(ang)
        if sc != 1.0:
            d.c.scale(sc, sc)
        d.c.translate(-px, -py)
        yield idx
    finally:
        d.c.restore()


def raking_light(d, *, angle: float = -35.0, col: str = 'FFE6B6', shadow_col: str = INK,
                 light_alpha: float = 0.16, shadow_alpha: float = 0.18,
                 focus: tuple[float, float] | None = None):
    """Sweep directional raking light (`kScreen`) and opposite-side falloff (`kMultiply`) across the stage."""
    la = clamp(light_alpha)
    sa = clamp(shadow_alpha)
    if la <= 0.001 and sa <= 0.001:
        return
    cx, cy = focus if focus is not None else (800.0, 450.0)
    rad = radians(angle)
    vx, vy = cos(rad) * 980.0, sin(rad) * 980.0
    p0 = (cx - vx, cy - vy)
    p1 = (cx + vx, cy + vy)
    full = sk.Rect.MakeXYWH(-40, -40, 1680, 980)

    if sa > 0.001:
        sh_grad = sk.GradientShader.MakeLinear(
            [p0, p1],
            [color(shadow_col, 0.0), color(shadow_col, sa * 0.35), color(shadow_col, sa)],
            [0.0, 0.55, 1.0],
        )
        p_sh = sk.Paint(AntiAlias=True, Shader=sh_grad, BlendMode=sk.BlendMode.kMultiply)
        d.c.drawRect(full, p_sh)

    if la > 0.001:
        li_grad = sk.GradientShader.MakeLinear(
            [p0, p1],
            [color(col, la), color(col, la * 0.30), color(col, 0.0)],
            [0.0, 0.48, 1.0],
        )
        p_li = sk.Paint(AntiAlias=True, Shader=li_grad, BlendMode=sk.BlendMode.kScreen)
        d.c.drawRect(full, p_li)


@lru_cache(maxsize=48)
def _rim_plate(src_path: str, w0: int, angle_q: float, rim_hex: str, rim_px_q: float, blur_q: float):
    """Pre-compute directional silhouette rim-light edge mask using Skia `kDstOut`."""
    pic = sk.Image.open(src_path)
    if pic is None:
        raise ValueError(src_path)
    w = max(2, round(w0))
    h = max(2, round(w * pic.height() / pic.width()))
    pad = round(4 * blur_q + abs(rim_px_q) + 4)
    surf = sk.Surface(w + 2 * pad, h + 2 * pad)
    c = surf.getCanvas()
    c.clear(0)
    rad = radians(angle_q)
    # Light comes from `angle_q`; shift cutout away from light to leave lit silhouette rim.
    ox = -cos(rad) * rim_px_q
    oy = -sin(rad) * rim_px_q
    dst = sk.Rect.MakeXYWH(pad, pad, w, h)
    cubic = sk.SamplingOptions(sk.CubicResampler.Mitchell())

    fill_p = sk.Paint(AntiAlias=True)
    fill_p.setColorFilter(sk.ColorFilters.Blend(color(rim_hex), sk.BlendMode.kSrcIn))
    if blur_q > 0.0:
        fill_p.setImageFilter(sk.ImageFilters.Blur(blur_q, blur_q))
    c.drawImageRect(pic, dst, cubic, fill_p)

    cut_p = sk.Paint(AntiAlias=True, BlendMode=sk.BlendMode.kDstOut)
    c.drawImageRect(pic, sk.Rect.MakeXYWH(pad + ox, pad + oy, w, h), cubic, cut_p)
    return surf.makeImageSnapshot(), w, h, pad


def rim_light_cut(d, file, x: float, y: float, width: float, *, angle: float = -45.0,
                  rim_col: str = 'FFF0D3', rim_px: float = 3.0, rim_alpha: float = 0.72,
                  mode: str = 'screen', pin=(0.5, 0.5), cut_angle: float = 0.0,
                  alpha: float = 1.0, blur: float = 0.0, shadow: float = 0.0,
                  tint=None, nominal=None):
    """Draw a paper-cut plate plus a cached directional raking rim highlight along its lit silhouette edge."""
    if alpha <= 0 or width <= 0:
        return
    cut(d, file, x, y, width, pin=pin, angle=cut_angle, alpha=alpha,
        blur=blur, shadow=shadow, tint=tint, nominal=nominal)
    ra = clamp(rim_alpha * alpha)
    if ra <= 0.001 or rim_px <= 0.1:
        return
    src = Path(file)
    if not src.suffix:
        src = press.ASSETS / 'plates' / (str(file) + '.png')
    scale = d.w / (900.0 if d.h > d.w else 1600.0)
    w0 = max(2, round((nominal or width) * scale))
    angle_q = round((float(angle) - float(cut_angle)) / 5.0) * 5.0
    rim_px_q = max(0.8, round(float(rim_px) * scale * 2.0) / 2.0)
    blur_q = round(max(0.4, float(blur) * scale) * 2.0) / 2.0
    rim_hex = f'{rim_col:06X}' if isinstance(rim_col, int) else str(rim_col).upper()
    rim_im, rw, rh, rpad = _rim_plate(str(src.resolve()), w0, angle_q, rim_hex, rim_px_q, blur_q)
    with d.group(x, y, width / rw, cut_angle):
        p = sk.Paint(AntiAlias=True, BlendMode=_blend(mode))
        p.setAlphaf(ra)
        d.c.drawImage(rim_im, -rw * pin[0] - rpad, -rh * pin[1] - rpad, SAMPLE, p)


@contextmanager
def gate_weave(d, t: float, *, amp_x: float = 0.75, amp_y: float = 0.55,
               roll_deg: float = 0.04, flicker: float = 0.0, fps: float = 24.0, seed: int = 11):
    """Apply subtle 16/35mm mechanical film gate weave (with automatic edge overscan) & optional flicker."""
    if _smooth.get():
        yield (0.0, 0.0, 0.0)
        return
    idx = stepped_frame(t, fps) if fps > 0 else t * FPS
    # Combine gentle low-frequency mechanical sway with subtle per-gate step micro-drift.
    h1 = rand(int(floor(idx)) * 13 + int(seed) * 41) * 2.0 - 1.0
    h2 = rand(int(floor(idx)) * 29 + int(seed) * 19 + 5) * 2.0 - 1.0
    h3 = rand(int(floor(idx)) * 37 + int(seed) * 7 + 11) * 2.0 - 1.0
    dx = float(amp_x) * (0.55 * sin(t * 2.7 + seed) + 0.45 * h1)
    dy = float(amp_y) * (0.55 * cos(t * 3.3 + seed * 1.7) + 0.45 * h2)
    roll = float(roll_deg) * (0.60 * sin(t * 1.9 + seed * 2.3) + 0.40 * h3)
    overscan = 1.0 + max(abs(amp_x) / 760.0, abs(amp_y) / 420.0) + abs(roll_deg) * 0.012 + 0.002

    d.c.save()
    try:
        d.c.translate(800.0 + dx, 450.0 + dy)
        if roll:
            d.c.rotate(roll)
        d.c.scale(overscan, overscan)
        d.c.translate(-800.0, -450.0)
        yield (dx, dy, roll)
    finally:
        d.c.restore()

    if flicker > 0.0005:
        fl = (rand(int(floor(idx)) * 47 + int(seed) * 13 + 3) * 2.0 - 1.0) * clamp(flicker)
        if fl > 0.001:
            d.c.drawRect(sk.Rect.MakeXYWH(0, 0, 1600, 900), ink_paint('FFFFFF', fl, mode='screen'))
        elif fl < -0.001:
            d.c.drawRect(sk.Rect.MakeXYWH(0, 0, 1600, 900), ink_paint(INK, -fl, mode='multiply'))


def printshop_finish(d, t: float = 0.0, *, preset: str | dict | None = None,
                     stock: str = 'cotton', grain: float = 0.32, vignette: float = 0.22,
                     warmth: float = 0.0, misreg: float | tuple[float, float] = 0.0,
                     misreg_mode: str = 'riso', misreg_strength: float = 0.55,
                     halation_strength: float = 0.0, halation_col: str = 'FF5A36',
                     halftone_alpha: float = 0.0, halftone_style: str = 'dot',
                     halftone_shadow_only: bool = True, boil_fps: float = 0.0,
                     seed: int = 24):
    """One-call cinematic printshop finisher replacing `press.finish(d)`.

    Applies in optical order: 3-act color grade -> ink misregistration -> filmic halation ->
    optional halftone screen -> tactile paper stock & vignette.
    """
    if preset is not None:
        color_grade(d, preset=preset)
    if isinstance(misreg, (tuple, list)):
        mdx, mdy = float(misreg[0]), float(misreg[1])
    else:
        mdx, mdy = float(misreg), float(misreg) * 0.5
    if mdx or mdy:
        misregister(d, mdx, mdy, mode=misreg_mode, strength=misreg_strength)
    if halation_strength > 0.001:
        halation(d, strength=halation_strength, col=halation_col)
    if halftone_alpha > 0.001:
        halftone_screen(d, style=halftone_style, alpha=halftone_alpha,
                        shadow_only=halftone_shadow_only)
    boil_idx = stepped_frame(t, boil_fps) if boil_fps and boil_fps > 0 and not _smooth.get() else None
    paper_stock(d, stock=stock, strength=grain, vignette=vignette,
                warmth=warmth, seed=seed, boil_frame=boil_idx)


def clear_caches():
    """Clear internal cached plates/LUTs/scratch surfaces (useful between episodes or in tests)."""
    _halftone_plate.cache_clear()
    _halftone_grad_plate.cache_clear()
    _grade_luts.cache_clear()
    _paper_plate.cache_clear()
    _rim_plate.cache_clear()
    _radial_edge_weight.cache_clear()
    _SCRATCH_SURFACES.clear()

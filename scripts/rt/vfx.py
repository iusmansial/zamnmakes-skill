"""Cinema VFX & Audio-Reactive Engine: real WAV amplitude/onset/band reactivity, organic printshop
transitions (ink bleed, watercolor wash, 3D origami fold, burn-through, whip-pan), volumetric
parallax fog, depth-stratified ember/ash/snow storms, lightning exposure bloom, anamorphic/printshop
bokeh, split-diopter focus, and DioramaCam rack-focus integration. Pure Skia + NumPy + SoundFile.
"""
from functools import lru_cache
from inspect import signature
from math import atan2, cos, exp, floor, hypot, pi, radians, sin
from pathlib import Path
import numpy as np
import skia as sk
import soundfile as sf

from .draw import clamp, color, ease, lerp
from .diorama import DioramaCam
from .grade import _blend, _hex_rgb, _scratch, ink_paint, is_smooth
from .press import INK, IVORY, RED
from .printshop import rand

_SAMP0 = sk.SamplingOptions()
_LINEAR = sk.SamplingOptions(sk.FilterMode.kLinear)

VFX_TRANSITIONS = ('ink_bleed', 'watercolor_wash', 'origami_fold', 'burn_through', 'whip_pan')
STORM_KINDS = ('embers', 'ash', 'snow')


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
# 1. Real Audio-Envelope Reactivity (SoundFile + NumPy)
# ---------------------------------------------------------------------------

def _smooth_ar(values: np.ndarray, hop_s: float, attack_ms: float, release_ms: float) -> np.ndarray:
    """Asymmetric one-pole attack/release smoother (deterministic, zero NaN)."""
    n = len(values)
    if n == 0:
        return np.zeros(0, dtype=np.float32)
    a_att = exp(-hop_s / max(1e-4, attack_ms * 1e-3))
    a_rel = exp(-hop_s / max(1e-4, release_ms * 1e-3))
    out = np.empty(n, dtype=np.float32)
    cur = 0.0
    for i in range(n):
        x = float(values[i])
        coeff = a_att if x > cur else a_rel
        cur = coeff * cur + (1.0 - coeff) * x
        out[i] = cur
    return out


def _normalize_curve(arr: np.ndarray, percentile: float = 98.0, floor_eps: float = 1e-5) -> np.ndarray:
    if len(arr) == 0:
        return np.zeros(0, dtype=np.float32)
    ref = float(np.percentile(arr, percentile))
    peak = float(arr.max())
    denom = max(ref, peak * 0.5)
    if denom <= floor_eps or not np.isfinite(denom):
        return np.zeros(len(arr), dtype=np.float32)
    return np.clip(arr / denom, 0.0, 1.0).astype(np.float32)


class AudioEnvelope:
    """Cached amplitude, onset-flux, and 3-band FFT envelope extractor for audio-reactive VFX."""

    def __init__(self, samples: np.ndarray, sr: int, *, hop_ms: float = 10.0,
                 smooth_ms: float = 55.0, attack_ms: float = 12.0,
                 release_ms: float = 95.0, bands: bool = False):
        arr = np.asarray(samples, dtype=np.float32)
        if arr.ndim == 2:
            mono = arr.mean(axis=1)
        else:
            mono = arr.reshape(-1)
        self.sr = max(1, int(sr))
        self.hop_s = max(0.002, float(hop_ms) * 1e-3)
        self.attack_ms = float(attack_ms)
        self.release_ms = max(float(release_ms), float(smooth_ms))
        self.duration = len(mono) / float(self.sr)
        self._mono = mono

        hop = max(1, int(round(self.sr * self.hop_s)))
        n_hops = len(mono) // hop
        if n_hops <= 0:
            self.times = np.zeros(1, dtype=np.float32)
            self.rms = np.zeros(1, dtype=np.float32)
            self.onset = np.zeros(1, dtype=np.float32)
            self._bands: dict[str, np.ndarray] = {
                'low': np.zeros(1, dtype=np.float32),
                'mid': np.zeros(1, dtype=np.float32),
                'high': np.zeros(1, dtype=np.float32),
            }
            return

        frames = mono[: n_hops * hop].reshape(n_hops, hop)
        raw_rms = np.sqrt(np.maximum(0.0, np.mean(frames * frames, axis=1))).astype(np.float32)
        self.times = (np.arange(n_hops, dtype=np.float32) + 0.5) * np.float32(hop / self.sr)
        self.hop_s = hop / float(self.sr)

        rms_norm = _normalize_curve(raw_rms, 98.0)
        self.rms = _smooth_ar(rms_norm, self.hop_s, self.attack_ms, self.release_ms)

        # Fast positive energy flux for transient/onset detection (drums, plosives, impacts)
        fast = _smooth_ar(rms_norm, self.hop_s, 4.0, 28.0)
        flux = np.maximum(0.0, np.diff(fast, prepend=fast[0])).astype(np.float32)
        self.onset = _normalize_curve(flux, 98.5)
        self._bands = {}
        if bands:
            self._ensure_bands()

    def _ensure_bands(self):
        if self._bands:
            return
        n_hops = len(self.times)
        if n_hops <= 1 or len(self._mono) < 64:
            z = np.zeros(max(1, n_hops), dtype=np.float32)
            self._bands = {'low': z, 'mid': z, 'high': z}
            return
        # Decimate down to ~12 kHz (Nyquist 6 kHz covers bass, full voice formants, and percussion)
        decim = max(1, self.sr // 12000)
        m = np.ascontiguousarray(self._mono[::decim], dtype=np.float32)
        sr_d = self.sr / float(decim)
        win = 256
        if len(m) < win:
            m = np.pad(m, (0, win - len(m)))
        step = max(1, int(round(sr_d * self.hop_s * 2.0)))
        n_win = max(1, (len(m) - win) // step + 1)
        s0 = m.strides[0]
        wins = np.lib.stride_tricks.as_strided(m, shape=(n_win, win), strides=(step * s0, s0))
        hann = np.hanning(win).astype(np.float32)
        spec = np.abs(np.fft.rfft(wins * hann, axis=1)).astype(np.float32)
        freqs = np.fft.rfftfreq(win, 1.0 / sr_d)
        win_t = (np.arange(n_win, dtype=np.float32) * step + win * 0.5) / np.float32(sr_d)

        def _band(lo_hz: float, hi_hz: float) -> np.ndarray:
            sel = (freqs >= lo_hz) & (freqs < hi_hz)
            if not np.any(sel):
                return np.zeros(n_hops, dtype=np.float32)
            raw = spec[:, sel].mean(axis=1)
            interp = np.interp(self.times, win_t, raw).astype(np.float32)
            return _smooth_ar(_normalize_curve(interp, 98.0), self.hop_s, self.attack_ms, self.release_ms)

        self._bands = {
            'low': _band(20.0, 250.0),
            'mid': _band(250.0, 2200.0),
            'high': _band(2200.0, sr_d * 0.5 + 1.0),
        }

    @classmethod
    def from_array(cls, samples: np.ndarray, sr: int = 48000, **kwargs) -> 'AudioEnvelope':
        return cls(samples, sr, **kwargs)

    @classmethod
    def from_wav(cls, path, *, hop_ms: float = 10.0, smooth_ms: float = 55.0,
                 attack_ms: float = 12.0, release_ms: float = 95.0,
                 bands: bool = False) -> 'AudioEnvelope':
        return audio_envelope(
            path, hop_ms=hop_ms, smooth_ms=smooth_ms,
            attack_ms=attack_ms, release_ms=release_ms, bands=bands,
        )

    def _series(self, band: str) -> np.ndarray:
        if band == 'rms':
            return self.rms
        if band == 'onset':
            return self.onset
        if band in ('low', 'mid', 'high'):
            self._ensure_bands()
            return self._bands[band]
        raise KeyError(f'Unknown audio band {band!r}; expected rms, onset, low, mid, or high')

    def level(self, t: float, *, band: str = 'rms', gain: float = 1.0,
              floor: float = 0.0, power: float = 1.0) -> float:
        """O(1) linearly interpolated energy level at time `t` seconds in [0, 1]."""
        if len(self.times) == 0 or t < 0.0 or t > self.duration + self.hop_s:
            return clamp(floor)
        series = self._series(band)
        val = float(np.interp(float(t), self.times, series, left=0.0, right=0.0))
        val = max(0.0, val)
        if power != 1.0:
            val = val ** float(power)
        return clamp(float(floor) + val * float(gain))

    def onset_pulse(self, t: float, *, decay: float = 0.18, threshold: float = 0.22) -> float:
        """Decaying transient pulse in [0, 1] triggered by recent onsets prior to `t`."""
        if len(self.times) == 0 or decay <= 1e-4 or t < 0.0:
            return 0.0
        hi_idx = int(np.searchsorted(self.times, float(t), side='right'))
        lo_t = max(0.0, float(t) - float(decay) * 4.5)
        lo_idx = int(np.searchsorted(self.times, lo_t, side='left'))
        if hi_idx <= lo_idx:
            return 0.0
        seg_v = self.onset[lo_idx:hi_idx]
        seg_t = self.times[lo_idx:hi_idx]
        active = seg_v >= float(threshold)
        if not np.any(active):
            return 0.0
        dt = np.maximum(0.0, float(t) - seg_t[active])
        decayed = seg_v[active] * np.exp(-dt / float(decay))
        return clamp(float(decayed.max()))

    def peaks(self, *, threshold: float = 0.45, min_gap: float = 0.25,
              band: str = 'onset') -> list[float]:
        """Return timestamps (seconds) of local energy/onset peaks separated by at least `min_gap`."""
        s = self._series(band)
        n = len(s)
        if n < 3:
            return []
        thr = float(threshold)
        out: list[float] = []
        last_t = -1e9
        for i in range(1, n - 1):
            v = float(s[i])
            if v >= thr and v >= float(s[i - 1]) and v >= float(s[i + 1]):
                ti = float(self.times[i])
                if ti - last_t >= float(min_gap):
                    out.append(round(ti, 4))
                    last_t = ti
        return out


@lru_cache(maxsize=16)
def _load_envelope_cached(resolved_path: str, mtime_ns: int, size: int,
                          hop_ms: float, smooth_ms: float, attack_ms: float,
                          release_ms: float, bands: bool) -> AudioEnvelope:
    data, sr = sf.read(resolved_path, always_2d=True, dtype='float32')
    return AudioEnvelope(
        data, sr, hop_ms=hop_ms, smooth_ms=smooth_ms,
        attack_ms=attack_ms, release_ms=release_ms, bands=bands,
    )


def audio_envelope(path, *, hop_ms: float = 10.0, smooth_ms: float = 55.0,
                   attack_ms: float = 12.0, release_ms: float = 95.0,
                   bands: bool = False) -> AudioEnvelope:
    """Load and cache an `AudioEnvelope` from any WAV file (voice.wav, score.wav, foley)."""
    p = Path(path).resolve()
    st = p.stat()
    return _load_envelope_cached(
        str(p), st.st_mtime_ns, st.st_size,
        round(float(hop_ms), 3), round(float(smooth_ms), 3),
        round(float(attack_ms), 3), round(float(release_ms), 3),
        bool(bands),
    )


def _sample_energy(energy_or_env, t: float, band: str = 'rms') -> float:
    if isinstance(energy_or_env, AudioEnvelope):
        return energy_or_env.level(t, band=band)
    return clamp(float(energy_or_env))


def audio_bloom(d, x: float, y: float, energy_or_env, t: float = 0.0, *,
                band: str = 'rms', radius: float = 280.0, col: str = 'FFB734',
                core: str = 'FFF8DA', alpha: float = 0.55, mode: str = 'screen'):
    """Luminous optical bloom driven by live audio energy (or scalar in [0, 1])."""
    e = _sample_energy(energy_or_env, t, band=band)
    a = clamp(alpha) * e
    if a <= 0.002 or radius <= 1.0:
        return
    r = float(radius) * (0.58 + 0.55 * ease(e))
    outer_sh = sk.GradientShader.MakeRadial(
        (x, y), r * 1.25,
        [color(col, a * 0.65), color(col, a * 0.22), color(col, 0.0)],
        [0.0, 0.45, 1.0],
    )
    d.c.drawCircle(x, y, r * 1.25, ink_paint(outer_sh, 1.0, mode=mode))
    core_sh = sk.GradientShader.MakeRadial(
        (x, y), r * 0.52,
        [color(core, a * 0.92), color(core, a * 0.30), color(core, 0.0)],
        [0.0, 0.48, 1.0],
    )
    d.c.drawCircle(x, y, r * 0.52, ink_paint(core_sh, 1.0, mode=mode))


def audio_ripples(d, x: float, y: float, t: float, energy_or_env, *,
                  band: str = 'rms', count: int = 4, max_radius: float = 460.0,
                  col: str = IVORY, accent: str = RED, width: float = 4.0,
                  alpha: float = 0.62, mode: str = 'screen'):
    """Concentric ink/light ripples whose stroke weight, expansion, and accent pulse with audio."""
    e = _sample_energy(energy_or_env, t, band=band)
    base_a = clamp(alpha) * (0.25 + 0.75 * e)
    if base_a <= 0.002 or count <= 0:
        return
    for j in range(int(count)):
        phase = (t * 0.48 + j / float(count)) % 1.0
        r = max(4.0, float(max_radius) * (0.14 + 0.86 * phase) * (0.85 + 0.25 * e))
        ring_a = base_a * (1.0 - phase) * (0.55 + 0.45 * e)
        w = max(1.0, float(width) * (1.25 - 0.65 * phase) * (0.75 + 0.85 * e))
        c_use = accent if (j == 0 and e > 0.45) else col
        d.c.drawCircle(x, y, r, ink_paint(c_use, ring_a, width=w, mode=mode))


def audio_ink_pulse(d, t: float, energy_or_env, *, band: str = 'onset',
                    center: tuple[float, float] = (800.0, 450.0), radius: float = 300.0,
                    col: str = RED, style: str = 'ring', alpha: float = 0.55, seed: int = 5):
    """Organic hand-drawn ink pulse ('ring', 'burst', or 'halo') synced to vocal or score transients."""
    e = _sample_energy(energy_or_env, t, band=band)
    a = clamp(alpha) * (0.15 + 0.85 * e)
    if a <= 0.002 or radius <= 1.0:
        return
    cx, cy = center
    r0 = float(radius) * (0.78 + 0.36 * e)

    if style == 'burst':
        rays = 28
        for j in range(rays):
            ang = j * (2.0 * pi / rays) + 0.08 * sin(t * 2.0 + seed)
            k = 0.45 + 0.55 * rand(j * 19 + seed)
            r_in = r0 * (0.48 + 0.14 * k)
            r_out = r0 * (0.72 + 0.65 * e * k)
            p = ink_paint(col, a * (0.45 + 0.55 * k), width=2.2 + 4.0 * e * k, mode='multiply')
            d.c.drawLine(cx + cos(ang) * r_in, cy + sin(ang) * r_in,
                         cx + cos(ang) * r_out, cy + sin(ang) * r_out, p)
        return

    if style == 'halo':
        sh = sk.GradientShader.MakeRadial(
            (cx, cy), r0 * 1.25,
            [color(col, 0.0), color(col, a * 0.52), color(col, 0.0)],
            [0.35, 0.72, 1.0],
        )
        d.c.drawCircle(cx, cy, r0 * 1.25, ink_paint(sh, 1.0, mode='multiply'))

    # Default 'ring' (and crisp rim for 'halo'): hand-wobbled risograph ink loop
    segs = 72
    path = sk.Path()
    for i in range(segs + 1):
        ang = (i / float(segs)) * 2.0 * pi
        wob = (
            1.0
            + (0.04 + 0.09 * e) * sin(ang * 5.0 + t * 5.5 + seed)
            + (0.02 + 0.05 * e) * cos(ang * 11.0 - t * 3.8)
        )
        px = cx + cos(ang) * r0 * wob
        py = cy + sin(ang) * r0 * wob
        if i == 0:
            path.moveTo(px, py)
        else:
            path.lineTo(px, py)
    path.close()
    d.c.drawPath(path, ink_paint(col, a, width=3.5 + 5.0 * e, mode='multiply'))
    # Subtle misregistered second ink trace
    d.c.save()
    try:
        d.c.translate(2.5, 1.5)
        d.c.drawPath(path, ink_paint(col, a * 0.42, width=1.8 + 2.0 * e, mode='multiply'))
    finally:
        d.c.restore()


def audio_camera_breath(cam: DioramaCam, t: float, energy_or_env, *, band: str = 'rms',
                        push_amp: float = 0.018, pan_amp: float = 4.0,
                        roll_amp: float = 0.25, seed: int = 3) -> DioramaCam:
    """Return a new `DioramaCam` subtly breathing / pushing in sync with audio energy."""
    e = _sample_energy(energy_or_env, t, band=band)
    dx = float(pan_amp) * e * sin(t * 2.1 + seed)
    dy = float(pan_amp) * 0.75 * e * cos(t * 1.7 + seed * 2.3)
    dpush = float(push_amp) * e
    droll = float(roll_amp) * e * sin(t * 1.3 + seed * 3.1)
    return DioramaCam(
        x=cam.x + dx,
        y=cam.y + dy,
        push=cam.push + dpush,
        roll=cam.roll + droll,
        cx=cam.cx, cy=cam.cy, focal=cam.focal,
        dof=cam.dof, focus_z=cam.focus_z,
        dof_far=cam.dof_far, dof_near=cam.dof_near,
        focus_band=cam.focus_band,
    )


# ---------------------------------------------------------------------------
# 2. Organic Cinema Transitions & Directional Motion Blur
# ---------------------------------------------------------------------------

@lru_cache(maxsize=16)
def _organic_field(mode: str, seed: int, sw: int = 360, sh: int = 202) -> np.ndarray:
    """Cached low-res Perlin fractal heightfield in [0, 1] for organic ink/wash/burn transitions."""
    surf = sk.Surface(sw, sh)
    c = surf.getCanvas()
    c.clear(0)
    shader = sk.PerlinNoiseShader.MakeFractalNoise(0.019, 0.019, 4, float(seed))
    c.drawRect(sk.Rect.MakeWH(sw, sh), sk.Paint(Shader=shader))
    arr = surf.makeImageSnapshot().toarray(
        colorType=sk.kRGBA_8888_ColorType, alphaType=sk.kUnpremul_AlphaType,
    )
    noise = arr[:, :, 0].astype(np.float32) / 255.0
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    xn = xx / max(1.0, sw - 1.0)
    yn = yy / max(1.0, sh - 1.0)

    if mode == 'left':
        grad_f = xn
    elif mode == 'right':
        grad_f = 1.0 - xn
    elif mode == 'down':
        grad_f = yn
    elif mode == 'up':
        grad_f = 1.0 - yn
    elif mode == 'center':
        grad_f = np.hypot((xn - 0.5) * 1.6, (yn - 0.5) * 0.9) / 0.92
    elif mode == 'spots':
        # 5 deterministic organic burn/bleed origins
        dmin = np.full((sh, sw), 9.0, dtype=np.float32)
        for j in range(5):
            cx = 0.18 + 0.64 * rand(seed * 23 + j * 7)
            cy = 0.18 + 0.64 * rand(seed * 31 + j * 11 + 3)
            delay = 0.14 * rand(seed * 41 + j * 5)
            dmin = np.minimum(dmin, np.hypot((xn - cx) * 1.5, (yn - cy) * 0.9) + delay)
        grad_f = dmin / max(1e-4, float(dmin.max()))
    else:  # 'spread'
        c1 = np.hypot((xn - 0.50) * 1.5, (yn - 0.48) * 0.9)
        c2 = np.hypot((xn - 0.28) * 1.5, (yn - 0.62) * 0.9) + 0.12
        c3 = np.hypot((xn - 0.74) * 1.5, (yn - 0.36) * 0.9) + 0.16
        grad_f = np.minimum(c1, np.minimum(c2, c3)) / 0.92

    field = 0.54 * noise + 0.46 * np.clip(grad_f, 0.0, 1.0)
    lo, hi = float(field.min()), float(field.max())
    if hi - lo > 1e-5:
        field = (field - lo) / (hi - lo)
    return field.astype(np.float32)


def _alpha_image(mask_f: np.ndarray) -> sk.Image:
    sh, sw = mask_f.shape
    rgba = np.zeros((sh, sw, 4), dtype=np.uint8)
    rgba[:, :, 3] = np.clip(mask_f * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return sk.Image.fromarray(rgba, colorType=sk.kBGRA_8888_ColorType, alphaType=sk.kPremul_AlphaType)


def _tinted_mask_image(mask_f: np.ndarray, col_hex, max_alpha: float = 1.0) -> sk.Image:
    sh, sw = mask_f.shape
    r, g, b = _hex_rgb(col_hex)
    a = np.clip(mask_f * clamp(max_alpha) * 255.0 + 0.5, 0, 255).astype(np.uint8)
    a16 = a.astype(np.uint16)
    rgba = np.empty((sh, sw, 4), dtype=np.uint8)
    rgba[:, :, 0] = ((a16 * b + 128) >> 8).astype(np.uint8)
    rgba[:, :, 1] = ((a16 * g + 128) >> 8).astype(np.uint8)
    rgba[:, :, 2] = ((a16 * r + 128) >> 8).astype(np.uint8)
    rgba[:, :, 3] = a
    return sk.Image.fromarray(rgba, colorType=sk.kBGRA_8888_ColorType, alphaType=sk.kPremul_AlphaType)


def _reveal_masked(d, draw_incoming, mask_im: sk.Image):
    """Draw `draw_incoming` into an isolated layer and feather-mask it with `mask_im` via `kDstIn`."""
    d.c.saveLayer(None, None)
    try:
        _invoke(draw_incoming, d)
        d.c.save()
        try:
            d.c.resetMatrix()
            d.c.drawImageRect(
                mask_im, sk.Rect.MakeWH(d.w, d.h), _LINEAR,
                sk.Paint(BlendMode=sk.BlendMode.kDstIn),
            )
        finally:
            d.c.restore()
    finally:
        d.c.restore()


def ink_bleed(d, q: float, draw_incoming, *, col: str = INK, edge_col: str = RED,
              mode: str = 'spread', feather: float = 0.14, seed: int = 7):
    """Organic ink-bleed transition: wet sumi/riso pigment soaks outward to reveal `draw_incoming`."""
    if q <= 0.0:
        return
    if q >= 1.0:
        _invoke(draw_incoming, d)
        return
    u = ease(q)
    f = max(0.03, min(0.40, float(feather)))
    H = _organic_field(mode, int(seed))
    m = np.clip((u * (1.0 + f) - H) / f, 0.0, 1.0)
    mask_im = _alpha_image(m)

    # Capillary dark ink front just ahead of reveal + vibrant accent pigment rim
    soak = np.clip((u * (1.0 + f * 1.8) - H) / (f * 1.3), 0.0, 1.0) * (1.0 - m)
    rim = np.clip(1.0 - np.abs(m - 0.48) * 3.2, 0.0, 1.0) * (1.0 - 0.6 * u)
    soak_im = _tinted_mask_image(soak, col, 0.72)
    rim_im = _tinted_mask_image(rim, edge_col, 0.62)

    d.c.save()
    try:
        d.c.resetMatrix()
        d.c.drawImageRect(soak_im, sk.Rect.MakeWH(d.w, d.h), _LINEAR,
                          sk.Paint(BlendMode=sk.BlendMode.kMultiply))
    finally:
        d.c.restore()

    _reveal_masked(d, draw_incoming, mask_im)

    d.c.save()
    try:
        d.c.resetMatrix()
        d.c.drawImageRect(rim_im, sk.Rect.MakeWH(d.w, d.h), _LINEAR,
                          sk.Paint(BlendMode=sk.BlendMode.kMultiply))
    finally:
        d.c.restore()


def watercolor_wash(d, q: float, draw_incoming, *, wash_col: str = '164E77',
                    direction: str = 'left', wetness: float = 0.38, seed: int = 11):
    """Translucent watercolor pigment wash with scalloped wet-edge backrun revealing `draw_incoming`."""
    if q <= 0.0:
        return
    if q >= 1.0:
        _invoke(draw_incoming, d)
        return
    u = ease(q)
    H = _organic_field(direction, int(seed))
    H_fine = _organic_field('spots', int(seed) + 41)
    w_amt = clamp(wetness)
    # Soft wide wash front + scalloped wet pigment pooling along drying edge
    m = np.clip((u * 1.22 - H) / 0.22, 0.0, 1.0)
    backrun = np.clip(1.0 - np.abs(m - 0.52) * 2.6, 0.0, 1.0) * (0.55 + 0.45 * H_fine)
    wash_body = np.clip((u * 1.38 - H) / 0.30, 0.0, 1.0) * (1.0 - m * 0.65)
    mask_im = _alpha_image(m)
    wash_im = _tinted_mask_image(np.clip(wash_body * 0.45 + backrun * 0.85, 0.0, 1.0),
                                 wash_col, 0.40 + 0.52 * w_amt)

    _reveal_masked(d, draw_incoming, mask_im)

    d.c.save()
    try:
        d.c.resetMatrix()
        d.c.drawImageRect(wash_im, sk.Rect.MakeWH(d.w, d.h), _LINEAR,
                          sk.Paint(BlendMode=sk.BlendMode.kMultiply))
    finally:
        d.c.restore()


def origami_fold(d, q: float, draw_incoming, *, axis: str = 'vertical', folds: int = 2,
                 paper: str = 'F3E6CA', shadow_alpha: float = 0.42, perspective: float = 0.16):
    """3D perspective paper-fold transition using `Matrix.setPolyToPoly` hinged panels & crease shadows."""
    if q <= 0.0:
        return
    if q >= 1.0:
        _invoke(draw_incoming, d)
        return
    # Capture outgoing frame before painting live incoming scene beneath.
    out_im = d.surface.makeImageSnapshot()
    _invoke(draw_incoming, d)

    n = max(1, min(6, int(folds)))
    w, h = float(d.w), float(d.h)
    persp = clamp(perspective)

    d.c.save()
    try:
        d.c.resetMatrix()
        for k in range(n):
            stagger = (k / float(n)) * 0.22
            local_q = clamp((q - stagger) / max(0.05, 1.0 - 0.22))
            u = ease(local_q)
            if u >= 0.998:
                continue
            ang = u * pi
            cos_a = cos(ang)
            sin_a = sin(ang)
            # Avoid degenerate zero-area matrix right at 90 degrees
            eff_cos = cos_a if abs(cos_a) >= 0.015 else (0.015 if cos_a >= 0 else -0.015)

            if axis == 'horizontal':
                y0 = (h / n) * k
                ph = h / n
                y1 = y0 + ph
                src_rect = sk.Rect.MakeXYWH(0.0, y0, w, ph)
                lift = w * persp * 0.45 * sin_a
                end_y = y0 + ph * eff_cos
                # Cast drop shadow onto incoming scene beneath lifting flap
                if shadow_alpha > 0.001 and sin_a > 0.02:
                    sh_h = ph * (0.15 + 0.35 * sin_a)
                    sh_grad = sk.GradientShader.MakeLinear(
                        [(0.0, y0), (0.0, y0 + sh_h)],
                        [color(INK, shadow_alpha * sin_a), color(INK, 0.0)],
                    )
                    d.c.drawRect(sk.Rect.MakeXYWH(0.0, y0, w, sh_h),
                                 sk.Paint(Shader=sh_grad, BlendMode=sk.BlendMode.kMultiply))

                dst_pts = [(0.0, y0), (w, y0), (w - lift, end_y), (lift, end_y)]
                src_pts = [(0.0, y0), (w, y0), (w, y1), (0.0, y1)]
            else:  # 'vertical'
                x0 = (w / n) * k
                pw = w / n
                x1 = x0 + pw
                src_rect = sk.Rect.MakeXYWH(x0, 0.0, pw, h)
                lift = h * persp * 0.45 * sin_a
                end_x = x0 + pw * eff_cos
                if shadow_alpha > 0.001 and sin_a > 0.02:
                    sh_w = pw * (0.15 + 0.38 * sin_a)
                    sh_grad = sk.GradientShader.MakeLinear(
                        [(x0, 0.0), (x0 + sh_w, 0.0)],
                        [color(INK, shadow_alpha * sin_a), color(INK, 0.0)],
                    )
                    d.c.drawRect(sk.Rect.MakeXYWH(x0, 0.0, sh_w, h),
                                 sk.Paint(Shader=sh_grad, BlendMode=sk.BlendMode.kMultiply))

                dst_pts = [(x0, 0.0), (end_x, lift), (end_x, h - lift), (x0, h)]
                src_pts = [(x0, 0.0), (x1, 0.0), (x1, h), (x0, h)]

            mat = sk.Matrix()
            if not mat.setPolyToPoly(src_pts, dst_pts):
                continue

            d.c.save()
            try:
                d.c.concat(mat)
                if cos_a >= 0.0:
                    d.c.clipRect(src_rect, doAntiAlias=True)
                    d.c.drawImage(out_im, 0, 0, _LINEAR)
                    # Directional raking fold shading as sheet lifts
                    if sin_a > 0.01:
                        d.c.drawRect(src_rect, ink_paint(INK, 0.28 * sin_a, mode='multiply'))
                else:
                    # Reverse cardstock backing visible past 90 degrees
                    d.c.drawRect(src_rect, sk.Paint(AntiAlias=True, Color=color(paper, 1.0)))
                    d.c.drawRect(src_rect, ink_paint(INK, 0.22 * (1.0 - abs(cos_a)), mode='multiply'))
                    d.c.drawRect(src_rect, ink_paint(INK, 0.18, width=2.0, mode='multiply'))
            finally:
                d.c.restore()
    finally:
        d.c.restore()


def burn_through(d, q: float, draw_incoming, *, ember_col: str = 'FF6B35',
                 core_col: str = 'FFF3B0', char_col: str = '151414',
                 sparks: int = 18, seed: int = 19):
    """Organic celluloid/paper burn-through transition with charred soot edge, molten rim & rising sparks."""
    if q <= 0.0:
        return
    if q >= 1.0:
        _invoke(draw_incoming, d)
        return
    u = ease(q)
    H = _organic_field('spots', int(seed))
    # Burning hole mask (expands outward from hot spots)
    m = np.clip((u * 1.24 - H) / 0.11, 0.0, 1.0)
    # Charred dark border outside the active hole
    char_m = np.clip((u * 1.34 - H) / 0.14, 0.0, 1.0) * (1.0 - m)
    # Hot orange-red ember band right on the burning edge + white-gold core
    ember_m = np.clip(1.0 - np.abs(m - 0.50) * 3.8, 0.0, 1.0)
    core_m = np.clip(1.0 - np.abs(m - 0.52) * 7.5, 0.0, 1.0)

    mask_im = _alpha_image(m)
    char_im = _tinted_mask_image(char_m, char_col, 0.88)
    ember_im = _tinted_mask_image(ember_m, ember_col, 0.95)
    core_im = _tinted_mask_image(core_m, core_col, 0.90)

    d.c.save()
    try:
        d.c.resetMatrix()
        d.c.drawImageRect(char_im, sk.Rect.MakeWH(d.w, d.h), _LINEAR,
                          sk.Paint(BlendMode=sk.BlendMode.kMultiply))
    finally:
        d.c.restore()

    _reveal_masked(d, draw_incoming, mask_im)

    d.c.save()
    try:
        d.c.resetMatrix()
        d.c.drawImageRect(ember_im, sk.Rect.MakeWH(d.w, d.h), _LINEAR,
                          sk.Paint(BlendMode=sk.BlendMode.kScreen))
        d.c.drawImageRect(core_im, sk.Rect.MakeWH(d.w, d.h), _LINEAR,
                          sk.Paint(BlendMode=sk.BlendMode.kPlus))
    finally:
        d.c.restore()

    # Deterministic rising ember sparks along the burn transition
    if sparks > 0:
        fade = sin(u * pi)
        for j in range(int(sparks)):
            fx = rand(seed * 17 + j * 13) * 1520.0 + 40.0
            fy = rand(seed * 29 + j * 19 + 5) * 820.0 + 40.0
            life = (u * 1.6 + rand(j + 41)) % 1.0
            sx = fx + 42.0 * sin(life * 5.0 + j)
            sy = fy - 140.0 * life
            sa = fade * (1.0 - life) * 0.9
            if sa > 0.02:
                r = 2.0 + 3.5 * rand(j + 73)
                d.c.drawCircle(sx, sy, r * 2.4, ink_paint(ember_col, sa * 0.45, mode='screen'))
                d.c.drawCircle(sx, sy, r, ink_paint(core_col, sa, mode='plus'))


def motion_blur(d, *, angle: float = 0.0, strength: float = 20.0, scale_div: int = 3):
    """Apply fast directional motion blur along `angle` degrees (uses downscaled scratch Skia surface)."""
    st = max(0.0, float(strength))
    if st <= 0.4:
        return
    im = d.surface.makeImageSnapshot()
    div = max(1, int(scale_div))
    sw = max(8, d.w // div)
    sh = max(8, d.h // div)
    sigma = max(0.5, st * (d.w / 1600.0) / float(div))
    ang = float(angle) % 180.0

    # Fast axis-aligned path for horizontal (0 deg) or vertical (90 deg) whip pans
    if ang < 2.0 or ang > 178.0 or abs(ang - 90.0) < 2.0:
        horiz = (ang < 2.0 or ang > 178.0)
        sx, sy = (sigma, 0.35) if horiz else (0.35, sigma)
        s1 = _scratch(sw, sh)
        c1 = s1.getCanvas()
        c1.clear(0)
        c1.drawImageRect(im, sk.Rect.MakeWH(sw, sh), _LINEAR)
        s2 = _scratch(sw + 1, sh)  # distinct scratch slot
        c2 = s2.getCanvas()
        c2.clear(0)
        c2.drawImage(s1.makeImageSnapshot(), 0, 0, _SAMP0,
                     sk.Paint(ImageFilter=sk.ImageFilters.Blur(sx, sy)))
        blurred = s2.makeImageSnapshot()
        d.c.save()
        try:
            d.c.resetMatrix()
            d.c.drawImageRect(blurred, sk.Rect.MakeXYWH(0, 0, sw, sh),
                              sk.Rect.MakeWH(d.w, d.h), _LINEAR, None,
                              sk.Canvas.kFast_SrcRectConstraint)
        finally:
            d.c.restore()
        return

    # Arbitrary angle: rotate into horizontal axis on padded square scratch surface, blur X, rotate back
    diag = int(_ceil_int(hypot(sw, sh))) + 4
    s1 = _scratch(diag, diag)
    c1 = s1.getCanvas()
    c1.clear(0)
    c1.save()
    c1.translate(diag * 0.5, diag * 0.5)
    c1.rotate(-ang)
    c1.drawImageRect(im, sk.Rect.MakeXYWH(-sw * 0.5, -sh * 0.5, sw, sh), _LINEAR)
    c1.restore()

    s2 = _scratch(diag + 1, diag)
    c2 = s2.getCanvas()
    c2.clear(0)
    c2.drawImage(s1.makeImageSnapshot(), 0, 0, _SAMP0,
                 sk.Paint(ImageFilter=sk.ImageFilters.Blur(sigma, 0.35)))
    blurred = s2.makeImageSnapshot()

    d.c.save()
    try:
        d.c.resetMatrix()
        d.c.translate(d.w * 0.5, d.h * 0.5)
        d.c.rotate(ang)
        d.c.scale(d.w / float(sw), d.h / float(sh))
        d.c.drawImage(blurred, -diag * 0.5, -diag * 0.5, _LINEAR)
    finally:
        d.c.restore()


def _ceil_int(v: float) -> int:
    i = int(v)
    return i if v <= i else i + 1


def whip_pan(d, q: float, draw_incoming, *, angle: float = 0.0,
             strength: float = 36.0, split: float = 0.5):
    """Kinetic whip-pan transition bridging outgoing & incoming shots with velocity-matched directional blur."""
    if q <= 0.0:
        return
    if q >= 1.0:
        _invoke(draw_incoming, d)
        return
    out_im = d.surface.makeImageSnapshot()
    u = ease(q)
    sp = max(0.15, min(0.85, float(split)))
    # Smooth asymmetric velocity envelope peaking at `split`
    if u < sp:
        vel = sin((u / sp) * (pi * 0.5)) ** 1.35
    else:
        vel = sin(((1.0 - u) / (1.0 - sp)) * (pi * 0.5)) ** 1.35

    rad = radians(angle)
    ux, uy = cos(rad), sin(rad)
    # Slide outgoing out along (-ux, -uy) while incoming enters from (+ux, +uy)
    slide_dist_logical = 1600.0 * abs(ux) + 900.0 * abs(uy)
    in_dx = ux * slide_dist_logical * (1.0 - u)
    in_dy = uy * slide_dist_logical * (1.0 - u)
    out_dx_px = -ux * (d.w * abs(ux) + d.h * abs(uy)) * u
    out_dy_px = -uy * (d.w * abs(ux) + d.h * abs(uy)) * u

    # Draw incoming shifted into position
    d.c.save()
    try:
        d.c.translate(in_dx, in_dy)
        _invoke(draw_incoming, d)
    finally:
        d.c.restore()

    # Composite outgoing sliding away in physical pixels
    d.c.save()
    try:
        d.c.resetMatrix()
        d.c.drawImage(out_im, out_dx_px, out_dy_px, _LINEAR)
    finally:
        d.c.restore()

    # Apply directional velocity-matched motion blur across the combined whip seam
    if strength > 0.5 and vel > 0.03:
        motion_blur(d, angle=angle, strength=float(strength) * vel, scale_div=3)


def cinema_transition(d, name: str, q: float, draw_incoming, **kwargs):
    """Unified dispatcher for organic v6 cinema transitions (`VFX_TRANSITIONS`)."""
    dispatch = {
        'ink_bleed': ink_bleed,
        'watercolor_wash': watercolor_wash,
        'origami_fold': origami_fold,
        'burn_through': burn_through,
        'whip_pan': whip_pan,
    }
    if name not in dispatch:
        raise KeyError(f'Unknown VFX transition {name!r}; expected one of {VFX_TRANSITIONS}')
    return dispatch[name](d, q, draw_incoming, **kwargs)


# ---------------------------------------------------------------------------
# 3. Volumetric Parallax Fog & Depth-Stratified Weather Storms
# ---------------------------------------------------------------------------

@lru_cache(maxsize=12)
def _fog_bank_image(seed: int, col_hex: str, bw: int = 640, bh: int = 360) -> sk.Image:
    """Pre-bake a horizontally seamless Perlin fractal cloud/mist bank with soft vertical fade."""
    surf = sk.Surface(bw, bh)
    c = surf.getCanvas()
    c.clear(0)
    shader = sk.PerlinNoiseShader.MakeFractalNoise(
        0.011, 0.016, 4, float(seed), sk.ISize(bw, bh),
    )
    c.drawRect(sk.Rect.MakeWH(bw, bh), sk.Paint(Shader=shader))
    raw = surf.makeImageSnapshot().toarray(
        colorType=sk.kRGBA_8888_ColorType, alphaType=sk.kUnpremul_AlphaType,
    )
    n = raw[:, :, 0].astype(np.float32) / 255.0
    wisps = np.clip((n - 0.26) * 1.95, 0.0, 1.0) ** 1.15
    # Vertical smooth sine bell so top and bottom edges feather softly with zero hard band line
    yv = np.maximum(0.0, np.sin(np.linspace(0.0, pi, bh, dtype=np.float32)))[:, None] ** 0.75
    mask = wisps * yv
    return _tinted_mask_image(mask, col_hex, 1.0)


def parallax_fog(d, t: float, *, z: float = 0.5, cam_x: float = 0.0, cam_y: float = 0.0,
                 col: str = 'F5F1E9', alpha: float = 0.26, speed: float = 28.0,
                 y_band: tuple[float, float] = (420.0, 900.0), layers: int = 2,
                 mode: str = 'screen', seed: int = 3):
    """Volumetric layered fractal fog/clouds drifting seamlessly at depth `z` with camera parallax."""
    a = clamp(alpha)
    if a <= 0.002 or layers <= 0:
        return
    y0, y1 = float(y_band[0]), float(y_band[1])
    band_h = max(20.0, y1 - y0)
    col_hex = f'{col:06X}' if isinstance(col, int) else str(col).upper()
    n_layers = max(1, int(layers))
    tile_w = 1600.0

    for j in range(n_layers):
        lz = max(0.1, float(z) * (1.0 + 0.32 * j))
        im = _fog_bank_image(int(seed) + j * 17, col_hex)
        shift_x = (float(cam_x) * lz + float(t) * float(speed) * lz + j * 530.0) % tile_w
        shift_y = -float(cam_y) * lz * 0.45 + j * (band_h * 0.08)
        la = a * (0.65 + 0.35 * (j / max(1, n_layers - 1))) / (1.0 + 0.25 * (n_layers - 1))
        p = sk.Paint(AntiAlias=True, BlendMode=_blend(mode))
        p.setAlphaf(clamp(la))
        for rep in (-1, 0, 1):
            rx = rep * tile_w - shift_x
            if rx + tile_w < -20.0 or rx > 1620.0:
                continue
            d.c.drawImageRect(im, sk.Rect.MakeXYWH(rx, y0 + shift_y, tile_w, band_h), _LINEAR, p)


def weather_storm(d, t: float, *, kind: str = 'embers', z: float = 1.0, cam_x: float = 0.0,
                  count: int = 48, wind: float = 0.35, turbulence: float = 1.0,
                  col: str | None = None, accent: str | None = None, alpha: float = 0.85,
                  focus_z: float = 1.0, dof: float = 0.0, seed: int = 5):
    """Depth-stratified ember, ash, or snow storm with wind turbulence and near-lens DOF bokeh."""
    if kind not in STORM_KINDS:
        raise KeyError(f'Unknown storm kind {kind!r}; expected one of {STORM_KINDS}')
    a = clamp(alpha)
    if a <= 0.002 or count <= 0:
        return
    zf = max(0.15, float(z))
    defocus = abs(zf - float(focus_z)) * max(0.0, float(dof))
    turb = max(0.0, float(turbulence))

    if kind == 'embers':
        c_main = col or 'FF6E38'
        c_acc = accent or 'FFF2B2'
        for j in range(int(count)):
            k = int(seed) * 97 + j * 13
            rx, ry, rk = rand(k), rand(k + 31), rand(k + 67)
            speed_y = (95.0 + 185.0 * rk) * (0.55 + 0.75 * zf)
            speed_x = float(wind) * 260.0 * (0.6 + 0.8 * rk) * zf
            x = (rx * 1840.0 + t * speed_x + 48.0 * turb * sin(t * (1.8 + rk) + j) - cam_x * zf) % 1840.0 - 120.0
            y = (ry * 1080.0 - t * speed_y) % 1080.0 - 90.0
            flick = 0.55 + 0.45 * sin(t * (7.0 + 5.0 * rk) + j * 2.1)
            pa = a * (0.45 + 0.55 * rk) * flick
            r = (1.8 + 3.4 * rk) * (0.6 + 0.65 * zf) * (1.0 + 1.4 * defocus)
            if defocus > 0.35:
                sh = sk.GradientShader.MakeRadial(
                    (x, y), r * 2.6,
                    [color(c_main, pa * 0.75), color(c_main, pa * 0.25), color(c_main, 0.0)],
                    [0.0, 0.55, 1.0],
                )
                d.c.drawCircle(x, y, r * 2.6, ink_paint(sh, 1.0, mode='screen'))
            else:
                # Curved glowing tail + hot core
                tx = x - speed_x * 0.032 - 10.0 * turb * cos(t * 2.0 + j)
                ty = y + speed_y * 0.035
                d.c.drawLine(tx, ty, x, y, ink_paint(c_main, pa * 0.75, width=max(1.4, r * 0.9), mode='screen'))
                d.c.drawCircle(x, y, r * 2.1, ink_paint(c_main, pa * 0.36, mode='screen'))
                d.c.drawCircle(x, y, max(1.2, r * 0.65), ink_paint(c_acc, pa, mode='plus'))
        return

    if kind == 'ash':
        c_main = col or '383841'
        c_acc = accent or '9C9AA4'
        for j in range(int(count)):
            k = int(seed) * 89 + j * 17
            rx, ry, rk = rand(k), rand(k + 23), rand(k + 59)
            speed_y = (42.0 + 78.0 * rk) * (0.5 + 0.75 * zf)
            speed_x = float(wind) * 190.0 * (0.5 + 0.7 * rk) * zf
            x = (rx * 1820.0 + t * speed_x + 52.0 * turb * sin(t * (1.1 + rk) + j) - cam_x * zf) % 1820.0 - 110.0
            y = (ry * 1060.0 + t * speed_y) % 1060.0 - 80.0
            sz = (3.5 + 7.5 * rk) * (0.55 + 0.6 * zf)
            spin = t * (45.0 + 75.0 * rk) + j * 37.0
            squash = max(0.22, abs(cos(t * (2.2 + rk) + j)))
            pa = a * (0.38 + 0.50 * rk)
            c_use = c_acc if j % 3 == 0 else c_main
            with d.group(x, y, 1.0, spin):
                d.c.scale(1.0, squash)
                pts = [(-sz, -sz * 0.35), (sz * 0.2, -sz * 0.8), (sz, 0.0), (sz * 0.3, sz * 0.7), (-sz * 0.6, sz * 0.5)]
                path = sk.Path()
                path.moveTo(*pts[0])
                for pt in pts[1:]:
                    path.lineTo(*pt)
                path.close()
                d.c.drawPath(path, ink_paint(c_use, pa, mode='multiply' if c_use == c_main else 'normal'))
        return

    # kind == 'snow'
    c_main = col or 'F5F1E9'
    c_acc = accent or 'E2F2EC'
    for j in range(int(count)):
        k = int(seed) * 73 + j * 19
        rx, ry, rk = rand(k), rand(k + 29), rand(k + 61)
        speed_y = (75.0 + 135.0 * rk) * (0.45 + 0.85 * zf)
        speed_x = float(wind) * 240.0 * (0.55 + 0.75 * rk) * zf
        x = (rx * 1820.0 + t * speed_x + 36.0 * turb * sin(t * (1.5 + rk) + j * 1.7) - cam_x * zf) % 1820.0 - 110.0
        y = (ry * 1060.0 + t * speed_y) % 1060.0 - 80.0
        r = (2.2 + 4.8 * rk) * (0.5 + 0.75 * zf) * (1.0 + 1.35 * defocus)
        pa = a * (0.42 + 0.52 * rk) * (0.72 if defocus > 0.3 else 1.0)
        c_use = c_main if j % 2 == 0 else c_acc
        if defocus > 0.25 or zf > 1.2:
            sh = sk.GradientShader.MakeRadial(
                (x, y), r * 1.6,
                [color(c_use, pa * 0.82), color(c_use, pa * 0.30), color(c_use, 0.0)],
                [0.0, 0.58, 1.0],
            )
            d.c.drawCircle(x, y, r * 1.6, ink_paint(sh, 1.0, mode='screen'))
        else:
            d.c.drawCircle(x, y, r, ink_paint(c_use, pa, mode='screen'))


# ---------------------------------------------------------------------------
# 4. Optical Lighting, Bokeh, Split-Diopter & Rack Focus
# ---------------------------------------------------------------------------

def _fractal_bolt(p0: tuple[float, float], p1: tuple[float, float],
                  depth: int, spread: float, seed: int) -> list[tuple[float, float]]:
    pts = [p0, p1]
    disp = float(spread)
    for lvl in range(max(1, int(depth))):
        nxt = [pts[0]]
        for idx in range(len(pts) - 1):
            ax, ay = pts[idx]
            bx, by = pts[idx + 1]
            mx, my = (ax + bx) * 0.5, (ay + by) * 0.5
            dx, dy = bx - ax, by - ay
            ln = max(1e-4, hypot(dx, dy))
            nx, ny = -dy / ln, dx / ln
            off = (rand(seed * 41 + lvl * 131 + idx * 17) * 2.0 - 1.0) * disp
            nxt.append((mx + nx * off, my + ny * off))
            nxt.append((bx, by))
        pts = nxt
        disp *= 0.54
    return pts


def lightning_flash(d, t: float, at: float, *, duration: float = 0.45,
                    origin: tuple[float, float] = (960.0, 0.0),
                    target: tuple[float, float] = (720.0, 620.0),
                    branches: int = 4, bolt_col: str = 'FFFBF1',
                    glow_col: str = '739CFF', exposure: float = 0.60,
                    seed: int = 13) -> tuple[float, float, float]:
    """Double-strike branching lightning bolt + sympathetic `kScreen` exposure bloom.

    Returns `(intensity, shake_dx, shake_dy)` so callers can optionally feed shockwave jolt to `DioramaCam`.
    """
    dt = float(t) - float(at)
    dur = max(0.05, float(duration))
    if dt < 0.0 or dt > dur:
        return 0.0, 0.0, 0.0

    u = dt / dur
    # Primary strike peak around u=0.07 + secondary re-strike around u=0.38 + afterglow decay
    p1 = exp(-((u - 0.07) / 0.085) ** 2)
    p2 = 0.72 * exp(-((u - 0.36) / 0.095) ** 2)
    tail = 0.38 * exp(-max(0.0, u - 0.07) * 4.5) * (1.0 - u)
    intensity = clamp(max(p1, p2) + tail * 0.45)
    if intensity <= 0.005:
        return 0.0, 0.0, 0.0

    # Sympathetic scene overexposure bloom
    exp_a = clamp(exposure) * intensity
    if exp_a > 0.005:
        ox, oy = origin
        sh = sk.GradientShader.MakeRadial(
            (ox, oy + 120.0), 1550.0,
            [color(bolt_col, exp_a * 0.65), color(glow_col, exp_a * 0.48), color(glow_col, exp_a * 0.18)],
            [0.0, 0.45, 1.0],
        )
        d.c.drawRect(sk.Rect.MakeXYWH(-40, -40, 1680, 980), ink_paint(sh, 1.0, mode='screen'))

    # Main jagged bolt + branching forks
    main_pts = _fractal_bolt(origin, target, depth=4, spread=78.0, seed=int(seed))

    def draw_stroke(pts, width_scale: float, alpha_scale: float):
        if len(pts) < 2:
            return
        path = sk.Path()
        path.moveTo(*pts[0])
        for pt in pts[1:]:
            path.lineTo(*pt)
        # Wide glow + tight bloom + hot white core
        d.c.drawPath(path, ink_paint(glow_col, intensity * alpha_scale * 0.42, width=18.0 * width_scale, mode='screen'))
        d.c.drawPath(path, ink_paint(bolt_col, intensity * alpha_scale * 0.78, width=6.5 * width_scale, mode='screen'))
        d.c.drawPath(path, ink_paint('FFFFFF', intensity * alpha_scale, width=2.4 * width_scale, mode='plus'))

    draw_stroke(main_pts, 1.0, 1.0)
    for b in range(max(0, int(branches))):
        idx = max(2, min(len(main_pts) - 3, int(len(main_pts) * (0.22 + 0.58 * (b / max(1, branches))))))
        start_pt = main_pts[idx]
        side = -1.0 if b % 2 == 0 else 1.0
        bx = start_pt[0] + side * (95.0 + 135.0 * rand(int(seed) * 19 + b * 7))
        by = start_pt[1] + 90.0 + 160.0 * rand(int(seed) * 31 + b * 11)
        sub_pts = _fractal_bolt(start_pt, (bx, by), depth=3, spread=34.0, seed=int(seed) + 100 + b * 13)
        draw_stroke(sub_pts, 0.52, 0.72)

    shake_dx = 14.0 * intensity * sin(dt * 125.0 + seed)
    shake_dy = 9.0 * intensity * cos(dt * 107.0 + seed * 2.1)
    return intensity, shake_dx, shake_dy


def bokeh_field(d, t: float, *, count: int = 18, z: float = 1.35, focus_z: float = 1.0,
                dof: float = 1.0, cam_x: float = 0.0, shape: str = 'circle',
                anamorphic: float = 1.0, col: str = 'FFB734', accent: str = 'FF8165',
                alpha: float = 0.45, halftone: bool = True, seed: int = 9):
    """Optical/printshop bokeh discs whose size scales with `|z - focus_z| * dof`, composited with `kScreen`."""
    a = clamp(alpha)
    if a <= 0.002 or count <= 0:
        return
    zf = max(0.15, float(z))
    blur_scale = max(0.18, abs(zf - float(focus_z)) * max(0.25, float(dof)))
    anam = max(0.6, float(anamorphic))

    for j in range(int(count)):
        k = int(seed) * 67 + j * 23
        rx, ry, rk = rand(k), rand(k + 19), rand(k + 43)
        x = (rx * 1800.0 + 26.0 * sin(t * (0.45 + 0.3 * rk) + j) - cam_x * zf) % 1800.0 - 100.0
        y = (ry * 1020.0 - t * (8.0 + 14.0 * rk) * zf) % 1020.0 - 60.0
        r = (26.0 + 62.0 * rk) * min(2.4, blur_scale * (0.75 + 0.45 * zf))
        shimmer = 0.72 + 0.28 * sin(t * (1.8 + rk * 2.0) + j * 1.9)
        da = a * (0.35 + 0.65 * rk) * shimmer
        c_use = accent if j % 4 == 0 else col

        d.c.save()
        try:
            d.c.translate(x, y)
            if shape == 'oval' or anam != 1.0:
                d.c.scale(1.0 / (anam ** 0.5), anam ** 0.5)
            # Soft glowing disc body + bright spherical-aberration rim
            grad_sh = sk.GradientShader.MakeRadial(
                (0.0, 0.0), r,
                [color(c_use, da * 0.38), color(c_use, da * 0.52), color(c_use, da * 0.85), color(c_use, 0.0)],
                [0.0, 0.72, 0.90, 1.0],
            )
            if shape == 'hex':
                path = sk.Path()
                for v in range(6):
                    ang = v * pi / 3.0 + 0.26
                    px, py = cos(ang) * r, sin(ang) * r
                    if v == 0:
                        path.moveTo(px, py)
                    else:
                        path.lineTo(px, py)
                path.close()
                d.c.drawPath(path, ink_paint(grad_sh, 1.0, mode='screen'))
                d.c.drawPath(path, ink_paint(c_use, da * 0.45, width=2.2, mode='screen'))
            else:
                d.c.drawCircle(0.0, 0.0, r, ink_paint(grad_sh, 1.0, mode='screen'))

            # Optional printshop halftone stipple ring inside large discs
            if halftone and r > 32.0:
                dot_r = max(1.6, r * 0.055)
                for m in range(6):
                    ang = m * (pi / 3.0) + j * 0.4
                    d.c.drawCircle(cos(ang) * r * 0.48, sin(ang) * r * 0.48,
                                   dot_r, ink_paint(c_use, da * 0.35, mode='screen'))
        finally:
            d.c.restore()

        # Subtle horizontal anamorphic lens flare streak on hero orbs
        if anam > 1.08 and j % 3 == 0:
            streak_w = r * (1.8 + anam * 0.9)
            st_grad = sk.GradientShader.MakeLinear(
                [(x - streak_w, y), (x + streak_w, y)],
                [color(c_use, 0.0), color(c_use, da * 0.42), color(c_use, 0.0)],
                [0.0, 0.5, 1.0],
            )
            d.c.drawLine(x - streak_w, y, x + streak_w, y, ink_paint(st_grad, 1.0, width=2.8, mode='screen'))


def split_diopter(d, left_fn, right_fn, *, split_x: float = 800.0, angle: float = 0.0,
                  seam_blur: float = 12.0, seam_width: float = 88.0):
    """Split-diopter lens focus: keeps both `left_fn` and `right_fn` sharp across an optically blurred seam."""
    sx = float(split_x)
    ang = float(angle)

    def _side_clip(side: int) -> sk.Path:
        # Build oversized half-plane in split-centered coords, then rotate around (sx, 450)
        p = sk.Path()
        if side < 0:
            p.addRect(sk.Rect.MakeXYWH(-2400.0, -1800.0, 2400.0, 3600.0))
        else:
            p.addRect(sk.Rect.MakeXYWH(0.0, -1800.0, 2400.0, 3600.0))
        m = sk.Matrix()
        m.setRotate(ang)
        m.postTranslate(sx, 450.0)
        p.transform(m)
        return p

    # Render left sharp focal plane
    d.c.save()
    try:
        d.c.clipPath(_side_clip(-1), doAntiAlias=True)
        _invoke(left_fn, d)
    finally:
        d.c.restore()

    # Render right sharp focal plane
    d.c.save()
    try:
        d.c.clipPath(_side_clip(1), doAntiAlias=True)
        _invoke(right_fn, d)
    finally:
        d.c.restore()

    # Composite optically blurred diopter lens transition band along the seam
    bw = max(0.0, float(seam_width))
    sb = max(0.0, float(seam_blur))
    if bw > 2.0 and sb > 0.5:
        im = d.surface.makeImageSnapshot()
        sw, sh = max(8, d.w // 4), max(8, d.h // 4)
        s1 = _scratch(sw, sh)
        c1 = s1.getCanvas()
        c1.clear(0)
        c1.drawImageRect(im, sk.Rect.MakeWH(sw, sh), _LINEAR)
        s2 = _scratch(sw + 1, sh)
        c2 = s2.getCanvas()
        c2.clear(0)
        sigma = max(0.8, sb * (d.w / 1600.0) / 4.0)
        c2.drawImage(s1.makeImageSnapshot(), 0, 0, _SAMP0,
                     sk.Paint(ImageFilter=sk.ImageFilters.Blur(sigma, sigma)))
        blur_im = s2.makeImageSnapshot()

        # Feather blurred copy exclusively inside the seam strip using gradient kDstIn
        d.c.save()
        try:
            d.c.translate(sx, 450.0)
            if ang:
                d.c.rotate(ang)
            band = sk.Rect.MakeXYWH(-bw * 0.5, -1200.0, bw, 2400.0)
            d.c.saveLayer(band, None)
            try:
                d.c.save()
                try:
                    d.c.resetMatrix()
                    d.c.drawImageRect(blur_im, sk.Rect.MakeXYWH(0, 0, sw, sh),
                                      sk.Rect.MakeWH(d.w, d.h), _LINEAR, None,
                                      sk.Canvas.kFast_SrcRectConstraint)
                finally:
                    d.c.restore()
                mask_grad = sk.GradientShader.MakeLinear(
                    [(-bw * 0.5, 0.0), (bw * 0.5, 0.0)],
                    [color('000000', 0.0), color('000000', 0.92), color('000000', 0.0)],
                    [0.0, 0.5, 1.0],
                )
                d.c.drawRect(band, sk.Paint(Shader=mask_grad, BlendMode=sk.BlendMode.kDstIn))
            finally:
                d.c.restore()
        finally:
            d.c.restore()


def rack_focus(cam: DioramaCam, z_from: float, z_to: float, q: float, *,
               dof: float | None = None, easing: bool = True,
               quantize: float = 0.025) -> DioramaCam:
    """Return a new `DioramaCam` with smoothly animated, cache-friendly quantized `focus_z`."""
    u = ease(q) if easing else clamp(q)
    raw_z = lerp(float(z_from), float(z_to), u)
    fz = raw_z
    if quantize and quantize > 0 and not is_smooth():
        fz = round(raw_z / quantize) * quantize
    eff_dof = cam.dof if dof is None else max(0.0, float(dof))
    return DioramaCam(
        x=cam.x, y=cam.y, push=cam.push, roll=cam.roll,
        cx=cam.cx, cy=cam.cy, focal=cam.focal,
        dof=eff_dof, focus_z=fz,
        dof_far=cam.dof_far, dof_near=cam.dof_near,
        focus_band=cam.focus_band,
    )


def clear_caches():
    """Clear internal cached fields, fog banks, and WAV envelopes."""
    _load_envelope_cached.cache_clear()
    _organic_field.cache_clear()
    _fog_bank_image.cache_clear()

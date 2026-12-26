"""Non-linear editorial grammar, motion curves, multi-keyframe camera rigs, and cinematic audio DSP.

Zero third-party dependencies beyond Red Thread's core stack (Python 3.11 + Skia + NumPy + SoundFile).
All visual functions are deterministic (pure functions of q/t + explicit seed) and preserve the Skia
canvas save stack. Coordinates use Red Thread's logical 1600 x 900 stage; audio uses 48 kHz float32.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from inspect import signature
from math import atan2, cos, exp, floor, hypot, pi, sin, sqrt
from pathlib import Path
import numpy as np
import skia as sk
import soundfile as sf

from .core import FPS, RATE
from .diorama import DioramaCam
from .draw import clamp, color, ease, lerp
from .press import INK, IVORY, RED
from .grade import is_smooth


SAMPLE = sk.SamplingOptions(sk.FilterMode.kLinear)


# ---------------------------------------------------------------------------
# 1. Expressive Motion Curves & Time-Remapping
# ---------------------------------------------------------------------------

CURVES: dict[str, tuple[float, float, float, float]] = {
    'linear': (0.0, 0.0, 1.0, 1.0),
    'ease': (0.42, 0.0, 0.58, 1.0),
    'ease_in': (0.42, 0.0, 1.0, 1.0),
    'ease_out': (0.0, 0.0, 0.58, 1.0),
    'ease_in_out': (0.42, 0.0, 0.58, 1.0),
    'snap': (0.16, 1.0, 0.30, 1.0),
    'whip': (0.85, 0.0, 0.15, 1.0),
    'dramatic': (0.70, 0.0, 0.20, 1.0),
    'gentle': (0.40, 0.0, 0.20, 1.0),
    'punch_in': (0.08, 0.88, 0.18, 1.0),
}


def cubic_bezier(q: float, p1x: float, p1y: float, p2x: float, p2y: float) -> float:
    """Evaluate a CSS/graph-editor cubic Bezier timing curve at progress q in [0, 1]."""
    x = clamp(float(q))
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    if p1x == p1y and p2x == p2y and p1x == 0.0 and p2x == 1.0:
        return x

    cx = 3.0 * p1x
    bx = 3.0 * (p2x - p1x) - cx
    ax = 1.0 - cx - bx

    cy = 3.0 * p1y
    by = 3.0 * (p2y - p1y) - cy
    ay = 1.0 - cy - by

    def sample_x(u: float) -> float:
        return ((ax * u + bx) * u + cx) * u

    def sample_dx(u: float) -> float:
        return (3.0 * ax * u + 2.0 * bx) * u + cx

    def sample_y(u: float) -> float:
        return ((ay * u + by) * u + cy) * u

    # Newton-Raphson with bounded bisection fallback for steep slopes.
    u = x
    lo, hi = 0.0, 1.0
    for _ in range(8):
        err = sample_x(u) - x
        if abs(err) < 1e-6:
            return sample_y(u)
        if err < 0.0:
            lo = u
        else:
            hi = u
        dx = sample_dx(u)
        if abs(dx) < 1e-6:
            u = 0.5 * (lo + hi)
        else:
            cand = u - err / dx
            u = cand if lo < cand < hi else 0.5 * (lo + hi)

    for _ in range(14):
        err = sample_x(u) - x
        if abs(err) < 1e-6:
            break
        if err < 0.0:
            lo = u
        else:
            hi = u
        u = 0.5 * (lo + hi)
    return sample_y(u)


def spring(q: float, *, stiffness: float = 180.0, damping: float = 14.0,
           mass: float = 1.0, velocity: float = 0.0, settle: bool = True) -> float:
    """Closed-form damped harmonic spring curve from 0 to 1 (deterministic, zero drift)."""
    t = clamp(float(q))
    if t <= 0.0:
        return 0.0
    if t >= 1.0 and settle:
        return 1.0

    k = max(1e-3, float(stiffness))
    c = max(0.0, float(damping))
    m = max(1e-3, float(mass))
    v0 = float(velocity)
    w0 = sqrt(k / m)
    zeta = c / (2.0 * sqrt(k * m))

    def eval_raw(tau: float) -> float:
        if zeta < 1.0 - 1e-6:
            wd = w0 * sqrt(1.0 - zeta * zeta)
            a = -1.0
            b = (v0 + zeta * w0 * a) / wd
            disp = exp(-zeta * w0 * tau) * (a * cos(wd * tau) + b * sin(wd * tau))
        elif zeta <= 1.0 + 1e-6:
            disp = exp(-w0 * tau) * (-1.0 + (v0 - w0) * tau)
        else:
            s = sqrt(zeta * zeta - 1.0)
            r1 = -w0 * (zeta - s)
            r2 = -w0 * (zeta + s)
            c1 = (v0 + r2) / (r1 - r2)
            c2 = -1.0 - c1
            disp = c1 * exp(r1 * tau) + c2 * exp(r2 * tau)
        return 1.0 + disp

    val = eval_raw(t)
    if settle:
        end_err = 1.0 - eval_raw(1.0)
        val += end_err * (t ** 3)
    return val


def overshoot(q: float, *, tension: float = 1.7) -> float:
    """Back-out curve that pops slightly past 1.0 before settling cleanly."""
    v = clamp(float(q)) - 1.0
    t = float(tension)
    return 1.0 + (t + 1.0) * (v ** 3) + t * (v ** 2)


def anticipation(q: float, *, pullback: float = 0.18, split: float = 0.22) -> float:
    """Wind-up dip below 0 during [0, split] followed by an accelerating launch to 1."""
    x = clamp(float(q))
    sp = max(0.05, min(0.6, float(split)))
    pb = float(pullback)
    if x < sp:
        u = x / sp
        return -pb * sin(u * pi * 0.5)
    u = (x - sp) / (1.0 - sp)
    return -pb + (1.0 + pb) * cubic_bezier(u, 0.22, 0.0, 0.18, 1.0)


def bounce(q: float, *, bounces: int = 3, decay: float = 0.45) -> float:
    """Physical parabolic drop settle onto 1.0 with decaying rebound arcs."""
    x = clamp(float(q))
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    n = max(1, int(bounces))
    d = max(0.05, min(0.85, float(decay)))
    # Partition [0, 1] into initial fall (0.5 width) + geometric rebound segments.
    widths = [1.0]
    for i in range(n):
        widths.append(2.0 * (d ** ((i + 1) * 0.5)))
    total = sum(widths)
    widths = [w / total for w in widths]

    cursor = 0.0
    if x < widths[0]:
        u = x / widths[0]
        return u * u
    cursor = widths[0]
    for i in range(n):
        w = widths[i + 1]
        if x <= cursor + w or i == n - 1:
            u = clamp((x - cursor) / max(1e-6, w))
            amp = d ** (i + 1)
            return 1.0 - 4.0 * amp * u * (1.0 - u)
        cursor += w
    return 1.0


def stepped(q: float, steps: int = 12) -> float:
    """Quantize progress q into discrete stop-motion steps preserving 0.0 and 1.0 endpoints."""
    x = clamp(float(q))
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    if is_smooth():
        return x
    n = max(1, int(steps))
    return floor(x * n) / n


def quantize_time(t: float, *, fps: float = 12.0, origin: float = 0.0) -> float:
    """Quantize continuous time onto an 'on-twos' (12/15 fps) stop-motion cadence."""
    if is_smooth():
        return float(t)
    f = max(0.5, float(fps))
    return float(origin) + floor((float(t) - float(origin)) * f + 1e-9) / f


def hold_beat(q: float, in_frac: float = 0.25, hold_frac: float = 0.50, out_frac: float = 0.25, *,
              mode: str = 'plateau', curve_name: str = 'snap', out_curve: str | None = None,
              **kwargs) -> float:
    """Three-phase editorial beat: fast move -> dead-still hold for comprehension -> resolve.

    mode='plateau': 0 -> 1 during in_frac, holds at 1.0 during hold_frac, 1 -> 0 during out_frac.
    mode='pause_mid': 0 -> 0.5 during in_frac, holds at 0.5 during hold_frac, 0.5 -> 1.0 during out_frac.
    """
    # Accept 'curve' alias cleanly if passed via kwargs.
    cname = kwargs.pop('curve', curve_name)
    x = clamp(float(q))
    total = max(1e-6, float(in_frac) + float(hold_frac) + float(out_frac))
    a = max(0.0, float(in_frac)) / total
    h = max(0.0, float(hold_frac)) / total
    b = a + h
    c_out = out_curve or ('ease_in_out' if mode == 'plateau' else cname)

    if mode == 'pause_mid':
        if x < a:
            return 0.5 * curve(x / max(1e-6, a), cname)
        if x <= b:
            return 0.5
        return 0.5 + 0.5 * curve((x - b) / max(1e-6, 1.0 - b), c_out)

    # Default 'plateau': rise -> hold -> fall.
    if x < a:
        return curve(x / max(1e-6, a), cname)
    if x <= b:
        return 1.0
    return 1.0 - curve((x - b) / max(1e-6, 1.0 - b), c_out)


def curve(q: float, name: str | tuple[float, float, float, float] | list[float] = 'ease', **kwargs) -> float:
    """Unified motion-curve dispatcher supporting presets, physics curves, and 4-tuple Beziers."""
    if isinstance(name, (tuple, list)) and len(name) == 4:
        return cubic_bezier(q, float(name[0]), float(name[1]), float(name[2]), float(name[3]))
    key = str(name or 'ease').strip().lower()
    if key == 'smoothstep':
        return ease(q)
    if key in CURVES:
        return cubic_bezier(q, *CURVES[key])
    if key == 'spring':
        return spring(q, **kwargs)
    if key == 'overshoot':
        return overshoot(q, **kwargs)
    if key == 'anticipation':
        return anticipation(q, **kwargs)
    if key == 'bounce':
        return bounce(q, **kwargs)
    if key == 'stepped':
        return stepped(q, **kwargs)
    if key == 'hold_beat':
        return hold_beat(q, **kwargs)
    raise KeyError(f'Unknown motion curve {name!r}; choose from {sorted(CURVES)} or spring/overshoot/anticipation/bounce/stepped/hold_beat')


def ramp_curve(t: float, a: float, b: float, name: str | tuple[float, float, float, float] = 'ease', **kwargs) -> float:
    """Upgrade to press.ramp(t, a, b) supporting any named motion curve or Bezier tuple."""
    if a == b:
        return 1.0 if t >= b else 0.0
    raw = (float(t) - float(a)) / (float(b) - float(a))
    return curve(clamp(raw), name, **kwargs)


def speed_ramp(local_t: float, duration: float, segments, *, normalize: bool = True) -> float:
    """Map shot-local wall-clock time to warped scene time via analytic piecewise speed integration.

    segments: list of (t_norm, speed) pairs in [0, 1] with speed >= 0.
    Runs in O(K) random access with zero frame history.
    """
    dur = max(1e-6, float(duration))
    lt = max(0.0, min(dur, float(local_t)))
    if not segments:
        return lt

    pts = sorted((clamp(float(p[0])), max(0.0, float(p[1]))) for p in segments)
    if pts[0][0] > 0.0:
        pts.insert(0, (0.0, pts[0][1]))
    if pts[-1][0] < 1.0:
        pts.append((1.0, pts[-1][1]))

    def integrate(u_target: float) -> float:
        acc = 0.0
        for (u0, s0), (u1, s1) in zip(pts, pts[1:]):
            if u_target <= u0:
                break
            span = u1 - u0
            if span <= 1e-9:
                continue
            if u_target >= u1:
                acc += 0.5 * (s0 + s1) * span
            else:
                frac = (u_target - u0) / span
                s_at = s0 + (s1 - s0) * frac
                acc += 0.5 * (s0 + s_at) * (u_target - u0)
                break
        return acc

    u = lt / dur
    val = integrate(u)
    if normalize:
        total = integrate(1.0)
        if total > 1e-9:
            return dur * (val / total)
        return lt
    return dur * val


def freeze_frame(local_t: float, freeze_at: float, hold_dur: float, *,
                 ease_in: float = 0.18, ease_out: float = 0.18) -> tuple[float, float]:
    """Brake action smoothly into a still hold at exact scene time freeze_at for hold_dur seconds.

    Returns (scene_t, freeze_weight) where speed stays strictly in [0, 1] (C2 continuous) and
    freeze_weight in [0, 1] drives red-thread annotations, spotlighting, or subtle push-in.
    """
    t = max(0.0, float(local_t))
    f_at = max(0.0, float(freeze_at))
    hold = max(0.0, float(hold_dur))
    ein = max(0.0, min(f_at, float(ease_in)))
    eout = max(0.0, float(ease_out))

    t0 = f_at - ein
    t1 = f_at + ein
    t2 = t1 + hold
    t3 = t2 + 2.0 * eout

    if t <= t0:
        return t, 0.0
    if t < t1 and ein > 1e-6:
        # Speed v(u) = 1 - (3u^2 - 2u^3) integrated over width 2*ein advances by exact ein -> f_at.
        u = (t - t0) / (2.0 * ein)
        advance = (2.0 * ein) * (u - u ** 3 + 0.5 * (u ** 4))
        return t0 + advance, ease(u)
    if t <= t2:
        return f_at, 1.0
    if t < t3 and eout > 1e-6:
        # Speed v(u) = 3u^2 - 2u^3 integrated over width 2*eout advances cleanly by eout -> slope 1.
        u = (t - t2) / (2.0 * eout)
        advance = (2.0 * eout) * (u ** 3 - 0.5 * (u ** 4))
        return f_at + advance, 1.0 - ease(u)
    return f_at + eout + (t - t3), 0.0


# ---------------------------------------------------------------------------
# 2. Multi-Keyframe Camera Choreography (CameraRig)
# ---------------------------------------------------------------------------

def _hash_noise(x: float, seed: int = 7) -> float:
    """Deterministic smooth trigonometric pseudo-noise in [-1, 1] with zero RNG state."""
    return (
        0.52 * sin(x * 1.0 + seed * 1.73)
        + 0.31 * sin(x * 2.17 + seed * 4.19)
        + 0.17 * cos(x * 3.63 - seed * 2.41)
    )


@dataclass(frozen=True)
class CamKeyframe:
    """Single 3D camera waypoint on normalized progress q in [0, 1]."""
    q: float = 0.0
    x: float = 0.0
    y: float = 0.0
    push: float = 0.0
    roll: float = 0.0
    focus_z: float = 1.0
    dof: float = 0.0
    focal: float = 1.0
    curve: str | tuple[float, float, float, float] = 'ease_in_out'
    hold: float = 0.0


def _to_keyframe(item: CamKeyframe | dict) -> CamKeyframe:
    if isinstance(item, CamKeyframe):
        return item
    if isinstance(item, dict):
        return CamKeyframe(
            q=float(item.get('q', 0.0)),
            x=float(item.get('x', item.get('pan_x', 0.0))),
            y=float(item.get('y', item.get('pan_y', 0.0))),
            push=float(item.get('push', 0.0)),
            roll=float(item.get('roll', 0.0)),
            focus_z=float(item.get('focus_z', 1.0)),
            dof=float(item.get('dof', 0.0)),
            focal=float(item.get('focal', 1.0)),
            curve=item.get('curve', 'ease_in_out'),
            hold=float(item.get('hold', 0.0)),
        )
    raise TypeError(f'Expected CamKeyframe or dict, got {type(item).__name__}')


def _catmull_rom_channel(qs: list[float], vals: list[float], idx: int, u: float, tension: float) -> float:
    """Non-uniform Hermite Catmull-Rom evaluation on segment [idx, idx+1] at local u in [0, 1]."""
    n = len(vals)
    p1 = vals[idx]
    p2 = vals[idx + 1]
    q1 = qs[idx]
    q2 = qs[idx + 1]
    dq = max(1e-6, q2 - q1)

    if idx > 0:
        dq_prev = max(1e-6, q1 - qs[idx - 1])
        m1 = tension * dq * ((p2 - p1) / dq + (p1 - vals[idx - 1]) / dq_prev)
    else:
        m1 = (p2 - p1) * (2.0 * tension)

    if idx + 2 < n:
        dq_next = max(1e-6, qs[idx + 2] - q2)
        m2 = tension * dq * ((vals[idx + 2] - p2) / dq_next + (p2 - p1) / dq)
    else:
        m2 = (p2 - p1) * (2.0 * tension)

    u2 = u * u
    u3 = u2 * u
    h00 = 2.0 * u3 - 3.0 * u2 + 1.0
    h10 = u3 - 2.0 * u2 + u
    h01 = -2.0 * u3 + 3.0 * u2
    h11 = u3 - u2
    return h00 * p1 + h10 * m1 + h01 * p2 + h11 * m2


class CameraRig:
    """Multi-keyframe 3D shadowbox camera rig with Catmull-Rom splines, rack focus, breath & trauma shake."""

    def __init__(self, keyframes: list[CamKeyframe | dict], *,
                 interp: str = 'catmull_rom', tension: float = 0.5,
                 cx: float = 800.0, cy: float = 450.0,
                 dof_far: float = 0.60, dof_near: float = 1.35,
                 focus_quantize: float = 0.025,
                 _breath: dict | None = None,
                 _impacts: tuple[dict, ...] = (),
                 _rack: dict | None = None):
        if not keyframes:
            raise ValueError('CameraRig requires at least one keyframe')
        self.keyframes = tuple(sorted((_to_keyframe(k) for k in keyframes), key=lambda k: k.q))
        if interp not in ('catmull_rom', 'piecewise', 'linear'):
            raise ValueError(f'Unknown interp {interp!r}; choose catmull_rom, piecewise, or linear')
        self.interp = interp
        self.tension = float(tension)
        self.cx = float(cx)
        self.cy = float(cy)
        self.dof_far = float(dof_far)
        self.dof_near = float(dof_near)
        self.focus_quantize = max(0.0, float(focus_quantize))
        self._breath = dict(_breath) if _breath else None
        self._impacts = tuple(_impacts)
        self._rack = dict(_rack) if _rack else None

    def _clone(self, **updates) -> CameraRig:
        return CameraRig(
            list(updates.get('keyframes', self.keyframes)),
            interp=updates.get('interp', self.interp),
            tension=updates.get('tension', self.tension),
            cx=updates.get('cx', self.cx),
            cy=updates.get('cy', self.cy),
            dof_far=updates.get('dof_far', self.dof_far),
            dof_near=updates.get('dof_near', self.dof_near),
            focus_quantize=updates.get('focus_quantize', self.focus_quantize),
            _breath=updates.get('_breath', self._breath),
            _impacts=updates.get('_impacts', self._impacts),
            _rack=updates.get('_rack', self._rack),
        )

    def with_breath(self, amp_x: float = 5.0, amp_y: float = 3.5, amp_roll: float = 0.22,
                    freq: float = 0.45, seed: int = 7) -> CameraRig:
        """Attach deterministic low-frequency organic handheld camera breathing."""
        return self._clone(_breath={
            'amp_x': float(amp_x),
            'amp_y': float(amp_y),
            'amp_roll': float(amp_roll),
            'freq': float(freq),
            'seed': int(seed),
        })

    def with_impacts(self, impacts: list[dict | tuple], *,
                     default_decay: float = 0.32, default_freq: float = 26.0) -> CameraRig:
        """Attach SFX-synced trauma-decay impulse shakes (frame-accurate, zero history)."""
        parsed = list(self._impacts)
        for item in impacts:
            if isinstance(item, dict):
                parsed.append({
                    'at': float(item['at']),
                    'trauma': clamp(float(item.get('trauma', 0.7))),
                    'axis': str(item.get('axis', 'xy')),
                    'decay': max(0.02, float(item.get('decay', default_decay))),
                    'freq': float(item.get('freq', default_freq)),
                    'amp': float(item.get('amp', 34.0)),
                    'roll_amp': float(item.get('roll_amp', 2.6)),
                    'seed': int(item.get('seed', len(parsed) + 3)),
                })
            elif isinstance(item, (tuple, list)) and len(item) >= 2:
                parsed.append({
                    'at': float(item[0]),
                    'trauma': clamp(float(item[1])),
                    'axis': 'xy',
                    'decay': float(default_decay),
                    'freq': float(item[2]) if len(item) > 2 else float(default_freq),
                    'amp': 34.0,
                    'roll_amp': 2.6,
                    'seed': len(parsed) + 3,
                })
            else:
                raise ValueError(f'Invalid impact specification: {item!r}')
        return self._clone(_impacts=tuple(parsed))

    def rack_focus(self, z_from: float, z_to: float, *, q0: float = 0.2, q1: float = 0.75,
                   dof: float = 0.85, curve: str | tuple[float, float, float, float] = 'ease_in_out') -> CameraRig:
        """Overlay a smooth rack-focus sweep across depth planes z_from -> z_to."""
        return self._clone(_rack={
            'z_from': float(z_from),
            'z_to': float(z_to),
            'q0': clamp(float(q0)),
            'q1': clamp(float(q1)),
            'dof': max(0.0, float(dof)),
            'curve': curve,
        })

    @classmethod
    def whip_pan(cls, direction: str = 'right', *, distance: float = 960.0, tilt: float = 3.5,
                 push: float = 0.08, q_start: float = 0.72, q_end: float = 1.0,
                 base_cam: DioramaCam | None = None, anticipation_pull: float = 0.06) -> CameraRig:
        """Create a kinetic whip-pan camera move with optional anticipation pullback."""
        bx = base_cam.x if base_cam else 0.0
        by = base_cam.y if base_cam else 0.0
        bp = base_cam.push if base_cam else 0.0
        br = base_cam.roll if base_cam else 0.0
        bfz = base_cam.focus_z if base_cam else 1.0
        bdof = base_cam.dof if base_cam else 0.0

        dx, dy, r_sign = {
            'right': (distance, 0.0, 1.0),
            'left': (-distance, 0.0, -1.0),
            'down': (0.0, distance * 0.65, 0.5),
            'up': (0.0, -distance * 0.65, -0.5),
        }[direction]

        qs = clamp(float(q_start))
        qe = max(qs + 0.02, clamp(float(q_end)))
        kfs = [
            CamKeyframe(0.0, bx, by, bp, br, bfz, bdof, curve='linear'),
        ]
        if qs > 0.02:
            pull_q = max(0.01, qs - 0.06)
            kfs.append(CamKeyframe(pull_q, bx, by, bp, br, bfz, bdof, curve='ease_in_out'))
            kfs.append(CamKeyframe(
                qs,
                bx - dx * anticipation_pull,
                by - dy * anticipation_pull,
                bp,
                br - tilt * 0.25 * r_sign,
                bfz, bdof,
                curve='ease_out',
            ))
        kfs.append(CamKeyframe(
            qe,
            bx + dx,
            by + dy,
            bp + push,
            br + tilt * r_sign,
            bfz, bdof,
            curve='whip',
        ))
        return cls(kfs, interp='piecewise')

    def _eval_base(self, q: float) -> tuple[float, float, float, float, float, float, float]:
        kfs = self.keyframes
        if len(kfs) == 1 or q <= kfs[0].q:
            k = kfs[0]
            return k.x, k.y, k.push, k.roll, k.focus_z, k.dof, k.focal
        if q >= kfs[-1].q:
            k = kfs[-1]
            return k.x, k.y, k.push, k.roll, k.focus_z, k.dof, k.focal

        # Locate active segment [idx, idx+1].
        idx = 0
        for j in range(len(kfs) - 1):
            if kfs[j].q <= q <= kfs[j + 1].q:
                idx = j
                break
        k0, k1 = kfs[idx], kfs[idx + 1]
        span = max(1e-6, k1.q - k0.q)

        # Honor optional dwell hold at k0 before departing toward k1.
        hold_q = min(span * 0.85, max(0.0, k0.hold))
        if q <= k0.q + hold_q:
            return k0.x, k0.y, k0.push, k0.roll, k0.focus_z, k0.dof, k0.focal
        u_raw = clamp((q - (k0.q + hold_q)) / max(1e-6, span - hold_q))

        if self.interp == 'catmull_rom' and len(kfs) >= 2:
            qs = [k.q for k in kfs]
            return tuple(
                _catmull_rom_channel(qs, [getattr(k, ch) for k in kfs], idx, u_raw, self.tension)
                for ch in ('x', 'y', 'push', 'roll', 'focus_z', 'dof', 'focal')
            )  # type: ignore[return-value]

        u = u_raw if self.interp == 'linear' else curve(u_raw, k1.curve)
        return (
            lerp(k0.x, k1.x, u),
            lerp(k0.y, k1.y, u),
            lerp(k0.push, k1.push, u),
            lerp(k0.roll, k1.roll, u),
            lerp(k0.focus_z, k1.focus_z, u),
            lerp(k0.dof, k1.dof, u),
            lerp(k0.focal, k1.focal, u),
        )

    def at(self, q: float, t: float | None = None) -> DioramaCam:
        """Evaluate the camera rig at progress q in [0, 1] and optional wall-clock seconds t."""
        qf = clamp(float(q))
        x, y, push, roll, focus_z, dof, focal = self._eval_base(qf)

        if self._rack is not None:
            r = self._rack
            rq = ramp_curve(qf, r['q0'], r['q1'], r['curve'])
            focus_z = lerp(r['z_from'], r['z_to'], rq)
            dof = max(dof, r['dof'])

        time_s = qf * 5.0 if t is None else float(t)

        if self._breath is not None:
            b = self._breath
            ph = time_s * b['freq'] * 2.0 * pi
            x += b['amp_x'] * _hash_noise(ph, b['seed'])
            y += b['amp_y'] * _hash_noise(ph * 0.83 + 1.3, b['seed'] + 19)
            roll += b['amp_roll'] * _hash_noise(ph * 0.61 + 2.7, b['seed'] + 43)

        if self._impacts and t is not None:
            for imp in self._impacts:
                dt = time_s - imp['at']
                if 0.0 <= dt < imp['decay'] * 6.5:
                    env = (imp['trauma'] ** 2) * exp(-dt / imp['decay'])
                    w = dt * imp['freq'] * 2.0 * pi
                    sd = imp['seed']
                    ax = imp['axis']
                    if ax in ('xy', 'x'):
                        x += imp['amp'] * env * sin(w + sd * 1.9)
                    if ax in ('xy', 'y'):
                        y += imp['amp'] * env * cos(w * 1.13 + sd * 3.1)
                    if ax in ('xy', 'roll'):
                        roll += imp['roll_amp'] * env * sin(w * 0.87 + sd * 5.3)

        if self.focus_quantize > 0.0 and not is_smooth():
            focus_z = round(focus_z / self.focus_quantize) * self.focus_quantize

        return DioramaCam(
            x=x, y=y, push=push, roll=roll,
            cx=self.cx, cy=self.cy, focal=max(0.1, focal),
            dof=max(0.0, dof), focus_z=max(0.05, focus_z),
            dof_far=self.dof_far, dof_near=self.dof_near,
        )

    def velocity(self, q: float, t: float | None = None, dq: float = 0.004) -> tuple[float, float, float]:
        """Instantaneous (dx/dq, dy/dq, dpush/dq) for driving motion-blur whip-pans or parallax streaks."""
        q0 = clamp(float(q) - dq)
        q1 = clamp(float(q) + dq)
        span = max(1e-6, q1 - q0)
        c0 = self.at(q0, t=t)
        c1 = self.at(q1, t=t)
        return ((c1.x - c0.x) / span, (c1.y - c0.y) / span, (c1.push - c0.push) / span)


# ---------------------------------------------------------------------------
# 3. Editorial Storytelling Grammar: Match Cuts, Split-Screens, PiP, Montages
# ---------------------------------------------------------------------------

def _invoke(fn, d, *args):
    """Call drawing callbacks flexibly whether they accept 0, 1 (d), or more positional args."""
    if fn is None:
        return
    try:
        params = list(signature(fn).parameters.values())
        pos = [p for p in params if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
        has_var = any(p.kind == p.VAR_POSITIONAL for p in params)
    except (TypeError, ValueError):
        return fn(d, *args)
    if has_var:
        return fn(d, *args)
    n = len(pos)
    if n == 0:
        return fn()
    if n == 1:
        return fn(d)
    return fn(d, *args[: n - 1])


def _blend_hex(a: str | None, b: str | None, q: float) -> str | None:
    if not a and not b:
        return None
    if not a:
        return b
    if not b:
        return a
    u = clamp(float(q))
    out = []
    for i in (0, 2, 4):
        x, y = int(a[i:i + 2], 16), int(b[i:i + 2], 16)
        out.append(f'{round(sqrt(x * x + (y * y - x * x) * u)):02X}')
    return ''.join(out)


@dataclass(frozen=True)
class MatchAnchor:
    """Geometric & tonal anchor bridging an outgoing visual motif onto an incoming shot."""
    x: float
    y: float
    scale: float = 1.0
    angle: float = 0.0
    radius: float | None = None
    color: str | None = None
    label: str = ''


def _as_anchor(a: MatchAnchor | tuple | list | dict) -> MatchAnchor:
    if isinstance(a, MatchAnchor):
        return a
    if isinstance(a, dict):
        return MatchAnchor(
            x=float(a.get('x', 800.0)),
            y=float(a.get('y', 450.0)),
            scale=float(a.get('scale', 1.0)),
            angle=float(a.get('angle', 0.0)),
            radius=float(a['radius']) if a.get('radius') is not None else None,
            color=a.get('color'),
            label=str(a.get('label', '')),
        )
    if isinstance(a, (tuple, list)) and len(a) >= 2:
        return MatchAnchor(
            x=float(a[0]),
            y=float(a[1]),
            scale=float(a[2]) if len(a) > 2 else 1.0,
            angle=float(a[3]) if len(a) > 3 else 0.0,
        )
    raise TypeError(f'Invalid MatchAnchor: {a!r}')


def match_transform(anchor_a: MatchAnchor | tuple | dict, anchor_b: MatchAnchor | tuple | dict,
                    q: float, *, curve_name: str = 'whip', **kwargs) -> dict:
    """Compute interpolated geometric bridge between two MatchAnchors across q in [0, 1]."""
    cname = kwargs.pop('curve', curve_name)
    a, b = _as_anchor(anchor_a), _as_anchor(anchor_b)
    u = curve(clamp(float(q)), cname)
    return {
        'u': u,
        'x': lerp(a.x, b.x, u),
        'y': lerp(a.y, b.y, u),
        'scale': max(0.05, lerp(a.scale, b.scale, u)),
        'angle': lerp(a.angle, b.angle, u),
        'color': _blend_hex(a.color, b.color, u),
        'alpha_a': clamp(1.0 - u),
        'alpha_b': clamp(u),
    }


def match_cut(d, q: float, draw_a, draw_b, anchor_a: MatchAnchor | tuple | dict,
              anchor_b: MatchAnchor | tuple | dict, *, mode: str = 'morph',
              curve_name: str = 'whip', edge_color: str | None = None, **kwargs):
    """Bridge two shots by locking outgoing anchor_a onto incoming anchor_b across the cut."""
    cname = kwargs.pop('curve', curve_name)
    qf = clamp(float(q))
    if qf <= 0.0:
        _invoke(draw_a, d)
        return
    if qf >= 1.0:
        _invoke(draw_b, d)
        return

    a, b = _as_anchor(anchor_a), _as_anchor(anchor_b)
    tr = match_transform(a, b, qf, curve=cname)
    u = clamp(tr['u'])
    scale_ratio = max(0.2, min(5.0, b.scale / max(0.05, a.scale)))

    if mode == 'iris':
        # Draw outgoing scene nudged toward the shared focal point, then expand circular iris into incoming.
        d.c.save()
        try:
            d.c.translate(tr['x'], tr['y'])
            d.c.rotate((tr['angle'] - a.angle) * 0.35)
            d.c.scale(lerp(1.0, scale_ratio, u * 0.35), lerp(1.0, scale_ratio, u * 0.35))
            d.c.translate(-a.x, -a.y)
            _invoke(draw_a, d)
        finally:
            d.c.restore()

        max_r = hypot(max(tr['x'], 1600.0 - tr['x']), max(tr['y'], 900.0 - tr['y'])) + 40.0
        r = lerp(a.radius or 0.0, max_r, u)
        if edge_color and r > 2.0:
            d.dot(tr['x'], tr['y'], r + 14.0 * (1.0 - u) + 3.0, edge_color, a=0.88)
        d.c.save()
        try:
            clip_p = sk.Path()
            clip_p.addCircle(tr['x'], tr['y'], max(1.0, r))
            d.c.clipPath(clip_p, True)
            d.c.translate(tr['x'], tr['y'])
            d.c.rotate((tr['angle'] - b.angle) * (1.0 - u))
            inv_s = lerp(1.0 / scale_ratio, 1.0, u)
            d.c.scale(inv_s, inv_s)
            d.c.translate(-b.x, -b.y)
            _invoke(draw_b, d)
        finally:
            d.c.restore()
        return

    if mode == 'zoom_through':
        # Push hard into anchor_a on [0, 0.5] and pull back cleanly out of anchor_b on [0.5, 1].
        if u < 0.5:
            p = u * 2.0
            zoom_a = 1.0 + 1.65 * (p ** 2)
            d.c.save()
            try:
                d.c.translate(tr['x'], tr['y'])
                d.c.scale(zoom_a, zoom_a)
                d.c.translate(-a.x, -a.y)
                _invoke(draw_a, d)
            finally:
                d.c.restore()
            if p > 0.6:
                blend = (p - 0.6) / 0.4 * 0.5
                d.c.saveLayerAlpha(None, int(clamp(blend) * 255))
                try:
                    zoom_b = 1.0 + 1.4 * (1.0 - p * 0.5)
                    d.c.translate(tr['x'], tr['y'])
                    d.c.scale(zoom_b, zoom_b)
                    d.c.translate(-b.x, -b.y)
                    _invoke(draw_b, d)
                finally:
                    d.c.restore()
        else:
            p = (u - 0.5) * 2.0
            zoom_b = 1.0 + 1.4 * ((1.0 - p) ** 2)
            d.c.save()
            try:
                d.c.translate(tr['x'], tr['y'])
                d.c.scale(zoom_b, zoom_b)
                d.c.translate(-b.x, -b.y)
                _invoke(draw_b, d)
            finally:
                d.c.restore()
            if p < 0.35:
                fade_a = (1.0 - p / 0.35) * 0.45
                d.c.saveLayerAlpha(None, int(clamp(fade_a) * 255))
                try:
                    d.c.translate(tr['x'], tr['y'])
                    d.c.scale(2.65, 2.65)
                    d.c.translate(-a.x, -a.y)
                    _invoke(draw_a, d)
                finally:
                    d.c.restore()
        return

    # Default 'morph' or 'crossfade': transform outgoing toward b, composite incoming from a.
    s_a = 1.0 if mode == 'crossfade' else lerp(1.0, scale_ratio, u)
    s_b = 1.0 if mode == 'crossfade' else lerp(1.0 / scale_ratio, 1.0, u)
    d.c.save()
    try:
        d.c.translate(tr['x'], tr['y'])
        if mode != 'crossfade':
            d.c.rotate(tr['angle'] - a.angle)
        d.c.scale(s_a, s_a)
        d.c.translate(-a.x, -a.y)
        _invoke(draw_a, d)
    finally:
        d.c.restore()

    d.c.saveLayerAlpha(None, int(clamp(u) * 255))
    try:
        d.c.translate(tr['x'], tr['y'])
        if mode != 'crossfade':
            d.c.rotate(tr['angle'] - b.angle)
        d.c.scale(s_b, s_b)
        d.c.translate(-b.x, -b.y)
        _invoke(draw_b, d)
    finally:
        d.c.restore()

    if edge_color:
        ring_a = sin(u * pi) * 0.65
        if ring_a > 0.01:
            d.dot(tr['x'], tr['y'], (a.radius or 90.0) * tr['scale'], edge_color, a=ring_a, edge=4.0)


def _pane_rects(layout: str, n: int, ratios, gutter: float) -> list[tuple[float, float, float, float]]:
    g = max(0.0, float(gutter))
    if layout == 'diptych':
        r = list(ratios) if ratios else [0.5, 0.5]
        s = sum(r[:2]) or 1.0
        w0 = (1600.0 - g) * (r[0] / s)
        w1 = (1600.0 - g) - w0
        return [(0.0, 0.0, w0, 900.0), (w0 + g, 0.0, w1, 900.0)]
    if layout == 'diptych_h':
        r = list(ratios) if ratios else [0.5, 0.5]
        s = sum(r[:2]) or 1.0
        h0 = (900.0 - g) * (r[0] / s)
        h1 = (900.0 - g) - h0
        return [(0.0, 0.0, 1600.0, h0), (0.0, h0 + g, 1600.0, h1)]
    if layout == 'triptych':
        r = list(ratios) if ratios else [1.0, 1.0, 1.0]
        s = sum(r[:3]) or 1.0
        avail = 1600.0 - 2.0 * g
        ws = [avail * (v / s) for v in r[:3]]
        return [(0.0, 0.0, ws[0], 900.0), (ws[0] + g, 0.0, ws[1], 900.0), (ws[0] + ws[1] + 2.0 * g, 0.0, ws[2], 900.0)]
    if layout == 'quad':
        rx = list(ratios[:2]) if ratios and len(ratios) >= 2 else [0.5, 0.5]
        ry = list(ratios[2:4]) if ratios and len(ratios) >= 4 else [0.5, 0.5]
        sx, sy = (sum(rx) or 1.0), (sum(ry) or 1.0)
        w0 = (1600.0 - g) * (rx[0] / sx)
        w1 = (1600.0 - g) - w0
        h0 = (900.0 - g) * (ry[0] / sy)
        h1 = (900.0 - g) - h0
        return [
            (0.0, 0.0, w0, h0),
            (w0 + g, 0.0, w1, h0),
            (0.0, h0 + g, w0, h1),
            (w0 + g, h0 + g, w1, h1),
        ]
    raise ValueError(f'Unknown split_screen layout {layout!r}')


def split_screen(d, panels: list, *, layout: str = 'diptych', ratios=None,
                 gutter: float = 14.0, gutter_col: str = INK,
                 border: float = 0.0, border_col: str = IVORY,
                 fit: str = 'cover', q: float = 1.0, animate: str = 'none',
                 curve_name: str = 'snap', **kwargs):
    """Compose 2-4 independent scene callbacks in clipped, aspect-safe printshop split-screen frames."""
    if not panels:
        return
    cname = kwargs.pop('curve', curve_name)
    u = 1.0 if animate == 'none' else curve(clamp(float(q)), cname)

    d.rect(0, 0, 1600, 900, gutter_col)

    if layout == 'slant':
        # Diagonal Saul Bass split with clean angled ink gutter.
        r0 = float(ratios[0]) / max(1e-6, sum(ratios[:2])) if ratios and len(ratios) >= 2 else 0.5
        mid_x = 1600.0 * r0
        tilt_dx = 150.0 * u
        poly_a = [(0, 0), (mid_x + tilt_dx, 0), (mid_x - tilt_dx, 900), (0, 900)]
        poly_b = [(mid_x + tilt_dx, 0), (1600, 0), (1600, 900), (mid_x - tilt_dx, 900)]
        for idx, (fn, poly, cx_target) in enumerate((
            (panels[0], poly_a, mid_x * 0.5),
            (panels[min(1, len(panels) - 1)], poly_b, mid_x + (1600.0 - mid_x) * 0.5),
        )):
            path = sk.Path()
            path.moveTo(*poly[0])
            for pt in poly[1:]:
                path.lineTo(*pt)
            path.close()
            d.c.save()
            try:
                d.c.clipPath(path, True)
                d.c.translate(cx_target - 800.0, 0.0)
                _invoke(fn, d)
            finally:
                d.c.restore()
        if gutter > 0:
            d.line(mid_x + tilt_dx, -20, mid_x - tilt_dx, 920, gutter_col, max(2.0, gutter))
            if border > 0:
                d.line(mid_x + tilt_dx, -20, mid_x - tilt_dx, 920, border_col, border)
        return

    rects = _pane_rects(layout, len(panels), ratios, gutter)
    for idx, (fn, (rx, ry, rw, rh)) in enumerate(zip(panels, rects)):
        if rw <= 1.0 or rh <= 1.0:
            continue
        ax, ay, aw, ah = rx, ry, rw, rh
        slide_dx = slide_dy = 0.0
        if animate == 'wipe':
            if layout == 'diptych_h':
                ah = max(1.0, rh * u)
            else:
                aw = max(1.0, rw * u)
        elif animate == 'expand':
            ew, eh = max(1.0, rw * u), max(1.0, rh * u)
            ax = rx + (rw - ew) * 0.5
            ay = ry + (rh - eh) * 0.5
            aw, ah = ew, eh
        elif animate == 'slide':
            sign = -1.0 if idx % 2 == 0 else 1.0
            if layout == 'diptych_h':
                slide_dy = sign * (1.0 - u) * rh
            else:
                slide_dx = sign * (1.0 - u) * rw

        d.c.save()
        try:
            d.clip(ax, ay, aw, ah)
            if fit == 'scale':
                sx, sy = rw / 1600.0, rh / 900.0
                d.c.translate(rx + slide_dx, ry + slide_dy)
                d.c.scale(sx, sy)
            else:
                # Aspect-preserving 'cover' fit centered on the pane's midpoint (no squashing).
                s = max(rw / 1600.0, rh / 900.0)
                d.c.translate(rx + rw * 0.5 + slide_dx, ry + rh * 0.5 + slide_dy)
                d.c.scale(s, s)
                d.c.translate(-800.0, -450.0)
            _invoke(fn, d)
        finally:
            d.c.restore()

        if border > 0.0:
            d.rect(ax, ay, aw, ah, border_col, edge=border)


def pip(d, draw_fn, *, rect: tuple[float, float, float, float] = (1060.0, 56.0, 464.0, 261.0),
        q: float = 1.0, enter: str = 'pop', border: float = 6.0,
        border_col: str = IVORY, accent: str = RED, shadow: float = 14.0,
        label: str | None = None, tilt: float = 0.0, curve_name: str = 'overshoot', **kwargs):
    """Draw a tactile printshop picture-in-picture inset card with clipped 16:9 viewport."""
    cname = kwargs.pop('curve', curve_name)
    qf = clamp(float(q))
    if qf <= 0.001:
        return
    rx, ry, rw, rh = map(float, rect)
    u = curve(qf, cname if enter == 'pop' else 'snap')

    sc = 1.0
    dx = dy = 0.0
    alpha = 1.0
    if enter == 'pop':
        sc = max(0.05, u)
        alpha = clamp(qf * 4.0)
    elif enter == 'slide':
        dx = (1.0 - u) * (1660.0 - rx if rx >= 800.0 else -(rx + rw + 60.0))
        alpha = clamp(qf * 3.0)
    elif enter == 'fade':
        alpha = clamp(u)

    cx = rx + rw * 0.5 + dx
    cy = ry + rh * 0.5 + dy

    d.c.save()
    try:
        if alpha < 0.999:
            d.c.saveLayerAlpha(None, int(clamp(alpha) * 255))
        try:
            d.c.translate(cx, cy)
            if tilt:
                d.c.rotate(float(tilt))
            if sc != 1.0:
                d.c.scale(sc, sc)

            hw, hh = rw * 0.5, rh * 0.5
            if shadow > 0.0:
                d.rect(-hw + shadow * 0.6, -hh + shadow * 0.8, rw, rh, INK, r=5, a=0.36)

            # Die-cut cardstock frame.
            d.rect(-hw - border, -hh - border, rw + 2 * border, rh + 2 * border, border_col, r=5)
            d.rect(-hw - border, -hh - border, rw + 2 * border, rh + 2 * border, INK, r=5, a=0.25, edge=1.5)

            # Clipped 16:9 picture viewport.
            d.c.save()
            try:
                d.clip(-hw, -hh, rw, rh, 2)
                d.c.translate(-hw, -hh)
                d.c.scale(rw / 1600.0, rh / 900.0)
                _invoke(draw_fn, d)
            finally:
                d.c.restore()

            if label:
                tab_w = min(rw, max(120.0, len(str(label)) * 13.5 + 34.0))
                d.rect(-hw, -hh, tab_w, 30.0, INK, r=2, a=0.88)
                d.rect(-hw, -hh, 6.0, 30.0, accent)
                d.text(str(label).upper(), -hw + 16.0, -hh + 15.0, 16, IVORY, 700, align='left', limit=int(tab_w - 22))
        finally:
            if alpha < 0.999:
                d.c.restore()
    finally:
        d.c.restore()


# ---------------------------------------------------------------------------
# 4. Beat-Locked Rhythmic Montage & Pure-NumPy Onset Detection
# ---------------------------------------------------------------------------

def beat_grid(bpm: float, duration: float, *, offset: float = 0.0,
              subdivision: float = 1.0, snap_fps: int | None = FPS) -> list[float]:
    """Generate beat timestamps in seconds across [offset, duration] locked to BPM."""
    if bpm <= 0 or duration <= 0 or subdivision <= 0:
        raise ValueError('bpm, duration, and subdivision must be positive')
    step = (60.0 / float(bpm)) / float(subdivision)
    out = []
    k = 0
    while True:
        t = float(offset) + k * step
        if t > float(duration) + 1e-6:
            break
        if t >= 0.0:
            val = round(t * snap_fps) / snap_fps if snap_fps else t
            out.append(round(val, 4))
        k += 1
    return out


def beat_phase(t: float, bpm: float, *, offset: float = 0.0) -> tuple[int, float]:
    """Return (beat_index, phase_in_0_to_1) at time t for rhythmic animation accents."""
    if bpm <= 0:
        raise ValueError('bpm must be positive')
    pos = (float(t) - float(offset)) * (float(bpm) / 60.0)
    idx = int(floor(pos))
    return idx, pos - idx


def montage_cuts(start_s: float, count: int, *, bpm: float | None = None,
                 pattern: tuple[float, ...] | list[float] = (2.0, 2.0, 1.0, 1.0, 0.5, 0.5),
                 durations: list[float] | None = None, fps: int = FPS) -> list[tuple[int, int]]:
    """Generate contiguous frame-accurate (start_frame, end_frame) cuts for rhythmic montages."""
    if count < 1:
        raise ValueError('count must be >= 1')
    cur = round(float(start_s) * fps)
    cuts: list[tuple[int, int]] = []
    beat_s = 60.0 / float(bpm) if bpm else 0.5
    acc_s = float(start_s)
    for i in range(count):
        if durations is not None:
            dur = float(durations[i % len(durations)])
        else:
            dur = float(pattern[i % len(pattern)]) * beat_s
        acc_s += max(1.0 / fps, dur)
        nxt = max(cur + 1, round(acc_s * fps))
        cuts.append((cur, nxt))
        cur = nxt
    return cuts


def detect_onsets(wav_path: str | Path, *, min_gap: float = 0.22, threshold: float = 0.35,
                  max_onsets: int | None = None, frame_ms: float = 20.0) -> list[float]:
    """Pure-NumPy spectral-flux onset detector on any WAV file (zero external libs)."""
    x, sr = sf.read(str(wav_path), always_2d=True, dtype='float32')
    if len(x) == 0:
        return []
    mono = np.mean(x, axis=1)
    hop = max(64, round(sr * frame_ms / 1000.0))
    win_len = 1 << max(8, (hop * 2 - 1).bit_length())
    n_frames = max(1, (len(mono) - win_len) // hop + 1)
    if n_frames < 3:
        return []

    # Build strided frame view cleanly without copying huge arrays.
    window = np.hanning(win_len).astype(np.float32)
    stride = mono.strides[0]
    frames = np.lib.stride_tricks.as_strided(
        mono, shape=(n_frames, win_len), strides=(hop * stride, stride)
    )
    mags = np.abs(np.fft.rfft(frames * window[None, :], axis=1))
    mags = np.log1p(mags * 10.0)
    diff = np.maximum(0.0, np.diff(mags, axis=0))
    flux = np.mean(diff, axis=1)
    if float(flux.max()) < 1e-6:
        return []

    # Adaptive local baseline removal + peak normalization.
    kern = max(5, int(round(0.30 / (hop / sr))) | 1)
    baseline = np.convolve(flux, np.ones(kern, dtype=np.float32) / kern, mode='same')
    odf = np.maximum(0.0, flux - baseline)
    peak = float(odf.max())
    if peak < 1e-6:
        return []
    odf = odf / peak

    min_hop_gap = max(1, round(min_gap / (hop / sr)))
    candidates: list[tuple[int, float]] = []
    for i in range(1, len(odf) - 1):
        v = float(odf[i])
        if v >= threshold and v >= odf[i - 1] and v >= odf[i + 1]:
            if candidates and (i - candidates[-1][0]) < min_hop_gap:
                if v > candidates[-1][1]:
                    candidates[-1] = (i, v)
            else:
                candidates.append((i, v))

    if max_onsets is not None and len(candidates) > max_onsets:
        candidates = sorted(sorted(candidates, key=lambda item: item[1], reverse=True)[:max_onsets],
                            key=lambda item: item[0])

    return [round(((idx + 1) * hop) / sr, 4) for idx, _ in candidates]


# ---------------------------------------------------------------------------
# 5. Editorial Audio Grammar (J/L-Cuts, Room Tone) & Pure-NumPy Audio DSP
# ---------------------------------------------------------------------------

AUDIO_FX_PRESETS: dict[str, dict] = {
    'memory': {'type': 'memory', 'cutoff_hz': 1150.0, 'warmth': 0.28},
    'underwater': {'type': 'memory', 'cutoff_hz': 680.0, 'warmth': 0.35},
    'distant': {'type': 'memory', 'cutoff_hz': 1650.0, 'warmth': 0.12},
    'radio': {'type': 'radio', 'lo_hz': 340.0, 'hi_hz': 3200.0, 'drive': 2.2, 'crackle': 0.015},
    'telephone': {'type': 'radio', 'lo_hz': 420.0, 'hi_hz': 2900.0, 'drive': 2.8, 'crackle': 0.008},
    'warm': {'type': 'tilt', 'bright_db': -3.5, 'pivot_hz': 950.0},
    'highpass': {'type': 'highpass', 'cutoff_hz': 160.0},
}


def j_cut(file: str, cut_at: float, *, lead: float = 0.85, duration: float | None = None,
          db: float = -20.0, bus: str = 'air', fade: tuple[float, float] = (0.45, 0.6),
          trim: tuple[float, float] | list[float] | None = None, **kwargs) -> dict:
    """Build a mix.json J-cut event whose sound leads in BEFORE the picture cut."""
    at = round(max(0.0, float(cut_at) - max(0.0, float(lead))), 4)
    ev: dict = {'file': str(file), 'at': at, 'db': float(db), 'bus': str(bus), 'fade': [float(fade[0]), float(fade[1])]}
    if trim is not None:
        ev['trim'] = [round(float(trim[0]), 4), round(float(trim[1]), 4)]
    elif duration is not None and float(duration) > 0.05:
        ev['trim'] = [0.0, round(float(duration), 4)]
    ev.update(kwargs)
    return ev


def l_cut(file: str, cut_at: float, *, start: float = 0.0, tail: float = 0.95,
          db: float = -20.0, bus: str = 'air', fade: tuple[float, float] = (0.25, 0.85),
          src_duration: float | None = None, **kwargs) -> dict:
    """Build a mix.json L-cut event whose sound carries OVER past the picture cut."""
    st = max(0.0, float(start))
    span = max(0.06, float(cut_at) + max(0.0, float(tail)) - st)
    if src_duration is not None:
        span = min(span, max(0.05, float(src_duration) - 0.002))
    fi = min(float(fade[0]), span * 0.4)
    fo = min(float(fade[1]), span * 0.45)
    ev: dict = {
        'file': str(file),
        'at': round(st, 4),
        'trim': [0.0, round(span, 4)],
        'db': float(db),
        'bus': str(bus),
        'fade': [round(fi, 4), round(fo, 4)],
    }
    ev.update(kwargs)
    return ev


def room_tone_bed(file: str, total_seconds: float, *, db: float = -34.0, bus: str = 'air',
                  crossfade: float = 1.5, src_duration: float | None = None,
                  trim: tuple[float, float] | None = None) -> list[dict]:
    """Build seamless crossfaded room-tone continuity events covering [0, total_seconds]."""
    total = float(total_seconds)
    if total <= 0.0:
        return []
    lo = float(trim[0]) if trim else 0.0
    if trim:
        hi = float(trim[1])
    elif src_duration is not None:
        hi = max(lo + 0.1, float(src_duration) - 0.004)
    else:
        hi = total
    avail = max(0.1, hi - lo)
    xf = max(0.05, min(float(crossfade), avail * 0.35))

    events: list[dict] = []
    pos = 0.0
    while pos < total - 0.02:
        rem = total - pos
        seg = min(avail, rem)
        if seg < 0.06:
            break
        fi = min(0.35 if pos == 0.0 else xf, seg * 0.4)
        fo = min(0.60 if pos + seg >= total - 0.02 else xf, seg * 0.4)
        events.append({
            'file': str(file),
            'bus': str(bus),
            'at': round(pos, 4),
            'trim': [round(lo, 4), round(lo + seg, 4)],
            'db': float(db),
            'fade': [round(fi, 4), round(fo, 4)],
        })
        if pos + seg >= total - 0.02:
            break
        pos += max(0.1, seg - xf)
    return events


def _as_stereo_f32(audio: np.ndarray) -> tuple[np.ndarray, bool]:
    arr = np.asarray(audio, dtype=np.float32)
    was_1d = arr.ndim == 1
    if was_1d:
        arr = arr[:, None]
    if arr.shape[1] == 1:
        arr = np.repeat(arr, 2, axis=1)
    return arr, was_1d


def pan_envelope(audio: np.ndarray, pan_from: float, pan_to: float | None = None, *,
                 curve_name: str = 'ease_in_out', keyframes: list[tuple[float, float]] | None = None,
                 **kwargs) -> np.ndarray:
    """Apply smooth constant-power stereo pan automation across a clip (matches audio.py pan law)."""
    cname = kwargs.pop('curve', curve_name)
    x, _ = _as_stereo_f32(audio)
    n = len(x)
    if n == 0:
        return x.copy()
    if keyframes:
        pts = sorted((clamp(float(q)), max(-1.0, min(1.0, float(p)))) for q, p in keyframes)
        u = np.linspace(0.0, 1.0, n, dtype=np.float32)
        pan_arr = np.interp(u, [p[0] for p in pts], [p[1] for p in pts]).astype(np.float32)
    else:
        p0 = max(-1.0, min(1.0, float(pan_from)))
        p1 = p0 if pan_to is None else max(-1.0, min(1.0, float(pan_to)))
        if abs(p1 - p0) < 1e-6:
            pan_arr = np.full(n, p0, dtype=np.float32)
        else:
            # Evaluate curve at 256 knots and linearly interpolate for blazing speed.
            knots = np.linspace(0.0, 1.0, 256, dtype=np.float32)
            shaped = np.array([curve(float(k), cname) for k in knots], dtype=np.float32)
            pan_vals = np.clip(p0 + (p1 - p0) * shaped, -1.0, 1.0)
            pan_arr = np.interp(np.linspace(0.0, 1.0, n, dtype=np.float32), knots, pan_vals).astype(np.float32)

    gl = np.sqrt(1.0 - np.maximum(pan_arr, 0.0)).astype(np.float32)
    gr = np.sqrt(1.0 + np.minimum(pan_arr, 0.0)).astype(np.float32)
    out = x.copy()
    out[:, 0] *= gl
    out[:, 1] *= gr
    return np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)


def _fft_filter(audio: np.ndarray, response_fn, *, sr: int = RATE) -> np.ndarray:
    """Zero-phase edge-padded FFT filter preserving exact sample count with zero circular wraparound."""
    arr = np.asarray(audio, dtype=np.float32)
    was_1d = arr.ndim == 1
    if was_1d:
        arr = arr[:, None]
    n = len(arr)
    if n == 0:
        return arr[:, 0].copy() if was_1d else arr.copy()
    pad = min(n, max(64, int(sr * 0.04)))
    padded = np.pad(arr, ((pad, pad), (0, 0)), mode='edge')
    n_fft = 1 << (len(padded) - 1).bit_length()
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr).astype(np.float32)
    h = np.asarray(response_fn(freqs), dtype=np.float32)[:, None]
    spec = np.fft.rfft(padded, n=n_fft, axis=0) * h
    out = np.fft.irfft(spec, n=n_fft, axis=0)[pad:pad + n].astype(np.float32)
    out = np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)
    return out[:, 0] if was_1d else out


def filter_memory_lpf(audio: np.ndarray, *, cutoff_hz: float = 1150.0, warmth: float = 0.25,
                      order: int = 4, sr: int = RATE) -> np.ndarray:
    """Muffled-memory / underwater / next-room Butterworth low-pass filter with warm low-mid body."""
    fc = max(80.0, float(cutoff_hz))
    p = max(1, int(order)) * 2
    w = max(0.0, float(warmth))

    def resp(freqs: np.ndarray) -> np.ndarray:
        lpf = 1.0 / np.sqrt(1.0 + (freqs / fc) ** p)
        if w > 0.0:
            body = 1.0 + w * np.exp(-0.5 * ((freqs - 260.0) / 140.0) ** 2)
            lpf = lpf * body
        return lpf

    return _fft_filter(audio, resp, sr=sr)


def filter_highpass(audio: np.ndarray, *, cutoff_hz: float = 140.0,
                    order: int = 2, sr: int = RATE) -> np.ndarray:
    """Clean Butterworth high-pass filter removing rumble/proximity mud."""
    fc = max(20.0, float(cutoff_hz))
    p = max(1, int(order)) * 2

    def resp(freqs: np.ndarray) -> np.ndarray:
        safe = np.maximum(freqs, 1e-3)
        h = 1.0 / np.sqrt(1.0 + (fc / safe) ** p)
        h[0] = 0.0
        return h

    return _fft_filter(audio, resp, sr=sr)


def filter_tilt(audio: np.ndarray, *, bright_db: float = -3.0,
                pivot_hz: float = 1000.0, sr: int = RATE) -> np.ndarray:
    """Smooth tonal tilt EQ around pivot_hz (negative = warmer/darker, positive = crisper)."""
    piv = max(100.0, float(pivot_hz))
    slope = float(bright_db) / 2.0

    def resp(freqs: np.ndarray) -> np.ndarray:
        safe = np.maximum(freqs, 20.0)
        octaves = np.clip(np.log2(safe / piv), -2.5, 2.5) / 2.5
        return 10.0 ** ((slope * octaves) / 20.0)

    return _fft_filter(audio, resp, sr=sr)


def filter_radio_voice(audio: np.ndarray, *, lo_hz: float = 340.0, hi_hz: float = 3200.0,
                       drive: float = 2.2, crackle: float = 0.015, seed: int = 11,
                       sr: int = RATE) -> np.ndarray:
    """Band-pass radio / telephone / archival broadcast voice filter with soft saturation & crackle."""
    lo = max(80.0, float(lo_hz))
    hi = max(lo + 200.0, float(hi_hz))

    def resp(freqs: np.ndarray) -> np.ndarray:
        safe = np.maximum(freqs, 1e-3)
        hp = 1.0 / np.sqrt(1.0 + (lo / safe) ** 6)
        lp = 1.0 / np.sqrt(1.0 + (freqs / hi) ** 8)
        presence = 1.0 + 0.35 * np.exp(-0.5 * ((freqs - 1550.0) / 550.0) ** 2)
        h = hp * lp * presence
        h[0] = 0.0
        return h

    y = _fft_filter(audio, resp, sr=sr)
    peak_before = float(np.abs(y).max())
    if peak_before > 1e-5:
        drv = max(0.5, float(drive))
        y = np.tanh((y / peak_before) * drv) / np.tanh(drv) * peak_before

    if crackle > 0.0 and len(y) > 0:
        rng = np.random.default_rng(int(seed))
        # Subtle band-limited hiss + sparse deterministic tape/radio crackle clicks.
        n = len(y)
        hiss = rng.normal(0.0, 1.0, size=(n, 1) if y.ndim == 2 else n).astype(np.float32)
        hiss = _fft_filter(hiss, resp, sr=sr)
        hiss_rms = float(np.sqrt(np.mean(hiss ** 2))) + 1e-6
        sig_rms = float(np.sqrt(np.mean(y ** 2))) + 1e-5
        y = y + hiss * (sig_rms * float(crackle) * 0.65 / hiss_rms)
        n_pops = max(1, int(n / sr * 6))
        pop_idx = rng.integers(0, n, size=n_pops)
        pop_amp = rng.uniform(-1.0, 1.0, size=n_pops).astype(np.float32) * (peak_before * float(crackle) * 1.4)
        if y.ndim == 2:
            y[pop_idx, :] += pop_amp[:, None]
        else:
            y[pop_idx] += pop_amp

    return np.clip(np.nan_to_num(y, nan=0.0), -1.0, 1.0).astype(np.float32)


def apply_fx_chain(audio: np.ndarray, fx_spec, *, sr: int = RATE) -> np.ndarray:
    """Apply a preset name, parameter dict, or chain list of cinematic audio filters."""
    if not fx_spec:
        return np.asarray(audio, dtype=np.float32)
    items = fx_spec if isinstance(fx_spec, (list, tuple)) else [fx_spec]
    out = np.asarray(audio, dtype=np.float32)
    for item in items:
        if isinstance(item, str):
            key = item.strip().lower()
            if key not in AUDIO_FX_PRESETS:
                raise KeyError(f'Unknown audio fx preset {item!r}; choose from {sorted(AUDIO_FX_PRESETS)}')
            spec = dict(AUDIO_FX_PRESETS[key])
        elif isinstance(item, dict):
            spec = dict(item)
        else:
            raise TypeError(f'Invalid audio fx spec: {item!r}')

        kind = str(spec.pop('type', spec.pop('preset', ''))).strip().lower()
        if kind in AUDIO_FX_PRESETS and kind not in ('memory', 'radio', 'highpass', 'tilt'):
            merged = dict(AUDIO_FX_PRESETS[kind])
            merged.update(spec)
            spec = merged
            kind = str(spec.pop('type'))

        if kind == 'memory':
            out = filter_memory_lpf(out, sr=sr, **spec)
        elif kind == 'radio':
            out = filter_radio_voice(out, sr=sr, **spec)
        elif kind == 'highpass':
            out = filter_highpass(out, sr=sr, **spec)
        elif kind == 'tilt':
            out = filter_tilt(out, sr=sr, **spec)
        else:
            raise KeyError(f'Unknown audio fx type {kind!r}')
    return out


def sidechain_duck(target_bus: np.ndarray, trigger_bus: np.ndarray, *,
                   depth: float = 0.45, attack_ms: float = 18.0, release_ms: float = 380.0,
                   threshold: float = 0.03, sr: int = RATE) -> np.ndarray:
    """Asymmetric broadcast sidechain ducker (fast attack, smooth musical release)."""
    target = np.asarray(target_bus, dtype=np.float32)
    trig = np.asarray(trigger_bus, dtype=np.float32)
    n = len(target)
    if n == 0 or depth <= 0.0:
        return target.copy()
    mono = np.max(np.abs(trig), axis=1) if trig.ndim == 2 else np.abs(trig)
    if len(mono) < n:
        mono = np.pad(mono, (0, n - len(mono)))
    else:
        mono = mono[:n]

    hop = max(64, round(sr * 0.005))  # 5 ms envelope blocks
    idx = np.arange(0, n, hop)
    peaks = np.maximum.reduceat(mono, idx)
    thr = max(1e-4, float(threshold))
    drive = np.clip((peaks - thr) / max(1e-4, 0.14 - thr * 0.5), 0.0, 1.0)

    dt_ms = (hop / sr) * 1000.0
    a_att = 1.0 - exp(-dt_ms / max(1.0, float(attack_ms)))
    a_rel = 1.0 - exp(-dt_ms / max(1.0, float(release_ms)))

    env_blk = np.empty_like(drive, dtype=np.float32)
    cur = 0.0
    for i, val in enumerate(drive):
        v = float(val)
        cur += (a_att if v > cur else a_rel) * (v - cur)
        env_blk[i] = cur

    env = np.interp(np.arange(n, dtype=np.float32), idx.astype(np.float32), env_blk).astype(np.float32)
    gain = 1.0 - env * clamp(float(depth))
    if target.ndim == 2:
        gain = gain[:, None]
    return np.nan_to_num(target * gain, nan=0.0).astype(np.float32)


def sidechain_swell(score_bus: np.ndarray, windows, *, swell_db: float = 3.0,
                    ramp_s: float = 0.65, sr: int = RATE) -> np.ndarray:
    """Swell score loudness gently inside emotional reveal windows, returning smoothly to unity."""
    score = np.asarray(score_bus, dtype=np.float32)
    n = len(score)
    if n == 0 or not windows:
        return score.copy()

    gain = np.ones(n, dtype=np.float32)
    for win in windows:
        if isinstance(win, dict):
            s0 = float(win['start'])
            s1 = float(win['end'])
            db = float(win.get('db', swell_db))
            rp = max(0.02, float(win.get('ramp', ramp_s)))
        else:
            s0 = float(win[0])
            s1 = float(win[1])
            db = float(win[2]) if len(win) > 2 else float(swell_db)
            rp = max(0.02, float(win[3]) if len(win) > 3 else float(ramp_s))
        if s1 <= s0:
            continue
        i0 = max(0, min(n, round(s0 * sr)))
        i1 = max(i0, min(n, round(s1 * sr)))
        span = i1 - i0
        if span <= 0:
            continue
        target_g = float(10.0 ** (db / 20.0))
        r_samp = min(span // 2, round(rp * sr))
        env = np.ones(span, dtype=np.float32)
        if r_samp > 0:
            u = np.linspace(0.0, 1.0, r_samp, dtype=np.float32)
            half = 0.5 - 0.5 * np.cos(u * np.float32(pi))
            env[:r_samp] = half
            env[-r_samp:] = half[::-1]
        seg_gain = 1.0 + (target_g - 1.0) * env
        gain[i0:i1] = np.maximum(gain[i0:i1], seg_gain) if target_g >= 1.0 else np.minimum(gain[i0:i1], seg_gain)

    if score.ndim == 2:
        gain = gain[:, None]
    return np.clip(np.nan_to_num(score * gain, nan=0.0), -1.0, 1.0).astype(np.float32)

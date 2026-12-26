"""Multi-plane 3D paper-cut diorama camera, perspective cutouts, and safe-framing guides."""
from contextlib import contextmanager
from math import cos, radians, sin
import skia as sk
from .core import FPS
from .draw import clamp, ease, lerp
from .press import MONOCHROME, cut

# Canonical depth planes for a 3-5 plane 3D paper-cut shadowbox.
Z_SKY = 0.25    # Far sky, horizon ridges, distant cities
Z_BACK = 0.40   # Distant landmarks, past-self memory echoes
Z_MID = 0.58    # Midground props, secondary silhouettes
Z_HERO = 1.00   # Focal character / macro prop unity plane
Z_NEAR = 1.24   # Near props, table edges, railings
Z_FORE = 1.45   # Foreground architectural/environmental framing cutouts

ARCHETYPES = {
    'foreground_frame': {
        'aspect': '16:9',
        'z_range': (1.35, 1.50),
        'isolate_frame': True,
        'description': 'Open-center architectural or environmental frame (gates, kitchen shelves/curtains, doorways, skyscrapers, branches, windows) the camera pushes through.',
    },
    'hero_prop': {
        'aspect': '1:1',
        'z_range': (0.95, 1.10),
        'isolate_frame': False,
        'description': 'Primary character or macro prop with thick white paper-cutout sticker border and rich halftone risograph ink texture.',
    },
    'midground_echo': {
        'aspect': '1:1',
        'z_range': (0.35, 0.75),
        'isolate_frame': False,
        'description': 'Secondary environmental prop, distant silhouette, or translucent past-self memory echo.',
    },
}

# Built-in 1600 x 900 safe-framing geometry so top-edge foreground props clear character eyelines.
SAFE_FRAME = {
    'stage': (1600, 900),
    'center': (800, 450),
    'top_fg_max_y': 215,          # Hanging pans, branches, lintels should terminate above y=215
    'eyeline_band': (250, 430),   # Hero character eye band — keep clear of top occluders
    'hero_window': (240, 220, 1360, 760),  # Open central staging area for hero subjects
    'subtitle_y': 785,            # Keep bottom 115 px clear for captions / closing credits
    'title_margin': (110, 72),    # Safe outer margin for Swiss typography & telemetry counters
}


class DioramaCam:
    """True 3D perspective shadowbox camera operating on logical 1600 x 900 depth planes."""

    def __init__(self, x=0.0, y=0.0, push=0.0, roll=0.0, *,
                 cam_x=None, cam_y=None, cam_push=None,
                 cx=800.0, cy=450.0, focal=1.0,
                 dof=0.0, focus_z=1.0, dof_far=0.60, dof_near=1.35,
                 focus_band=None):
        self.x = float(x if cam_x is None else cam_x)
        self.y = float(y if cam_y is None else cam_y)
        self.push = float(push if cam_push is None else cam_push)
        self.roll = float(roll)
        self.cx = float(cx)
        self.cy = float(cy)
        self.focal = max(0.1, float(focal))
        self.dof = max(0.0, float(dof))
        self.focus_z = float(focus_z)
        self.dof_far = float(dof_far)
        self.dof_near = float(dof_near)
        self.focus_band = focus_band

    @classmethod
    def dolly(cls, q, *, push=(0.0, 0.22), pan_x=(0.0, 0.0), pan_y=(0.0, 0.0),
              roll=(0.0, 0.0), focus_z=1.0, dof=0.0, easing=True, **kwargs):
        """Construct an interpolated 3D camera at normalized progress q in [0, 1].

        `focus_z` and `dof` accept either a constant scalar or a `(start, end)` pair
        for smooth animated rack-focus transitions.
        """
        u = ease(q) if easing else clamp(q)
        if isinstance(focus_z, (tuple, list)):
            fz = round(lerp(float(focus_z[0]), float(focus_z[1]), u) / 0.025) * 0.025
        else:
            fz = float(focus_z)
        if isinstance(dof, (tuple, list)):
            df = lerp(float(dof[0]), float(dof[1]), u)
        else:
            df = float(dof)
        return cls(
            x=lerp(pan_x[0], pan_x[1], u),
            y=lerp(pan_y[0], pan_y[1], u),
            push=lerp(push[0], push[1], u),
            roll=lerp(roll[0], roll[1], u),
            focus_z=fz,
            dof=df,
            **kwargs,
        )

    def scale_for(self, z):
        """Perspective magnification and lens pass-through visibility for depth plane z."""
        z = max(0.05, float(z))
        denom = 1.0 - (self.push * z / self.focal)
        if denom <= 0.06:
            return 1.0 / 0.06, 0.0
        vis = 1.0 if denom >= 0.22 else clamp((denom - 0.06) / 0.16)
        return 1.0 / denom, vis

    def project(self, x, y, z=1.0):
        """Project stage point (x, y) on plane z into screen (sx, sy, scale, visibility)."""
        z = max(0.05, float(z))
        scale, vis = self.scale_for(z)
        wx = x - self.x * z
        wy = y - self.y * z
        dx = (wx - self.cx) * scale
        dy = (wy - self.cy) * scale
        if self.roll:
            rad = radians(self.roll)
            c, s = cos(rad), sin(rad)
            rx = dx * c - dy * s
            ry = dx * s + dy * c
            dx, dy = rx, ry
        return self.cx + dx, self.cy + dy, scale, vis

    def shadow_for(self, z, base=12.0):
        """Quantized depth-scaled shadow offset so Skia plate caches stay hot across frames."""
        if not base or base <= 0:
            return 0.0
        z = max(0.05, float(z))
        raw = float(base) * (0.28 + 0.72 * z)
        return round(raw * 2.0) / 2.0

    def blur_for(self, z):
        """Shallow depth-of-field blur (quantized to 0.5 px) anchored around `self.focus_z`."""
        if self.dof <= 0:
            return 0.0
        z = max(0.05, float(z))
        if self.focus_band is not None:
            if isinstance(self.focus_band, (tuple, list)):
                lo = self.focus_z - max(0.0, float(self.focus_band[0]))
                hi = self.focus_z + max(0.0, float(self.focus_band[1]))
            else:
                hb = max(0.0, float(self.focus_band))
                lo, hi = self.focus_z - hb, self.focus_z + hb
        else:
            shift = self.focus_z - 1.0
            lo = self.dof_far + shift
            hi = self.dof_near + shift
        if z < lo:
            raw = self.dof * (lo - z) * 10.0
        elif z > hi:
            raw = self.dof * (z - hi) * 14.0
        else:
            return 0.0
        from .grade import is_smooth
        if is_smooth():
            return min(20.0, raw)
        return round(min(20.0, raw) * 2.0) / 2.0

    @contextmanager
    def plane(self, d, z=1.0, *, apply_dof=False, blur=None):
        """Transform procedural Skia geometry onto depth plane z with exact 3D parallax and optional DOF."""
        z = max(0.05, float(z))
        scale, vis = self.scale_for(z)
        eff_blur = float(blur) if blur is not None else (self.blur_for(z) if apply_dof else 0.0)
        d.c.save()
        layered = False
        try:
            d.c.translate(self.cx, self.cy)
            if self.roll:
                d.c.rotate(self.roll)
            d.c.scale(scale, scale)
            d.c.translate(-self.cx - self.x * z, -self.cy - self.y * z)
            if eff_blur > 0.05 or vis < 1.0:
                p = sk.Paint(AntiAlias=True)
                if vis < 1.0:
                    p.setAlphaf(clamp(vis))
                if eff_blur > 0.05:
                    sigma = eff_blur / max(0.25, scale)
                    p.setImageFilter(sk.ImageFilters.Blur(sigma, sigma))
                d.c.saveLayer(None, p)
                layered = True
            yield vis
        finally:
            if layered:
                d.c.restore()
            d.c.restore()

    def cut(self, d, file, x, y, width, z=1.0, **kwargs):
        """Render a transparent plate on plane z through this camera."""
        p_cut(d, self, file, x, y, width, z=z, **kwargs)

    def frame(self, d, file, z=Z_FORE, *, width=1640, x=800, y=450, shadow=14.0, **kwargs):
        """Render a 16:9 open-center foreground framing cutout on a near plane (z=1.35-1.50)."""
        p_cut(d, self, file, x, y, width, z=z, shadow=shadow, **kwargs)


def _as_cam(cam):
    if isinstance(cam, DioramaCam):
        return cam
    if isinstance(cam, (tuple, list)):
        if len(cam) == 3:
            return DioramaCam(cam[0], cam[1], cam[2])
        if len(cam) == 4:
            return DioramaCam(cam[0], cam[1], cam[2], cam[3])
    raise TypeError('cam must be a DioramaCam or a (cam_x, cam_y, cam_push[, roll]) tuple')


def p_cut(d, cam, file, x, y, width, z=1.0, *, pin=(0.5, 0.5), angle=0.0,
          alpha=1.0, blur=None, shadow=None, tint=None, nominal=None, character=False):
    """Draw a paper-cut plate with true 3D perspective displacement, depth shadow, and optional DOF."""
    if alpha <= 0 or width <= 0:
        return
    c = _as_cam(cam)
    sx, sy, scale, vis = c.project(x, y, z)
    eff_alpha = alpha * vis
    if eff_alpha <= 0.002:
        return
    if shadow is None:
        eff_shadow = c.shadow_for(z, 10.0) if z >= 0.45 else 0.0
    else:
        eff_shadow = c.shadow_for(z, shadow) if shadow > 0 else 0.0
    eff_blur = c.blur_for(z) if blur is None else float(blur)
    # Keep nominal fixed at base width so press.plate caches across dolly frames.
    options = dict(pin=pin, angle=angle + c.roll, alpha=eff_alpha,
                   blur=eff_blur, shadow=eff_shadow, tint=MONOCHROME if character else tint,
                   nominal=nominal or width)
    if character and d.h > d.w:
        # Keep the projected anchor on the legacy stage. Equalize its axis
        # scales before rotating the plate, so a face stays in proportion.
        with d.group(sx, sy):
            matrix = d.c.getTotalMatrix()
            sx_len, sy_len = (v.length() for v in matrix.mapVectors([(1, 0), (0, 1)]))
            d.c.scale(1, sx_len / max(sy_len, 1e-8))
            cut(d, file, 0, 0, width * scale, **options)
    else:
        cut(d, file, sx, sy, width * scale, **options)


def check_eyeline_clearance(fg_bottom_y, eyeline_y=None, min_clearance=45.0):
    """Verify a top-edge foreground prop clears the character eyeline band."""
    eye = SAFE_FRAME['eyeline_band'][0] if eyeline_y is None else float(eyeline_y)
    clearance = eye - float(fg_bottom_y)
    return {
        'ok': clearance >= min_clearance,
        'clearance_px': round(clearance, 1),
        'min_clearance_px': float(min_clearance),
        'recommended_max_bottom_y': round(eye - min_clearance, 1),
    }


def safe_top_prop_y(prop_height, *, eyeline_y=None, clearance=55.0, pin_y=0.0):
    """Return a safe placement y for a top-edge hanging prop (pans, branches, eaves)."""
    eye = SAFE_FRAME['eyeline_band'][0] if eyeline_y is None else float(eyeline_y)
    max_bottom = min(SAFE_FRAME['top_fg_max_y'], eye - clearance)
    return round(max_bottom - float(prop_height) * (1.0 - float(pin_y)), 1)


def draw_safe_guides(d, alpha=0.42):
    """Overlay safe-framing guides for storyboard visual QA (eyeline, fg top clearance, title/sub zones)."""
    mx, my = SAFE_FRAME['title_margin']
    eye_top, eye_bot = SAFE_FRAME['eyeline_band']
    top_fg = SAFE_FRAME['top_fg_max_y']
    sub_y = SAFE_FRAME['subtitle_y']
    hx0, hy0, hx1, hy1 = SAFE_FRAME['hero_window']

    # Title-safe outer frame.
    d.rect(mx, my, 1600 - 2 * mx, 900 - 2 * my, '72D6AF', edge=2, a=alpha)
    # Hero central open staging window.
    d.rect(hx0, hy0, hx1 - hx0, hy1 - hy0, 'FFBA44', edge=2, a=alpha * 0.85)
    # Top foreground clearance line (props should stay above this line).
    d.line(0, top_fg, 1600, top_fg, 'FF8165', 2.5, alpha)
    d.text('TOP FG MAX', 18, top_fg - 14, 18, 'FF8165', 700, align='left', a=min(1.0, alpha * 1.6))
    # Character eyeline band.
    d.rect(0, eye_top, 1600, eye_bot - eye_top, '739CFF', a=alpha * 0.18)
    d.line(0, eye_top, 1600, eye_top, '739CFF', 2, alpha)
    d.line(0, eye_bot, 1600, eye_bot, '739CFF', 2, alpha)
    d.text('EYELINE BAND', 18, eye_top + 18, 18, '739CFF', 700, align='left', a=min(1.0, alpha * 1.6))
    # Subtitle safe band.
    d.line(0, sub_y, 1600, sub_y, 'F5F1E9', 2, alpha)
    d.text('CAPTIONS', 18, sub_y + 20, 18, 'F5F1E9', 700, align='left', a=min(1.0, alpha * 1.6))


def qa_moments(shots, *, target=18, extras=()):
    """Generate an 18-20 panel storyboard moment list covering every shot, extras, and title cards."""
    if not shots:
        return []
    total_frames = shots[-1][2]
    max_t = max(0.0, (total_frames - 1) / FPS)
    target = max(len(shots), int(target))
    counts = [[a, b, 1] for _, a, b, _ in shots]
    extra_valid = sorted({round(float(t), 3) for t in extras if 0.0 <= float(t) <= max_t})
    remaining = max(0, target - len(shots) - len(extra_valid))
    for _ in range(remaining):
        widest = max(counts, key=lambda s: (s[1] - s[0]) / s[2])
        widest[2] += 1

    times = []
    for a, b, n in counts:
        span = max(1, b - a - 1)
        for i in range(n):
            f = a + round(span * (i + 0.5) / n)
            times.append(round(min(max_t, f / FPS), 3))
    times.extend(extra_valid)
    return sorted(dict.fromkeys(times))

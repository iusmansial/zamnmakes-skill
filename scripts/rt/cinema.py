"""Story-driven procedural effects, 3D kinetic props, optical metaphors, and stratified atmosphere."""
from inspect import signature
from math import cos, floor, pi, sin
import skia as sk
from .draw import clamp, color, ease, lerp, paint
from .press import INK, IVORY, RED, cut
from .printshop import palette, rand
from .type import strikethrough, tracked_text


def _invoke(fn, d, *args):
    """Call user drawing callbacks flexibly whether they take 0, 1 (d), or more positional args."""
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
# 1. 3D Perspective Props & Flips
# ---------------------------------------------------------------------------

def card_flip(d, q, front_fn, back_fn, *, x=800, y=450, w=560, h=380,
              tilt=0.0, axis='y', shadow=True, paper='F6EBD2', border=14,
              ink=INK, perspective=0.14):
    """Turn over a photograph, train ticket, postcard, or letter in 3D with dynamic drop shadow.

    front_fn and back_fn draw in local card coordinates centered at (0, 0) within (-w/2..w/2, -h/2..h/2).
    """
    u = ease(q)
    angle_rad = u * pi
    cos_a = cos(angle_rad)
    sin_a = sin(angle_rad)
    flip_scale = abs(cos_a)
    lift_y = -24.0 * sin_a

    # Dynamic drop shadow widens and softens as the card lifts through the midpoint.
    if shadow:
        sh_dx = 14.0 + 36.0 * sin_a
        sh_dy = 18.0 + 42.0 * sin_a
        sh_a = 0.34 * (1.0 - 0.35 * sin_a)
        sh_sx = max(0.06, flip_scale) if axis == 'y' else 1.0
        sh_sy = max(0.06, flip_scale) if axis == 'x' else 1.0
        d.c.save()
        try:
            d.c.translate(x + sh_dx, y + sh_dy)
            if tilt:
                d.c.rotate(tilt)
            d.c.scale(sh_sx, sh_sy)
            sh_paint = sk.Paint(AntiAlias=True)
            sh_paint.setColor(color(ink, sh_a))
            sh_paint.setImageFilter(sk.ImageFilters.Blur(6.0 + 12.0 * sin_a, 6.0 + 12.0 * sin_a))
            d.c.drawRoundRect(sk.Rect.MakeXYWH(-w / 2, -h / 2, w, h), 6, 6, sh_paint)
        finally:
            d.c.restore()

    d.c.save()
    try:
        d.c.translate(x, y + lift_y)
        if tilt:
            d.c.rotate(tilt)
        # Subtle perspective skew during mid-turn.
        skew = perspective * sin_a * (1.0 if cos_a >= 0 else -1.0)
        if axis == 'y':
            d.c.skew(0.0, skew)
            d.c.scale(max(0.004, flip_scale), 1.0)
        else:
            d.c.skew(skew, 0.0)
            d.c.scale(1.0, max(0.004, flip_scale))

        # Thick cardstock edge thickness highlight right near the 90-degree midpoint.
        if flip_scale < 0.14:
            edge_w = 10.0 / max(0.02, flip_scale)
            d.rect(-w / 2 - edge_w * 0.25, -h / 2, w + edge_w * 0.5, h, paper, r=5)

        # Card paper base & border.
        d.rect(-w / 2, -h / 2, w, h, paper, r=5)
        d.rect(-w / 2, -h / 2, w, h, ink, r=5, a=0.22, edge=2.0)

        # Clip interior art cleanly inside card border.
        d.c.save()
        try:
            d.clip(-w / 2 + border, -h / 2 + border, max(2, w - 2 * border), max(2, h - 2 * border), 3)
            if u < 0.5:
                _invoke(front_fn, d)
            else:
                _invoke(back_fn, d)
        finally:
            d.c.restore()

        # Directional raking light / shade across the turning card face.
        shade_a = 0.24 * sin_a
        if shade_a > 0.005:
            d.rect(-w / 2, -h / 2, w, h, ink if cos_a < 0 else 'FFFFFF', r=5, a=shade_a * 0.55)
    finally:
        d.c.restore()


def page_unfold(d, q, draw_fn=None, *, x=800, y=450, w=880, h=560,
                paper='F6EEDB', cover='2D2924', ink=INK, accent=RED,
                lines=None, strikethroughs=None, tilt=-1.5, rule_col='B8AE9A'):
    """Open a notebook, ledger, or letter with hinged fold physics and progressive line reveals."""
    u = ease(q)
    open_u = ease(clamp(q / 0.52))
    reveal_u = ease(clamp((q - 0.30) / 0.70))
    half_w = w * 0.5

    d.c.save()
    try:
        d.c.translate(x, y)
        if tilt:
            d.c.rotate(tilt * (1.0 - 0.5 * open_u))

        # Cast table shadow expands as spread opens.
        vis_w = half_w * (1.0 + open_u)
        left_edge = -half_w * open_u
        d.rect(left_edge + 14, -h / 2 + 18, vis_w, h, ink, r=6, a=0.28)

        # Right static base page.
        d.rect(0, -h / 2, half_w, h, paper, r=3)
        d.rect(0, -h / 2, half_w, h, ink, r=3, a=0.22, edge=2)

        # Hinged left page unfolding from spine (0, 0).
        if open_u < 0.5:
            # Cover side still lifting from right toward spine.
            fold_s = max(0.01, cos(open_u * pi))
            d.c.save()
            d.c.scale(fold_s, 1.0)
            d.rect(0, -h / 2, half_w, h, cover, r=3)
            d.rect(18, -h / 2 + 18, half_w - 36, h - 36, accent, r=2, a=0.65, edge=2)
            d.c.restore()
        else:
            # Interior left page laying open to the left of the spine.
            fold_s = max(0.01, -cos(open_u * pi))
            d.c.save()
            d.c.scale(fold_s, 1.0)
            d.rect(-half_w, -h / 2, half_w, h, paper, r=3)
            d.rect(-half_w, -h / 2, half_w, h, ink, r=3, a=0.22, edge=2)
            d.c.restore()

        # Clip open interior content to active spread bounds.
        spread_x = -half_w * max(0.0, -cos(open_u * pi)) if open_u >= 0.5 else 0.0
        spread_w = half_w - spread_x
        if open_u >= 0.45 and spread_w > 12:
            d.c.save()
            try:
                d.clip(spread_x + 12, -h / 2 + 12, max(2, spread_w - 24), h - 24, 2)
                # Subtle ruled notebook lines.
                for j in range(1, 10):
                    ry = -h / 2 + 64 + j * ((h - 110) / 9.0)
                    d.line(-half_w + 34, ry, half_w - 34, ry, rule_col, 1.1, 0.42 * open_u)
                # Optional progressive text lines + pencil strike-throughs.
                if lines:
                    n = len(lines)
                    strike_set = set(strikethroughs or ())
                    for idx, entry in enumerate(lines):
                        if isinstance(entry, (tuple, list)):
                            txt, do_strike = str(entry[0]), bool(entry[1])
                        else:
                            txt, do_strike = str(entry), idx in strike_set
                        lq = clamp((reveal_u * (n + 1.2) - idx) / 1.1)
                        lu = ease(lq)
                        if lu <= 0.001:
                            continue
                        ry = -h / 2 + 88 + idx * min(54.0, (h - 140) / max(1, n))
                        px = -half_w + 52 if open_u > 0.7 else 36
                        d.text(txt, px, ry, 28, ink, 600, align='left',
                               limit=int(w - 110), a=lu * 0.92)
                        if do_strike and lq > 0.55:
                            sq = clamp((lq - 0.55) / 0.45)
                            strikethrough(d, px - 6, min(half_w - 46, px + len(txt) * 16.5),
                                          ry + 1, sq, col=accent, weight=3.4, seed=idx + 3)
                if draw_fn is not None:
                    _invoke(draw_fn, d, reveal_u)
            finally:
                d.c.restore()

        # Center binding gutter shadow.
        gutter = sk.GradientShader.MakeLinear(
            [(-24, 0), (24, 0)],
            [color(ink, 0.0), color(ink, 0.24 * open_u), color(ink, 0.0)],
            [0.0, 0.5, 1.0],
        )
        d.rect(-24, -h / 2, 48, h, gutter)
        d.line(0, -h / 2, 0, h / 2, ink, 2.0, 0.45 * open_u)
    finally:
        d.c.restore()


def door_part(d, q, reveal_fn=None, *, x=800, y=450, gap=1600,
              leaf_col=INK, trim_col=IVORY, accent=RED, style='door', shadow=True):
    """3D foreground doorway or pleated curtain reveal parting outward from center."""
    if reveal_fn is not None:
        _invoke(reveal_fn, d)
    u = ease(q)
    if u >= 0.999:
        return
    half = gap * 0.5
    if style == 'curtain':
        for side in (-1, 1):
            anchor_x = x + side * half
            inner_x = x + side * (half * u * 1.06)
            span = abs(anchor_x - inner_x)
            if span <= 2:
                continue
            folds = 6
            pts = [(anchor_x, -20), (inner_x, -20)]
            for k in range(24):
                p = k / 23.0
                wave = side * (16.0 * sin(p * pi * 3.0 + u * 5.0) + 22.0 * u * p * p)
                pts.append((inner_x + wave, -20 + 940 * p))
            pts.append((anchor_x, 920))
            if shadow:
                d.path([(px - side * 18, py) for px, py in pts], INK, a=0.32 * (1.0 - u))
            d.path(pts, leaf_col)
            # Soft pleated shade bands.
            for f in range(folds):
                fx = lerp(inner_x, anchor_x, (f + 0.35) / folds)
                d.line(fx, 0, fx + side * 18 * u, 900, trim_col, 3.0, 0.09)
            d.line(inner_x, 0, inner_x + side * 22 * u, 900, accent, 5.0, 0.72 * (1.0 - 0.5 * u))
        return

    # Architectural hinged double doors foreshortening in 3D as they swing open.
    swing = max(0.05, cos(u * pi * 0.47))
    open_offset = half * (u ** 1.15)
    for side in (-1, 1):
        hinge_x = x + side * (half + open_offset * 0.38)
        leaf_w = half * swing
        x0 = hinge_x - leaf_w if side == 1 else hinge_x
        if shadow:
            d.rect(x0 - side * 24, 0, leaf_w + 24, 900, INK, a=0.30 * (1.0 - u))
        d.rect(x0, 0, leaf_w, 900, leaf_col)
        # Architectural inset panels & vertical stile trim.
        if leaf_w > 60:
            inset = min(46.0, leaf_w * 0.14)
            pw = max(10.0, leaf_w - inset * 2)
            d.rect(x0 + inset, 84, pw, 320, trim_col, r=2, a=0.14, edge=3.0)
            d.rect(x0 + inset, 456, pw, 340, trim_col, r=2, a=0.14, edge=3.0)
            # Door handle near inner meeting edge.
            hx = x0 + 28 if side == 1 else x0 + leaf_w - 28
            d.rect(hx - 6, 438, 12, 68, accent, r=5, a=0.88)
        # Warm light spill along meeting edge.
        edge_x = x0 if side == 1 else x0 + leaf_w
        d.line(edge_x, 0, edge_x, 900, trim_col, 4.0, 0.55 * (1.0 - 0.6 * u))


# ---------------------------------------------------------------------------
# 2. Visual Metaphors & Optical Storytelling
# ---------------------------------------------------------------------------

def iris_tunnel(d, radius, center=(800, 450), col='0B0B0F', feather=65,
                *, shape='circle', alpha=1.0):
    """Subjective vision mask: tunnel vision, spotlight isolation, or keyhole peek."""
    if alpha <= 0:
        return
    cx, cy = center
    r = max(1.0, float(radius))
    f = max(2.0, float(feather))

    if shape == 'circle':
        inner = max(0.0, r - f * 0.45)
        outer = max(inner + 1.0, r + f * 0.55)
        max_r = max(outer + 2.0, 2000.0)
        stops = [0.0, min(0.998, inner / max_r), min(0.999, outer / max_r), 1.0]
        cols = [color(col, 0.0), color(col, 0.0), color(col, alpha), color(col, alpha)]
        shader = sk.GradientShader.MakeRadial((cx, cy), max_r, cols, stops)
        p = sk.Paint(AntiAlias=True)
        p.setShader(shader)
        d.c.drawRect(sk.Rect.MakeXYWH(-40, -40, 1680, 980), p)
        return

    # Keyhole or oval subjective mask using EvenOdd path + optional blur feather.
    path = sk.Path()
    path.setFillType(sk.PathFillType.kEvenOdd)
    path.addRect(sk.Rect.MakeXYWH(-160, -160, 1920, 1220))
    if shape == 'keyhole':
        path.addCircle(cx, cy - r * 0.28, r * 0.58)
        trap = sk.Path()
        trap.moveTo(cx - r * 0.24, cy + r * 0.08)
        trap.lineTo(cx + r * 0.24, cy + r * 0.08)
        trap.lineTo(cx + r * 0.44, cy + r * 1.15)
        trap.lineTo(cx - r * 0.44, cy + r * 1.15)
        trap.close()
        path.addPath(trap)
    else:  # oval
        path.addOval(sk.Rect.MakeXYWH(cx - r * 1.25, cy - r * 0.85, r * 2.5, r * 1.7))

    p = sk.Paint(AntiAlias=True)
    p.setColor(color(col, alpha))
    if f > 3:
        p.setImageFilter(sk.ImageFilters.Blur(f * 0.32, f * 0.32))
    d.c.drawPath(path, p)


def viewfinder_hud(d, frame_num=1, fstop='f/2.8', shutter='1/125', *, iso=400,
                   col=IVORY, accent=RED, alpha=0.86, rec=False, focus_box=True,
                   label=None, t=0.0):
    """Optical camera / archival memory viewfinder HUD overlay."""
    if alpha <= 0:
        return
    m_x, m_y = 76, 56
    arm = 46
    # Corner crop L-brackets.
    for cx, sx in ((m_x, 1), (1600 - m_x, -1)):
        for cy, sy in ((m_y, 1), (900 - m_y, -1)):
            d.line(cx, cy, cx + arm * sx, cy, col, 3.0, alpha)
            d.line(cx, cy, cx, cy + arm * sy, col, 3.0, alpha)

    # Subtle rule-of-thirds cross ticks.
    for tx in (533, 1067):
        for ty in (300, 600):
            d.line(tx - 10, ty, tx + 10, ty, col, 1.5, alpha * 0.35)
            d.line(tx, ty - 10, tx, ty + 10, col, 1.5, alpha * 0.35)

    # Center split-prism / focus reticle.
    if focus_box:
        fx, fy, fw, fh = 800, 450, 148, 98
        for sx in (-1, 1):
            for sy in (-1, 1):
                bx = fx + sx * fw * 0.5
                by = fy + sy * fh * 0.5
                d.line(bx, by, bx - sx * 22, by, col, 2.2, alpha * 0.72)
                d.line(bx, by, bx, by - sy * 18, col, 2.2, alpha * 0.72)
        d.line(fx - 12, fy, fx + 12, fy, accent, 1.8, alpha * 0.75)
        d.line(fx, fy - 12, fx, fy + 12, accent, 1.8, alpha * 0.75)

    # Top-left frame counter & optional REC pulse.
    tracked_text(d, f'FRAME {int(frame_num):02d}', m_x + 16, m_y + 30, 22, col,
                 weight=700, tracking=0.12, align='left', limit=0, alpha=alpha)
    if rec:
        blink = 0.35 + 0.65 * (0.5 + 0.5 * sin(t * 6.0))
        d.dot(1600 - m_x - 86, m_y + 28, 7.5, accent, alpha * blink)
        tracked_text(d, 'REC', 1600 - m_x - 16, m_y + 30, 22, accent,
                     weight=800, tracking=0.14, align='right', limit=0, alpha=alpha * blink)
    elif label:
        tracked_text(d, str(label).upper(), 1600 - m_x - 16, m_y + 30, 20, col,
                     weight=600, tracking=0.12, align='right', limit=420, alpha=alpha * 0.80)

    # Bottom technical exposure strip.
    by = 900 - m_y - 26
    strip = f'{fstop}    {shutter}    ISO {iso}'
    tracked_text(d, strip, 800, by, 21, col, weight=600, tracking=0.10, align='center', limit=0, alpha=alpha * 0.88)
    # Exposure scale ticks.
    for j in range(-6, 7):
        tx = 800 + j * 16
        th = 9 if j % 3 == 0 else 5
        d.line(tx, by - 26, tx, by - 26 - th, accent if j == 0 else col, 1.8, alpha * 0.65)


def memory_echo(d, plate, x, y, width, alpha=0.35, blur=4.0, *, tint='FFB734',
                glow_col=None, pin=(0.5, 0.5), angle=0.0, drift=(0.0, 0.0), nominal=None):
    """Translucent golden/tinted past-self echo layered behind present-day subjects."""
    if alpha <= 0 or width <= 0:
        return
    px = x + drift[0]
    py = y + drift[1]
    if glow_col or tint:
        d.glow(px, py, width * 0.55, glow_col or tint, alpha * 0.34)
    cut(
        d, plate, px, py, width,
        pin=pin, angle=angle, alpha=alpha,
        blur=blur, shadow=0, tint=tint,
        nominal=nominal or width,
    )


def receding_time(d, q, *, mode='windows', items=None, count=8,
                  colors='afterhours', focal=(800, 420), alpha=1.0):
    """Multi-plane perspective time-lapse montage: receding windows, climbing floors, or drifting slips."""
    if alpha <= 0:
        return
    ink, paper, signal, second, light, shadow = palette(colors)
    fx, fy = focal

    if mode == 'floors':
        # Climbing elevator floor planes rushing downward with ascending floor markers.
        for j in range(count):
            p = (j / count + q * 1.45) % 1.0
            y_pos = lerp(-80, 980, p)
            band_h = 18 + 38 * p
            a = alpha * sin(p * pi) * 0.65
            d.rect(140, y_pos, 1320, band_h, shadow, r=3, a=a * 0.55)
            d.line(140, y_pos, 1460, y_pos, light, 2.2, a)
            floor_num = int(1 + round(q * 38) + (count - j))
            tracked_text(d, f'FL {floor_num:02d}', 186, y_pos - 16, 22, paper,
                         weight=700, tracking=0.10, align='left', limit=0, alpha=a)
        return

    if mode in ('cards', 'notifications'):
        labels = list(items) if items else [
            'MISSED CALL', '2:14 AM', 'UNREAD', 'STILL AWAKE?',
            'VOICEMAIL (1)', 'DELIVERED', 'NO REPLY', '7 YEARS AGO',
        ]
        for j in range(count):
            depth = ((j / count) + q * 0.9) % 1.0
            scale = 0.22 + 1.15 * (depth ** 1.4)
            side = -1 if j % 2 == 0 else 1
            ox = fx + side * (160 + 360 * rand(j + 11)) * scale
            oy = fy + (rand(j + 37) - 0.5) * 420 * scale
            a = alpha * sin(depth * pi) * 0.82
            cw, ch = 260 * scale, 76 * scale
            with d.group(ox, oy, 1.0, side * (4.0 * (1.0 - depth))):
                d.rect(-cw / 2, -ch / 2, cw, ch, paper, r=8 * scale, a=a * 0.92)
                d.rect(-cw / 2, -ch / 2, 8 * scale, ch, signal if j % 3 == 0 else second, r=3 * scale, a=a)
                if cw > 95:
                    d.text(labels[j % len(labels)], 0, 0, max(12, round(20 * scale)),
                           ink, 700, align='center', limit=int(cw - 32), a=a)
        return

    # Default 'windows' or 'frames': shrinking glowing openings along a depth corridor.
    for j in range(count):
        depth = 1.0 - ((j / count + q * 0.85) % 1.0)  # 1.0 near -> 0.0 distant vanishing point
        scale = 0.08 + 1.05 * (depth ** 1.7)
        a = alpha * clamp(sin(depth * pi) * 1.2)
        if mode == 'frames':
            rw, rh = 960 * scale, 560 * scale
            d.rect(fx - rw / 2, fy - rh / 2, rw, rh, light if j % 2 else paper, r=4, a=a * 0.55, edge=3.0 * scale + 1.0)
        else:
            side = -1 if j % 2 == 0 else 1
            wx = fx + side * 480 * scale
            wy = fy + (rand(j + 5) - 0.45) * 260 * scale
            ww, wh = 128 * scale, 180 * scale
            d.glow(wx, wy, ww * 1.1, light, a * 0.25)
            d.rect(wx - ww / 2, wy - wh / 2, ww, wh, light, r=2, a=a * 0.88)
            d.line(wx, wy - wh / 2, wx, wy + wh / 2, ink, max(1.5, 4 * scale), a * 0.75)
            d.line(wx - ww / 2, wy, wx + ww / 2, wy, ink, max(1.5, 4 * scale), a * 0.75)


# ---------------------------------------------------------------------------
# 3. Depth-Stratified Atmosphere
# ---------------------------------------------------------------------------

def p_rain(d, t, layer_z=1.0, *, count=None, col='E2F2EC', alpha=0.45,
           wind=-0.18, puddles=False, puddle_y=795, cam_x=0.0):
    """Depth-stratified rain: far slow-thin streaks, near fast-thick streaks, plus puddle ripples."""
    if alpha <= 0:
        return
    z = max(0.2, float(layer_z))
    n = int(count) if count is not None else round(lerp(56, 26, clamp((z - 0.3) / 1.2)))
    speed = 780.0 * (0.45 + 0.95 * z)
    length = 28.0 * (0.45 + 1.15 * z)
    weight = 0.9 + 1.55 * z
    eff_a = alpha * (0.55 + 0.45 * clamp(z / 1.3))
    dx = length * wind

    for j in range(n):
        rx = rand(j * 17 + int(z * 100))
        ry = rand(j * 31 + int(z * 100) + 19)
        rk = 0.78 + 0.44 * rand(j * 43 + 7)
        x = (rx * 1860.0 + t * speed * wind * rk - cam_x * z) % 1860.0 - 130.0
        y = (ry * 1060.0 + t * speed * rk) % 1060.0 - 80.0
        d.line(x, y, x + dx * rk, y + length * rk, col, weight, eff_a * (0.55 + 0.45 * rx))

    if puddles:
        # Wet pavement puddle ripples flattened in perspective.
        for j in range(11):
            phase = (t * 0.95 + rand(j + 91)) % 1.0
            px = (rand(j + 13) * 1680.0 - cam_x * z) % 1680.0 - 40.0
            py = puddle_y + (rand(j + 47) - 0.3) * 85.0
            rx = (16.0 + 72.0 * phase) * (0.7 + 0.35 * z)
            ry = rx * 0.22
            ra = eff_a * (1.0 - phase) * 0.72
            p = sk.Paint(AntiAlias=True)
            p.setColor(color(col, ra))
            p.setStyle(sk.Paint.kStroke_Style)
            p.setStrokeWidth(1.4 + 0.8 * (1.0 - phase))
            d.c.drawOval(sk.Rect.MakeXYWH(px - rx, py - ry, rx * 2, ry * 2), p)


def p_steam(d, x, y, t, *, height=240, width=90, col=IVORY, alpha=0.32, wisps=5, speed=1.0):
    """Rising translucent tea/kettle/food steam curls."""
    if alpha <= 0 or wisps <= 0:
        return
    d.glow(x, y - height * 0.28, width * 1.15, col, alpha * 0.28)
    for j in range(wisps):
        phase = (t * 0.42 * speed + j / wisps) % 1.0
        fade = sin(phase * pi)
        if fade <= 0.01:
            continue
        base_x = x + (rand(j + 23) - 0.5) * width * 0.55
        pts = []
        segs = 18
        for k in range(segs + 1):
            p = k / segs
            py = y - p * height * (0.45 + 0.75 * phase)
            curl = sin(p * 7.2 - t * 2.4 * speed + j * 1.9) * width * (0.14 + 0.34 * p)
            pts.append((base_x + curl, py))
        d.path(pts, col, 3.5 + 7.5 * (1.0 - phase * 0.4), alpha * fade * 0.65)
        d.path([(px + 4, py) for px, py in pts], col, 1.8, alpha * fade * 0.35)


def p_hills(d, cam_x, z, *, y=580, amp=75, col='164E77', seed=1,
            layers=1, palette_cols=None, ridge_line=None, ridge_alpha=0.35):
    """Multi-layer parallax paper-cut landscapes with hand-cut harmonic silhouettes."""
    z0 = max(0.08, float(z))
    cols = list(palette_cols) if palette_cols else [col]
    n_layers = max(1, int(layers))
    for band in range(n_layers):
        bz = z0 * (1.0 + 0.28 * band)
        by = y + band * 56.0
        bcol = cols[band % len(cols)]
        shift = cam_x * bz
        pts = []
        for sx in range(-60, 1680, 14):
            wx = sx + shift
            ridge = (
                amp * 0.62 * sin(wx * 0.0031 + seed * 2.1 + band * 1.7) +
                amp * 0.28 * cos(wx * 0.0079 + seed * 5.3 - band * 0.9) +
                amp * 0.10 * sin(wx * 0.021 + seed * 11.7) +
                1.8 * sin(wx * 0.13 + seed)  # subtle hand-cut deckle edge
            )
            pts.append((sx, by + ridge))
        d.path(pts + [(1680, 960), (-60, 960)], bcol)
        if ridge_line:
            d.path(pts, ridge_line, 2.5, ridge_alpha)


def light_shafts(d, t, *, origin=(360, -80), count=5, spread=760,
                 col='FFE6B6', alpha=0.14, angle=18.0):
    """Volumetric diagonal light shafts with gently drifting dust motes."""
    if alpha <= 0 or count <= 0:
        return
    ox, oy = origin
    drift_dx = 980.0 * sin(angle * pi / 180.0)
    for j in range(count):
        f = j / max(1, count - 1) if count > 1 else 0.5
        sx = ox + (f - 0.5) * spread + 32.0 * sin(t * 0.55 + j * 1.7)
        top_w = 34.0 + 48.0 * rand(j + 3)
        bot_w = top_w * 3.4
        shimmer = 0.72 + 0.28 * sin(t * 1.1 + j * 2.3)
        pts = [
            (sx, oy),
            (sx + top_w, oy),
            (sx + drift_dx + bot_w, 940),
            (sx + drift_dx - bot_w * 0.2, 940),
        ]
        d.path(pts, col, a=alpha * shimmer)


def memory_lanterns(d, t, *, count=14, col='FFB734', core='FFF8DA',
                    alpha=0.82, z_range=(0.4, 1.3), cam_x=0.0):
    """Depth-stratified floating paper memory lanterns rising with warm radial glows."""
    if alpha <= 0 or count <= 0:
        return
    z_lo, z_hi = z_range
    for j in range(count):
        f = rand(j + 11)
        g = rand(j + 57)
        z = lerp(z_lo, z_hi, f)
        x = (g * 1760.0 + 38.0 * sin(t * (0.7 + 0.4 * f) + j * 2.1) - cam_x * z) % 1760.0 - 80.0
        y = (rand(j + 103) * 1040.0 - t * (34.0 + 52.0 * z)) % 1040.0 - 70.0
        w = 14.0 * z + 4.0
        h = 20.0 * z + 6.0
        flicker = 0.80 + 0.20 * sin(t * 4.5 + j * 3.1)
        la = alpha * (0.45 + 0.55 * f) * flicker
        d.glow(x, y, h * 2.2, col, la * 0.42)
        d.rect(x - w / 2, y - h / 2, w, h, col, r=w * 0.35, a=la)
        d.dot(x, y + h * 0.14, w * 0.26, core, la * 0.92)


def warm_bloom(d, x, y, q, *, radius=340, col='FFB734', core='FFF6D6', alpha=0.55):
    """Organic warm pulse bloom synced to emotional beats."""
    u = clamp(q)
    if u <= 0.001 or alpha <= 0:
        return
    pulse_v = sin(u * pi) if u < 1.0 else 1.0
    r = radius * (0.65 + 0.45 * ease(u))
    d.glow(x, y, r * 1.25, col, alpha * 0.58 * pulse_v)
    d.glow(x, y, r * 0.55, core, alpha * 0.85 * pulse_v)

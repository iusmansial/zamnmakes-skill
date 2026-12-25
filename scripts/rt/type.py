"""Artistic printshop typography and kinetic text rooted in Swiss editorial and tactile craft."""
from math import floor, sin
from .diorama import SAFE_FRAME
from .draw import clamp, ease, font, lerp, paint
from .press import INK, IVORY, RED


def _rand(index):
    v = sin(index * 429.71 + 73.81) * 4453.21
    return v - floor(v)


def _measure_tracked(f, text, tracking_px):
    if not text:
        return 0.0
    total = sum(f.measureText(ch) for ch in text)
    return total + tracking_px * max(0, len(text) - 1)


def tracked_text(d, text, x, y, size, c=IVORY, weight=700, tracking=0.06,
                 align='center', limit=1450, alpha=1.0):
    """Draw letter-spaced Swiss printshop typography with precise alignment and width fitting."""
    if alpha <= 0 or not text:
        return 0.0
    s = str(text)
    f = font(size, weight)
    tr = size * tracking
    width = _measure_tracked(f, s, tr)
    if limit and width > limit:
        scale = limit / width
        size = round(size * scale, 2)
        f = font(size, weight)
        tr = size * tracking
        width = _measure_tracked(f, s, tr)
    start_x = x - width * {'center': 0.5, 'right': 1.0, 'left': 0.0}[align]
    baseline_y = y + 0.354 * f.getSize()
    brush = paint(c, alpha)
    cursor = start_x
    for ch in s:
        d.c.drawString(ch, cursor, baseline_y, f, brush)
        cursor += f.measureText(ch) + tr
    return width


def strikethrough(d, x0, x1, y, q, *, col='2B2826', weight=3.6, wobble=2.2, alpha=0.88, seed=1):
    """Animated hand-drawn pencil/graphite horizontal strike-through stroke."""
    u = ease(q)
    if u <= 0.001 or alpha <= 0:
        return
    span = (x1 - x0) * u
    steps = max(4, int(abs(span) / 14))
    pts = []
    pts2 = []
    for i in range(steps + 1):
        p = i / steps
        px = x0 + span * p
        dy = wobble * sin(p * 11.3 + seed * 3.7) + (wobble * 0.45) * sin(p * 27.1 + seed)
        pts.append((px, y + dy))
        pts2.append((px, y - 1.4 + dy * 0.65))
    d.path(pts, col, weight, alpha)
    d.path(pts2, col, weight * 0.45, alpha * 0.55)


def rubber_stamp(d, text, x, y, q=1.0, *, col=RED, angle=-8.0, size=32, alpha=0.86,
                 pad_x=22, pad_y=12, seed=5):
    """Red margin rubber-stamp impact (e.g., 'x 7 YEARS', 'CONFIDENTIAL', 'PAID')."""
    u = ease(q)
    if u <= 0.001 or alpha <= 0 or not text:
        return
    s = str(text).upper()
    f = font(size, 800)
    tr = size * 0.10
    tw = _measure_tracked(f, s, tr)
    bw = tw + pad_x * 2
    bh = size + pad_y * 2
    impact_scale = 1.0 + 0.36 * ((1.0 - u) ** 3)
    eff_a = alpha * min(1.0, u * 3.4)
    with d.group(x, y, impact_scale, angle):
        # Double rubber-stamp border.
        d.rect(-bw / 2, -bh / 2, bw, bh, col, r=4, a=eff_a, edge=4.2)
        d.rect(-bw / 2 + 6, -bh / 2 + 6, bw - 12, bh - 12, col, r=2, a=eff_a * 0.72, edge=1.6)
        tracked_text(d, s, 0, 0, size, col, weight=800, tracking=0.10, align='center', limit=0, alpha=eff_a)
        # Subtle ink-bleed speckles for tactile stamp authenticity.
        for j in range(14):
            sx = (_rand(seed * 19 + j) - 0.5) * bw
            sy = (_rand(seed * 31 + j + 7) - 0.5) * bh
            d.dot(sx, sy, 1.1 + _rand(j + 41) * 1.4, col, eff_a * 0.30)


def handwritten(d, lines, q, *, x=800, y=320, size=44, ink=INK, accent=RED,
                accent_line=-1, line_height=1.44, drift=14.0, slant=1.6,
                stagger=0.16, align='center', limit=1120, alpha=1.0,
                seed=7, underline_accent=True):
    """Organic per-line drifting ink notes synced to narration, with crimson payoff emphasis.

    Each entry in `lines` may be a string or a tuple `(text, start_q[, end_q])`.
    """
    if alpha <= 0 or not lines:
        return
    n = len(lines)
    if accent_line is None:
        acc_set = set()
    elif isinstance(accent_line, int):
        acc_set = {accent_line % n}
    else:
        acc_set = {int(i) % n for i in accent_line}

    default_span = max(0.18, 1.0 - stagger * max(0, n - 1))
    step_y = size * line_height

    for i, item in enumerate(lines):
        if isinstance(item, (tuple, list)):
            text = str(item[0])
            t0 = float(item[1])
            t1 = float(item[2]) if len(item) > 2 else min(1.0, t0 + 0.24)
        else:
            text = str(item)
            t0 = i * stagger
            t1 = min(1.0, t0 + max(0.20, default_span * 0.55))

        lq = clamp((q - t0) / max(0.001, t1 - t0))
        u = ease(lq)
        if u <= 0.001:
            continue

        # Organic per-line baseline drift (+-10 to 18 px default) and natural hand slant.
        dx = (_rand(seed * 13 + i * 5) * 2.0 - 1.0) * drift
        dy = (_rand(seed * 29 + i * 7 + 3) * 2.0 - 1.0) * (drift * 0.35)
        ang = (_rand(seed * 41 + i * 11 + 1) * 2.0 - 1.0) * slant
        settle_y = (1.0 - u) * 14.0
        is_accent = i in acc_set
        col = accent if is_accent else ink
        weight = 700 if is_accent else 500
        line_a = alpha * u

        with d.group(x + dx, y + i * step_y + dy + settle_y, 1.0, ang):
            # Subtle printshop ink-press micro-offset.
            w = tracked_text(
                d, text, 1.2, 1.5, size, col, weight=weight,
                tracking=0.02, align=align, limit=limit, alpha=line_a * 0.16,
            )
            w = tracked_text(
                d, text, 0, 0, size, col, weight=weight,
                tracking=0.02, align=align, limit=limit, alpha=line_a,
            )
            if is_accent and underline_accent and u > 0.35:
                ul_q = clamp((lq - 0.35) / 0.65)
                x0 = -w * {'center': 0.5, 'right': 1.0, 'left': 0.0}[align]
                strikethrough(
                    d, x0, x0 + w, size * 0.58, ul_q,
                    col=accent, weight=3.2, wobble=1.8, alpha=line_a * 0.85, seed=seed + i,
                )


def ledger_sheet(d, entries, q, *, x=220, y=125, w=1160, h=640,
                 header=None, subheader=None, paper='F6EEDB', ink=INK,
                 rule_col='A69C88', accent=RED, size=27,
                 stamp_text=None, stamp_at=0.72, stamp_angle=-8.5, seed=3):
    """Archival ruled ledger sheet with dotted leaders, animated strike-throughs, and margin stamp.

    Each item in `entries` may be `(label, value)`, `(label, value, strike_at)`,
    or a dict `{'label': str, 'value': str, 'strike': float | None}`.
    """
    u = ease(q)
    # Paper card & soft cast shadow.
    d.rect(x + 12, y + 16, w, h, INK, r=4, a=0.28)
    d.rect(x, y, w, h, paper, r=3, a=1.0)
    d.rect(x, y, w, h, ink, r=3, a=0.22, edge=2)

    # Vertical archival red margin lines.
    margin_x = x + 76
    d.line(margin_x, y + 16, margin_x, y + h - 16, accent, 1.8, 0.42)
    d.line(margin_x + 7, y + 16, margin_x + 7, y + h - 16, accent, 1.0, 0.25)

    top_cursor = y + 52
    if header:
        tracked_text(d, str(header).upper(), x + 108, top_cursor, size + 6, ink,
                     weight=800, tracking=0.09, align='left', limit=w - 180, alpha=0.95)
        if subheader:
            tracked_text(d, str(subheader).upper(), x + w - 48, top_cursor, size - 7, rule_col,
                         weight=700, tracking=0.08, align='right', limit=360, alpha=0.90)
        d.line(x + 36, top_cursor + 28, x + w - 36, top_cursor + 28, ink, 2.5, 0.72)
        d.line(x + 36, top_cursor + 34, x + w - 36, top_cursor + 34, ink, 1.0, 0.35)
        top_cursor += 76

    row_count = max(len(entries), 6)
    usable_h = (y + h - 46) - top_cursor
    row_step = min(66.0, usable_h / max(1, row_count))

    # Draw horizontal ledger grid rules.
    for r in range(row_count):
        ry = top_cursor + r * row_step + row_step * 0.42
        if ry < y + h - 22:
            d.line(x + 36, ry, x + w - 36, ry, rule_col, 1.2, 0.45)

    left_x = x + 108
    right_x = x + w - 52
    f_lbl = font(size, 600)
    f_val = font(size, 800)
    dot_w = max(4.0, f_lbl.measureText('. '))

    n = max(1, len(entries))
    for i, row in enumerate(entries):
        if isinstance(row, dict):
            label = str(row.get('label', ''))
            val = str(row.get('value', ''))
            strike_at = row.get('strike')
        else:
            label = str(row[0])
            val = str(row[1]) if len(row) > 1 else ''
            strike_at = row[2] if len(row) > 2 else None

        row_t0 = (i / (n + 1.5)) * 0.55
        row_u = ease(clamp((q - row_t0) / 0.16))
        if row_u <= 0.001:
            continue

        ry = top_cursor + i * row_step
        lbl_w = min(w * 0.58, f_lbl.measureText(label))
        val_w = min(w * 0.30, f_val.measureText(val))
        d.text(label, left_x, ry, size, ink, 600, align='left', limit=int(w * 0.58), a=row_u * 0.92)
        val_col = accent if val.upper() in ('UNPAID', 'OVERDUE', 'MISSING', 'VOID') else ink
        d.text(val, right_x, ry, size, val_col, 800, align='right', limit=int(w * 0.30), a=row_u * 0.95)

        # Dotted leader between label and right-aligned value.
        leader_start = left_x + lbl_w + 18
        leader_end = right_x - val_w - 18
        if leader_end > leader_start + dot_w:
            dots = '. ' * int((leader_end - leader_start) / dot_w)
            d.text(dots.strip(), leader_start, ry, size - 2, rule_col, 500,
                   align='left', limit=int(leader_end - leader_start), a=row_u * 0.65)

        # Animated horizontal pencil strike-through.
        if strike_at is not None and q > float(strike_at):
            sq = clamp((q - float(strike_at)) / 0.14)
            strikethrough(d, left_x - 8, right_x + 6, ry + 1, sq,
                          col=ink, weight=3.8, wobble=2.1, alpha=0.86, seed=seed + i * 3)

    if stamp_text and q >= stamp_at:
        sq = clamp((q - stamp_at) / 0.14)
        rubber_stamp(d, stamp_text, x + w - 210, y + h - 108, sq,
                     col=accent, angle=stamp_angle, size=30, alpha=0.88, seed=seed)


def counter(d, start, end, q, *, prefix='', suffix='', x=None, y=None,
            corner='tr', size=34, ink=IVORY, accent=RED, bg=None,
            digits=2, step=1, alpha=1.0, easing=True, rule=True):
    """Smoothly incrementing kinetic telemetry / era counter anchored cleanly in a safe corner."""
    if alpha <= 0:
        return
    u = ease(q) if easing else clamp(q)
    raw = lerp(float(start), float(end), u)
    val = int(round(raw / step) * step) if step and step > 1 else int(round(raw))
    if start <= end:
        val = max(int(start), min(int(end), val))
    else:
        val = max(int(end), min(int(start), val))

    num_str = f'{val:0{int(digits)}d}' if digits and digits > 0 else str(val)
    label = f'{prefix}{num_str}{suffix}'

    mx, my = SAFE_FRAME['title_margin']
    corner_map = {
        'tl': (mx, my + 12, 'left'),
        'tr': (1600 - mx, my + 12, 'right'),
        'bl': (mx, 900 - my - 24, 'left'),
        'br': (1600 - mx, 900 - my - 24, 'right'),
    }
    cx, cy, align = corner_map.get(corner, corner_map['tr'])
    if x is not None:
        cx = x
    if y is not None:
        cy = y

    f_num = font(size, 800)
    tr = size * 0.08
    total_w = _measure_tracked(f_num, label, tr)
    bx = cx - total_w * {'left': 0.0, 'center': 0.5, 'right': 1.0}[align]

    if bg:
        d.rect(bx - 18, cy - size * 0.72, total_w + 36, size * 1.44, bg, r=4, a=alpha * 0.82)

    # Render prefix muted/standard and numeric value crisp in accent or ink.
    if prefix:
        pw = tracked_text(d, prefix, bx, cy, size * 0.76, ink, weight=600,
                          tracking=0.11, align='left', limit=0, alpha=alpha * 0.78)
        nw = tracked_text(d, num_str, bx + pw + 6, cy, size, accent if accent else ink, weight=800,
                          tracking=0.06, align='left', limit=0, alpha=alpha)
        if suffix:
            tracked_text(d, suffix, bx + pw + nw + 10, cy, size * 0.76, ink, weight=600,
                         tracking=0.09, align='left', limit=0, alpha=alpha * 0.78)
        rule_w = pw + nw + 10
    else:
        rule_w = tracked_text(d, label, bx, cy, size, ink, weight=800,
                              tracking=0.08, align='left', limit=0, alpha=alpha)

    if rule:
        d.line(bx, cy + size * 0.62, bx + rule_w, cy + size * 0.62, accent, 2.5, alpha * 0.85)


def title_whisper(d, title, q, *, subtitle=None, x=800, y=116, size=40,
                  ink=IVORY, accent=RED, fade_in=(0.0, 0.22), fade_out=(0.72, 1.0),
                  tracking=0.14, alpha=0.88):
    """Subtle opening title whisper in the top safe band that fades cleanly without blocking the hook."""
    if alpha <= 0 or not title:
        return
    a_in = ease(clamp((q - fade_in[0]) / max(0.001, fade_in[1] - fade_in[0])))
    a_out = 1.0 - ease(clamp((q - fade_out[0]) / max(0.001, fade_out[1] - fade_out[0])))
    vis = alpha * a_in * a_out
    if vis <= 0.002:
        return
    drift_y = (1.0 - a_in) * 10.0 - (1.0 - a_out) * 6.0
    tw = tracked_text(d, str(title).upper(), x, y + drift_y, size, ink,
                      weight=700, tracking=tracking, align='center', limit=1280, alpha=vis)
    bar_w = min(140.0, tw * 0.36) * a_in
    d.line(x - bar_w / 2, y + drift_y + size * 0.68, x + bar_w / 2, y + drift_y + size * 0.68,
           accent, 2.5, vis * 0.90)
    if subtitle:
        tracked_text(d, str(subtitle).upper(), x, y + drift_y + size * 1.18,
                     max(18, round(size * 0.46)), ink, weight=500, tracking=tracking * 1.2,
                     align='center', limit=1100, alpha=vis * 0.72)


def closing_lockup(d, title, q, *, sublabel=None, credit=None, bg=INK, ink=IVORY,
                   accent=RED, size=92, tracking=0.07, rule_width=160):
    """Full-bleed dark-ink Swiss closing card with animated accent rule and sub-label."""
    u = ease(q)
    d.rect(0, 0, 1600, 900, bg, a=1.0)
    # Subtle editorial corner registration ticks.
    mx, my = SAFE_FRAME['title_margin']
    tick_a = 0.22 * u
    for cx, sx in ((mx, 1), (1600 - mx, -1)):
        for cy, sy in ((my, 1), (900 - my, -1)):
            d.line(cx, cy, cx + 18 * sx, cy, ink, 1.5, tick_a)
            d.line(cx, cy, cx, cy + 18 * sy, ink, 1.5, tick_a)

    title_u = ease(clamp(q / 0.45))
    rule_u = ease(clamp((q - 0.18) / 0.35))
    sub_u = ease(clamp((q - 0.34) / 0.35))
    cred_u = ease(clamp((q - 0.52) / 0.32))

    cy = 415
    tracked_text(d, str(title).upper(), 800, cy + (1.0 - title_u) * 16.0, size, ink,
                 weight=800, tracking=tracking, align='center', limit=1340, alpha=title_u)

    if rule_u > 0.001:
        hw = rule_width * 0.5 * rule_u
        d.line(800 - hw, cy + size * 0.78, 800 + hw, cy + size * 0.78, accent, 4.0, rule_u)

    if sublabel and sub_u > 0.001:
        tracked_text(d, str(sublabel).upper(), 800, cy + size * 1.24, max(22, round(size * 0.30)),
                     accent, weight=700, tracking=0.18, align='center', limit=1120, alpha=sub_u)

    if credit and cred_u > 0.001:
        tracked_text(d, str(credit).upper(), 800, 802, 20, ink,
                     weight=500, tracking=0.14, align='center', limit=1120, alpha=cred_u * 0.58)

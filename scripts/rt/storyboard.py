"""Stage a photographic clue, follow its movement and reveal the next shot through it."""
from functools import lru_cache
from math import cos, hypot, pi, sin

import skia as sk

from . import press
from .diorama import DioramaCam
from .draw import ease, lerp, paint
from .press import cut, ramp, wire
from .printshop import palette

# Number of visible colors including stock. Keep the fourth for a change of meaning.
BEATS = {'setup': 2, 'clue': 3, 'impact': 3, 'reveal': 4, 'return': 3}


def direct(shot, index, count):
    """Fill in omitted choices on a normalized shot. Manual shots stay untouched."""
    if any(shot.get(k) is not None for k in ('split', 'custom', 'cam', 'bg')):
        raise ValueError('hero supplies its own camera and background; use layers for manual staging')
    last = index == count - 1
    default = 'setup' if not index else 'return' if last else ('clue', 'impact', 'reveal')[(index-1) % 3]
    beat = shot.setdefault('beat', default)
    if not isinstance(beat, str) or beat not in BEATS:
        raise ValueError(f'Unknown beat {beat!r}, choose from {list(BEATS)}')
    colors = shot.setdefault('colors', BEATS[beat])
    if type(colors) is not int or colors not in (2, 3, 4):
        raise ValueError('colors must be 2, 3 or 4')
    for field in ('hero', 'target', 'place'):
        if field in shot and (not isinstance(shot[field], str) or not shot[field].strip()):
            raise ValueError(f'{field} must name a plate')
    for field in ('focus', 'aim'):
        if field in shot:
            point = shot[field]
            if not isinstance(point, list) or len(point) != 2 or not all(
                    type(x) in (float, int) and 0 <= x <= 1 for x in point):
                raise ValueError(f'{field} must be [x,y] fractions of the plate')
    if 'aim' in shot and 'target' not in shot:
        raise ValueError('aim requires a target plate')
    if not last and beat in ('clue', 'impact'):
        shot.setdefault('transition', {'kind': 'dive', 'dur': .58})


@lru_cache(128)
def _aspect(path, mtime):
    image = sk.Image.open(str(path))
    if image is None:
        raise ValueError(f'Cannot read {path}')
    return image.width() / image.height()


def _aspect_of(name):
    path = press.ASSETS / 'plates' / (name + '.png')
    return _aspect(path, path.stat().st_mtime_ns)


@lru_cache(1)
def _screen():
    """Graduated print dots on the far plane, stationary in paper coordinates."""
    dots = sk.Path()
    for row in range(27):
        for col in range(108):
            dots.addCircle(col*18 + (row%2)*9, row*18, .7 + row*.24)
    return dots


def _link(d, start, end, q, color, beam):
    x, y = start
    dx, dy = end[0]-x, end[1]-y
    travel = ramp(q, .15, .53)
    if not travel:
        return
    u, v = x + dx*travel, y + dy*travel
    power = 1
    if beam:
        # Two short exposures with a dark gap before the reply.
        power = 1-ramp(q,.54,.59)+ramp(q,.60,.64)-ramp(q,.71,.78)
        spread = (42 + 26*sin(pi*travel)) * travel / max(1, hypot(dx, dy))
        a, b = -dy*spread, dx*spread
        d.path([(x,y), (u+a,v+b), (u-a,v-b)], color, a=.92*power)
        d.glow(x, y, 105, color, .8*power)
    else:
        wire(d, start, (u,v), 84*sin(pi*travel), 6, color)
    d.dot(u, v, 12, color, power)
    if travel == 1:
        for delay in (0, .13):
            t = ramp(q, .53+delay, .80+delay)
            d.dot(u, v, 22+124*t, color, 1-t, 6)


def scene(d, q, pal, hero, beat, colors, *, focus=(.5,.5), target=None,
          aim=(.5,.5), place=None, accents=None):
    """Return the projected point in the composer's 1600x900 coordinate system."""
    ink, paper, signal, second, _, _ = palette(pal)
    if accents:
        signal, second = accents[0], accents[-1]
    elif second in (ink, paper, signal):
        second = '238A89'  # carbon has no secondary ink
    if colors == 2:
        signal = ink
    vertical = d.h > d.w
    w, h = (900, 1600) if vertical else (1600, 900)
    dark = beat == 'reveal'
    field = ink if dark else signal if beat == 'impact' else paper
    contrast = paper if field != paper else ink
    accent = signal if signal != field else contrast
    movement = ease(q)
    retreat = beat in ('return', 'reveal')
    push = (.19*(1-movement) if retreat else (.28 if beat == 'impact' else .14)*movement)
    cam = DioramaCam(x=lerp(-32, 32, movement), push=push, cx=w/2, cy=h/2)
    with d.group():
        # Stage normally maps the full landscape rectangle to the output. Undo
        # that stretch locally so a circular lens stays round in portrait.
        d.c.scale(1600/w, 900/h)
        d.rect(0, 0, w, h, field)
        with cam.plane(d, .25):
            x = w*(.27 if dark else .74)
            y = h*(.25 if vertical else .34)
            radius = 290 + 45*movement
            if dark and not target:
                if colors == 4:
                    d.dot(x, y, radius, second)
                # Sliding strip of light from the other side of the cut.
                offset = h*(.08 + .26*movement)
                d.path([(0,offset+h*.33),(w,offset-h*.2),(w,offset),(0,offset+h*.61)], accent)
            else:
                d.dot(x, y, radius, second if colors == 4 else accent)
                if colors == 4 or (beat == 'setup' and colors == 3):
                    d.dot(x, y, radius+12, accent, edge=7)
            if beat == 'setup':
                with d.group():
                    disk = sk.Path()
                    disk.addCircle(x,y,radius)
                    d.c.clipPath(disk, doAntiAlias=True)
                    d.dot(x-radius*2.1*(1-ramp(q,.12,.89)), y-24, radius, paper)
            with d.group(-120, h-590, angle=-5):
                d.c.drawPath(_screen(), paint(contrast, .26))
            if beat in ('setup', 'impact'):
                for j in range(48):
                    a = j*pi/24 + .22*movement
                    r = radius+16
                    s = r + (36 if j%4 == 0 else 12)
                    d.line(x+r*cos(a), y+r*sin(a), x+s*cos(a), y+s*sin(a), contrast, 3)
        if place:
            cam.cut(d, place, w*.5, h*.62, max(h*.49*_aspect_of(place), w*1.2), .49,
                    pin=(.5,0), tint=contrast, alpha=.42, shadow=0)
        if target:
            tx, ty = ((w*.68, h*.26) if vertical else (w*.76, h*.34))
            width = min(w*(.84 if vertical else .48), h*(.64 if vertical else 1.24)*_aspect_of(target))
            tx, ty, scale, _ = cam.project(tx, ty, .72)
            if dark and vertical and aim[1] < .3:
                # Continue a tall receiving facade down into the skyline.
                base = ty + (1-aim[1])*width*scale/_aspect_of(target)
                d.rect(tx-aim[0]*width*scale, base-4, width*scale, h, ink)
            cut(d, target, tx, ty, width*scale, pin=aim, nominal=width*1.25,
                tint=press.MONOCHROME, shadow=13)
            hx, hy = ((w*.40, h*.69) if vertical else (w*.27, h*.49))
            width = min(w*(1.18 if vertical else .78), h*(.54 if vertical else .96)*_aspect_of(hero))
            if dark:
                # Wide consequence: leave space for the whole sender and the beam.
                hx, hy = ((w*.47, h*.61) if vertical else (w*.32, h*.36))
                width = min(width, .35*w, .45*h*_aspect_of(hero))
        else:
            hx = w*(.5 if vertical else .43 if beat == 'setup' else .54)
            hy = h*.48
            aspect = _aspect_of(hero)
            width = min(w*.87, h*.80*aspect)
            if beat == 'return':
                # Land on the whole image, keeping the mark registered to the clue.
                width = min(w*.81, h*.74*aspect)
                hx = w*.5 + (focus[0]-.5)*width
                hy = h*.48 + (focus[1]-.5)*width/aspect
            if beat == 'impact':
                width *= 1.38
        # Pivot at the actual pixel of interest, even while tilting the photo.
        slide = (1-ramp(q, 0, .35)) * (86 if beat == 'clue' else 24)
        hx, hy, scale, _ = cam.project(hx-slide, hy+slide*.28, 1)
        angle = lerp(-6, -1, movement) if beat in ('clue','return') else 0
        if dark and target and focus[1] < .25:
            # Give a standing sender a ledge at the bottom edge of the plate.
            base = hy + (1-focus[1])*width*scale/_aspect_of(hero) - 6
            lip = hx + (1-focus[0])*width*scale + 60
            d.path([(0,base-20),(lip,base),(lip,h*1.3),(0,h*1.3)], ink)
            d.line(0,base-20,lip,base,paper,3)
        cut(d, hero, hx, hy, width*scale, pin=focus, angle=angle,
            shadow=16, nominal=width*1.32, tint=press.MONOCHROME)
        anchor = (hx,hy)
        if target:
            anchor = (tx,ty)
            _link(d, (hx,hy), anchor, q, accent, beat == 'reveal')
        elif beat in ('clue','return','impact'):
            press.circle(d, hx, hy, min(146, width*.24)*scale,
                         ramp(q,.28,.67), accent)
        elif dark:
            opening = ramp(q,0,.46)
            d.rect(0,0,hx*.78*(1-opening),h,ink)
            d.rect(hx+(w-hx)*(.22+.78*opening),0,w*(1-opening),h,ink)
            flash = ramp(q,.49,.54) - ramp(q,.55,.78)
            if flash:
                d.glow(hx, hy, 400, paper, flash)
                d.line(hx-305*flash, hy, hx+305*flash, hy, paper, 5, flash)

        if place and beat in ('setup','reveal'):
            with cam.plane(d, 1.35):
                for offset in (0,14):
                    wire(d, (-500,h*.69+offset), (w+500,h*.79+offset), 152, 5, contrast)
    return anchor[0]*1600/w, anchor[1]*900/h


def dive(d, q, anchor, incoming, rim):
    """Open at the tracked detail. The incoming camera settles to exactly frame zero."""
    if q >= 1:
        incoming()
        return
    if q <= 0:
        return
    w, h = (900,1600) if d.h > d.w else (1600,900)
    x, y = anchor[0]*w/1600, anchor[1]*h/900
    radius = q*(hypot(max(x,w-x), max(y,h-y))+18)
    with d.group():
        d.c.scale(1600/w, 900/h)
        d.dot(x,y,radius+5,rim,1,10)
        path = sk.Path()
        path.addCircle(x,y,radius)
        d.c.clipPath(path, doAntiAlias=True)
        d.c.scale(w/1600, h/900)
        with press.camera(d, *anchor, z=1+.42*(1-q)):
            incoming()

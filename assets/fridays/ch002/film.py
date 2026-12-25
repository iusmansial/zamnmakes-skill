"""Fridays • drawn storyboard. Local shot time and no external plates."""
from math import cos, pi

from rt.core import FPS
from rt.press import INK, IVORY, RED, camera, finish, ramp

LOCAL_EDITS = True


def piano(d):
    d.rect(0, 0, 1600, 900, INK)
    for j in range(-1, 15):
        x = j * 128
        d.rect(x, 407, 122, 450, IVORY, 5)
        d.rect(x + 2, 836, 120, 20, INK, a=.29)
    for j in range(-1, 15):
        if j % 7 in (1, 2, 4, 5, 6):
            d.rect(j * 128 - 41, 397, 75, 273, INK, 8)
            d.line(j * 128 - 32, 414, j * 128 - 32, 643, IVORY, 4, .3)
    d.rect(0, 360, 1600, 9, IVORY, a=.28)


def ticket(d, x, y, angle, turn=0):
    with d.group(x, y, 1, angle):
        d.c.scale(1, max(.01, abs(cos(pi * turn))))
        d.rect(-445, -196, 920, 460, INK, 6, .65)
        d.rect(-460, -230, 920, 460, IVORY, 7)
        d.rect(-440, -210, 880, 420, INK, 3, edge=5)
        for i in range(-205, 208, 22):
            d.rect(252, i, 5, 12, INK)
        for edge in (-230, 230):
            d.dot(254, edge, 28, INK)
        d.rect(317, -121, 42, 236, RED)
        if turn < .5:
            d.text('FRIDAY', -95, -124, 61, INK, 800)
            d.text('23:55', -95, 23, 192, INK, 800)
            d.line(-383, 135, 193, 135, INK, 4)
            d.text('SINGLE    /    PLATFORM  1', -95, 171, 32, INK, 700)
        else:
            for i in range(-117, 180, 66):
                d.line(-382, i, 190, i, INK, 3, .42)
            with d.group(-92, 0, 1, -9):
                d.rect(-314, -83, 628, 166, RED, 4, edge=12)
                d.text('CANCELLED', 0, 0, 91, RED, 800, limit=582)

SHOTS = [('s0002', 0, 86, []), ('s0003', 86, 218, [])]
MOMENTS = [i / FPS for i in (0, 80, 217)]


def s0002(d, q):
    piano(d)
    flip = ramp(q, .13, .70)
    ticket(d, 800, 343 - 45 * 4 * flip * (1 - flip), 0, flip)


def s0003(d, q):
    with camera(d, x=1138, y=340, z=1.16 - .16 * ramp(q, 0, .77)):
        d.rect(0, 0, 1600, 900, IVORY)
        # A gap between the canopy and train keeps both silhouettes legible.
        d.path([(0, 0), (914, 0), (1015, 96), (0, 96)], INK)
        for x in (95, 609):
            d.rect(x, 60, 34, 440, INK)
            d.line(x, 256, x + 178, 83, INK, 21)
            d.line(x, 256, x - 178, 83, INK, 21)
        d.rect(257, 90, 133, 126, INK)
        d.text('1', 323, 152, 95, IVORY, 800)
        d.rect(-50, 396, 1082, 280, INK, 65)
        for x in range(60, 955, 134):
            d.rect(x, 449, 100, 88, IVORY, 8)
        d.rect(0, 594, 1032, 9, IVORY)
        for x in (45, 165, 785, 905):
            d.dot(x, 672, 49, INK)
            d.dot(x, 675, 17, IVORY)
        d.rect(1131, 320, 14, 420, INK)
        d.rect(1117, 222, 42, 236, RED)
        d.rect(0, 720, 1600, 180, INK)
        d.rect(0, 746, 1600, 10, IVORY)


def draw(d, _, shot, i):
    camera_fn = {'s0002': s0002, 's0003': s0003}[shot['kind']]
    camera_fn(d, i / (shot['frames'] - 1))
    finish(d)

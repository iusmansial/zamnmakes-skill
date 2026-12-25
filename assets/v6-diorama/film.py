"""THE PAPER HORIZON. Compiled by rt.composer from story.json (edit story.json or customize directly)."""
from pathlib import Path
from rt.core import FPS
from rt.draw import clamp, ease, grad, lerp
from rt.press import cut, finish, ramp, thread, circle, wire
from rt import diorama as dio, edit as ed, printshop as fx
from rt import cinema as cin
from rt import type as ty
from rt import grade
from rt import vfx

LOCAL_EDITS = True
SHOTS = [
    ('opening', 0, 120, []),
    ('turn', 120, 255, []),
    ('closing', 255, 360, []),
]
MOMENTS = dio.qa_moments(SHOTS, target=18, extras=[3.675, 6.25, 8.175])

def shot_opening(d, shot, t, q):
    pal_name = 'mesa'
    ink, paper, signal, second, highlight, shadow = fx.palette(pal_name)
    lt = q * 4.0
    st = lt
    q_eff = q
    d.rect(0, 0, 1600, 900, paper)
    cam = dio.DioramaCam.dolly(q_eff, push=(0.0, 0.22), pan_x=(-28, 28), dof=0.65)
    d.dot(1120, 290, 240, highlight, a=1.0, edge=0)
    cin.p_hills(d, cam.x, 0.25, y=560, amp=68, col=shadow, layers=2)
    grade.halftone_screen(d, ink=ink, alpha=0.14)
    grade.raking_light(d, col=highlight, shadow_col=ink, angle=-35, light_alpha=0.16)
    ty.title_whisper(d, 'THE PAPER HORIZON', q_eff, ink=ink, accent=signal, subtitle='RED THREAD STUDIO 6')
    if lt > 3.35:
        vfx.cinema_transition(d, 'origami_fold', ed.ramp_curve(lt, 3.35, 4.0, 'ease'), lambda: shot_turn(d, shot, t, 0.0))

def shot_turn(d, shot, t, q):
    pal_name = 'marine'
    ink, paper, signal, second, highlight, shadow = fx.palette(pal_name)
    lt = q * 4.5
    st = lt
    q_eff = q
    d.rect(0, 0, 1600, 900, ink)
    rig = ed.CameraRig([ed.CamKeyframe(q=0.0, x=-24, push=0.0, focus_z=1.35, dof=0.75), ed.CamKeyframe(q=0.5, x=0, push=0.14, focus_z=1.0, dof=0.75), ed.CamKeyframe(q=1.0, x=24, push=0.22, focus_z=0.65, dof=0.6)], interp='catmull_rom')
    rig = rig.with_breath()
    cam = rig.at(q_eff, t=st)
    cin.light_shafts(d, st, alpha=0.16)
    cin.memory_lanterns(d, st, cam_x=cam.x, alpha=0.72)
    cin.page_unfold(d, q_eff, ink=ink, accent=signal, lines=[['Act I — Paper Sky', True], ['Act II — Deep Ink', False]])
    ty.counter(d, 1999, 2026, q_eff, ink=paper, accent=signal, corner='tr', digits=4)
    if lt > 3.85:
        vfx.cinema_transition(d, 'ink_bleed', ed.ramp_curve(lt, 3.85, 4.5, 'ease'), lambda: shot_closing(d, shot, t, 0.0), edge_col=signal)

def shot_closing(d, shot, t, q):
    pal_name = 'brass'
    ink, paper, signal, second, highlight, shadow = fx.palette(pal_name)
    lt = q * 3.5
    st = lt
    q_eff = q
    d.rect(0, 0, 1600, 900, ink)
    cam = dio.DioramaCam()
    ty.closing_lockup(d, 'THE PAPER HORIZON', q_eff, bg=ink, ink=paper, accent=signal, sublabel='RED THREAD STUDIO 6')

CAMERAS = {'opening': [shot_opening], 'turn': [shot_turn], 'closing': [shot_closing]}

def draw(d, _, shot, i):
    t = (shot["start"] + i) / FPS
    q = i / max(1, shot["frames"] - 1)
    CAMERAS[shot["kind"]][0](d, shot, t, q)
    _gp = grade.grade_lerp('warm_nostalgia', 'cool_tension', clamp(t / 6.0)) if t < 6.0 else grade.grade_lerp('cool_tension', 'cathartic_gold', clamp((t - 6.0) / 6.0))
    grade.printshop_finish(d, t, preset=_gp, stock='cotton', grain=0.3, misreg=1.4)

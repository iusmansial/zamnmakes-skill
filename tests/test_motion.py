"""Regression tests for continuous hero motion at both output orientations."""
import copy
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from rt import composer, edit, grade, picture, vfx
from rt.diorama import DioramaCam
from rt.draw import Stage


class MotionTests(unittest.TestCase):
    def test_disabled_boil_is_identity(self):
        for w, h in [(320, 180), (180, 320)]:
            d = Stage(w, h)
            before = d.c.getTotalMatrix().get9()
            for frame in range(31):
                with grade.paper_boil(d, frame / 30, fps=0):
                    self.assertEqual(d.c.getTotalMatrix().get9(), before)

    def test_continuous_movement_in_both_orientations(self):
        for portrait in (False, True):
            wh = (900, 1600) if portrait else (1600, 900)
            d = Stage(wh[0]//5, wh[1]//5)
            if portrait:
                d.c.scale(1600/900, 900/1600)
            starts = d.c.getTotalMatrix().get9()
            path = []
            with grade.smooth_motion():
                for i in range(61):
                    q = i/60
                    with grade.paper_boil(d, i/30, fps=12):
                        self.assertEqual(starts, d.c.getTotalMatrix().get9())
                        time = grade.stepped_t(i/30, 12)
                        self.assertAlmostEqual(grade.stepped_q(q, 61), q)
                        cam = DioramaCam.dolly(q, pan_x=(-100, 100), push=(0, 0),
                                               cx=wh[0]/2, cy=wh[1]/2, easing=False)
                        path.append(cam.project(270+140*time, 420, 1.0)[:2])
            self.assertTrue(np.all(np.diff(path, axis=0)[:, 0] > 0))
            self.assertLess(float(np.max(np.abs(np.diff(path, n=2, axis=0)))), 1e-7)
            self.assertFalse(grade.is_smooth())
            self.assertEqual(grade.stepped_t(1/30, 12), 0)
            with grade.paper_boil(d, 1/30, fps=12):
                self.assertNotEqual(starts, d.c.getTotalMatrix().get9())

    def test_scope_exits_even_if_custom_shot_raises(self):
        with self.assertRaises(ValueError):
            with grade.smooth_motion():
                with grade.smooth_motion():
                    self.assertTrue(grade.is_smooth())
                self.assertTrue(grade.is_smooth())
                raise ValueError()
        self.assertFalse(grade.is_smooth())

    def test_portrait_default_and_landscape_compatibility(self):
        spec = {'shots': [{'id': 'move', 'dur': 1, 'time': {'stepped_fps': 12},
                           'layers': [{'type': 'cut', 'plate': 'hero', 'x': [10, 900],
                                       'stepped': 12, 'boil': 12}]}],
                'look': {'stock': 'cotton', 'gate_weave': True, 'boil_fps': 12}}
        old = composer.compile_spec(spec)[0]
        self.assertIn('ed.stepped(', old)
        self.assertIn('grade.paper_boil(', old)
        self.assertIn('grade.gate_weave(', old)
        self.assertNotIn('smooth_draw', old)
        self.assertEqual(old, composer.compile_spec(dict(spec, aspect_ratio='16:9'))[0])
        self.assertIn('smooth_draw', composer.compile_spec(dict(spec, look={'motion': 'smooth'}))[0])
        self.assertEqual(picture.frame_height(SimpleNamespace(), 1920), 1080)
        spec['aspect_ratio'] = '9:16'
        original = copy.deepcopy(spec)
        new = composer.compile_spec(spec)[0]
        self.assertEqual(spec, original)
        self.assertIn('@grade.smooth_draw', new)
        self.assertIn('@grade.smooth_draw', composer.compile_spec(
            {'aspect_ratio': '9:16', 'shots': spec['shots']})[0])
        spec['look']['motion'] = 'smooth'
        self.assertEqual(new, composer.compile_spec(spec)[0])
        spec['look']['motion'] = 'authored'
        authored = composer.compile_spec(spec)[0]
        for token in ['ed.stepped(', 'ed.quantize_time(', 'grade.paper_boil(', 'grade.gate_weave(', 'boil_fps=']:
            self.assertIn(token, authored)
        for token in ['ed.stepped(', 'ed.quantize_time(', 'grade.paper_boil(', 'grade.gate_weave(', 'boil_fps=']:
            self.assertNotIn(token, new)
        mod = SimpleNamespace()
        exec(new, vars(mod))
        self.assertEqual(picture.frame_height(mod, 1080), 1920)
        self.assertEqual(picture.frame_height(mod, 360), 640)
        self.assertEqual(picture.frame_height(mod, 720), 1280)

    def test_handwritten_film_and_explicit_overrides(self):
        source = """from rt import edit, grade
def draw(d, _, shot, i):
    return grade.stepped_t(i/30), edit.quantize_time(i/30), edit.stepped(i/30)
"""
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'film.py'
            for ratio, mode, smooth in [('9:16', None, True), ('9:16', 'smooth', True),
                                        ('9:16', 'authored', False), ('16:9', None, False)]:
                with self.subTest(ratio=ratio, mode=mode):
                    meta = f'ASPECT_RATIO = {ratio!r}\n'
                    if mode:
                        meta += f'MOTION = {mode!r}\n'
                    path.write_text(meta + source)
                    film = picture.episode(path.parent)
                    self.assertEqual(film.draw(None, None, None, 1), (1/30 if smooth else 0,) * 3)
                    self.assertFalse(grade.is_smooth())

    def test_custom_camera_focus_and_gate(self):
        rig = edit.CameraRig([{'q': 0, 'focus_z': 0.817}])
        d = Stage(180, 320)
        base = d.c.getTotalMatrix().get9()
        with grade.smooth_motion():
            self.assertAlmostEqual(rig.at(0.2).focus_z, 0.817)
            focus = vfx.rack_focus(DioramaCam(), 0.5, 1.5, 0.317, easing=False)
            self.assertAlmostEqual(focus.focus_z, 0.817)
            with grade.gate_weave(d, 0.123):
                self.assertEqual(d.c.getTotalMatrix().get9(), base)
        self.assertAlmostEqual(rig.at(0.2).focus_z, 0.825)

    def test_compiled_draw_and_render_context(self):
        for ratio, motion, smooth in [('9:16', None, True), ('9:16', 'authored', False),
                                      ('16:9', None, False), ('16:9', 'smooth', True)]:
            with self.subTest(ratio=ratio, motion=motion), TemporaryDirectory() as folder:
                spec = {'aspect_ratio': ratio, 'look': {'grain': False},
                        'shots': [{'id': 'move', 'dur': 1, 'layers': []}]}
                if motion:
                    spec['look']['motion'] = motion
                code = composer.compile_spec(spec)[0]
                path = Path(folder) / 'film.py'
                path.write_text(code)
                mod = picture.episode(path.parent)
                samples = []
                def capture(d, shot, t, q):
                    samples.append(edit.quantize_time(t))
                mod.CAMERAS['move'] = [capture]
                shot = picture.timeline(mod)[0]
                for i in range(30):
                    mod.draw(None, None, shot, i)
                self.assertEqual(len(set(samples)), 30 if smooth else 12)
                self.assertFalse(grade.is_smooth())

    def test_invalid_aspect_and_motion(self):
        spec = {'shots': [{'id': 'move', 'dur': 1}]}
        for setting in [{'aspect_ratio': '1:1'}, {'look': {'motion': 'bad'}}, {'look': 'bad'}]:
            with self.assertRaises(ValueError):
                composer.compile_spec(dict(spec, **setting))

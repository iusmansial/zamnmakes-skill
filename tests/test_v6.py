import json
import tarfile
import tempfile
import unittest
from pathlib import Path

import numpy as np
import skia as sk
import soundfile as sf

from test_red_thread import ASSETS, RATE, ROOT, cli, load
from test_v5 import _make_frame_cutout, _make_hero_cutout, _synth_score, _synth_voice
from rt import (
    align,
    audio,
    cinema,
    composer,
    diorama,
    edit,
    grade,
    index,
    isolate,
    pipeline,
    press,
    qa,
    type as ty,
    vfx,
)
from rt.draw import Stage
from rt.picture import episode, render


def _save_rgba(path: Path, arr: np.ndarray) -> None:
    im = sk.Image.fromarray(
        np.ascontiguousarray(arr, dtype=np.uint8),
        colorType=sk.kRGBA_8888_ColorType,
        alphaType=sk.kUnpremul_AlphaType,
    )
    im.save(str(path), sk.kPNG)


def _synth_percussive(path: Path, hits=(0.30, 0.90, 1.50), duration=2.0, sr=RATE):
    t = np.arange(int(sr * duration), dtype=np.float32) / sr
    sig = np.zeros_like(t)
    for h in hits:
        dt = np.maximum(0.0, t - h)
        env = np.where((t >= h) & (t < h + 0.35), np.exp(-dt * 12.0), 0.0)
        sig += (0.65 * np.sin(2 * np.pi * 180.0 * t) + 0.25 * np.sin(2 * np.pi * 1200.0 * t)) * env
    sf.write(path, np.clip(sig, -0.95, 0.95).astype(np.float32), sr, subtype='PCM_24')


class StudioV6(unittest.TestCase):
    def test_v6_brief_skill_budget_and_bundled_checks(self):
        brief_raw = cli('brief').stdout
        brief = json.loads(brief_raw)
        self.assertEqual(brief['look'], 'Red Thread')
        self.assertEqual(brief['version'], '6.0.0')
        self.assertGreaterEqual(brief['revision'], 15)
        self.assertLessEqual(len(brief_raw.encode('utf-8')), 1600)

        skill_text = (ROOT / 'SKILL.md').read_text(encoding='utf-8')
        self.assertLessEqual(len(skill_text.splitlines()), 60)
        self.assertLessEqual(len(skill_text.encode('utf-8')), 4800)

        manifest = load(ROOT / 'agents/skill-manifest.json')
        self.assertEqual(manifest['version'], '6.0.0')
        self.assertEqual(manifest['schema'], 'red-thread-skill/6')
        self.assertEqual(len(manifest['dependencies']), 4)

        pyproject = (ROOT / 'pyproject.toml').read_text(encoding='utf-8')
        self.assertIn('version = "6.0.0"', pyproject)
        for dep in ('av==16.1.0', 'skia-python==144.1', 'numpy==2.4.6', 'soundfile==0.14.0'):
            self.assertIn(dep, pyproject)

        for proj in (ASSETS, ASSETS / 'tide', ASSETS / 'starter', ASSETS / 'v6-diorama'):
            res = json.loads(cli('check', '--project', proj).stdout)
            self.assertTrue(res['ok'], f'{proj}: {res}')

    def test_grade_printshop_optics_and_determinism(self):
        d = Stage(320, 180)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / 'plates').mkdir()
            hero_path = root / 'plates/hero.png'
            arr = np.zeros((160, 160, 4), dtype=np.uint8)
            arr[24:136, 24:136] = [210, 62, 46, 255]
            _save_rgba(hero_path, arr)

            old_assets = press.ASSETS
            press.ASSETS = root
            press.plate.cache_clear()
            grade.clear_caches()
            d.plates = {'hero'}
            try:
                def bg():
                    d.rect(0, 0, 1600, 900, 'F3E6CA')
                    d.dot(800, 450, 240, 'ED3222')
                    d.rect(180, 580, 1240, 220, '151414')

                # Blend modes, grade presets, grade_lerp, paper stocks & stepped timing helpers
                self.assertGreaterEqual(len(grade.BLEND_MODES), 12)
                self.assertGreaterEqual(len(grade.GRADE_PRESETS), 8)
                self.assertEqual(grade.PAPER_STOCKS, ('cotton', 'newsprint', 'coldpress', 'kraft', 'archival'))
                mid_p = grade.grade_lerp('warm_nostalgia', 'cool_tension', 0.5)
                self.assertIsInstance(mid_p, dict)
                self.assertEqual(grade.stepped_q(0.0, 60, fps=12), 0.0)
                self.assertEqual(grade.stepped_q(1.0, 60, fps=12), 1.0)
                self.assertLessEqual(grade.stepped_t(1.23, fps=12), 1.23)
                self.assertEqual(grade.stepped_frame(1.0, fps=12), 12)

                def _ctx_overprint():
                    with grade.overprint(d, mode='multiply', alpha=0.75, bounds=(200, 100, 800, 600)):
                        d.dot(600, 380, 190, '10BEB9')

                def _ctx_boil():
                    with grade.paper_boil(d, 0.75, fps=12.0, pos_px=12.0, angle_deg=3.0):
                        d.rect(500, 260, 400, 220, '164E77')

                def _ctx_weave():
                    with grade.gate_weave(d, 0.75, amp_x=6.0, amp_y=4.0, flicker=0.04):
                        d.dot(600, 360, 140, 'FFB734')

                cases = [
                    ('overprint', _ctx_overprint),
                    ('ink_cut', lambda: grade.ink_cut(d, 'hero', 800, 450, 420, mode='multiply', misreg=(4, 2), misreg_tint='10BEB9')),
                    ('ink_ghost', lambda: grade.ink_ghost(d, lambda d: d.dot(800, 450, 220, '151414'), dx=6, dy=4, col='10BEB9')),
                    ('misreg_riso', lambda: grade.misregister(d, 3.0, 2.0, mode='riso')),
                    ('misreg_cmyk', lambda: grade.misregister(d, 3.0, 2.0, mode='cmyk')),
                    ('misreg_chrom', lambda: grade.misregister(d, 3.0, 2.0, mode='chromatic')),
                    ('halftone_dot', lambda: grade.halftone_screen(d, style='dot', alpha=0.35)),
                    ('halftone_line', lambda: grade.halftone_screen(d, style='line', alpha=0.35)),
                    ('halftone_cross', lambda: grade.halftone_screen(d, style='crosshatch', alpha=0.35)),
                    ('halftone_diamond_sh', lambda: grade.halftone_screen(d, style='diamond', shadow_only=True, alpha=0.35)),
                    ('halftone_grad', lambda: grade.halftone_gradient(d, 0, 0, 1600, 450, alpha=0.5)),
                    ('color_grade_gold', lambda: grade.color_grade(d, preset='cathartic_gold')),
                    ('color_grade_lerp', lambda: grade.color_grade(d, preset=mid_p)),
                    ('halation', lambda: grade.halation(d, threshold=0.5, strength=0.6)),
                    ('paper_newsprint', lambda: grade.paper_stock(d, stock='newsprint', strength=0.45, boil_frame=3)),
                    ('paper_kraft', lambda: grade.paper_stock(d, stock='kraft', strength=0.4)),
                    ('deckle_frame', lambda: grade.deckle_frame(d)),
                    ('raking_light', lambda: grade.raking_light(d)),
                    ('rim_light_cut', lambda: grade.rim_light_cut(d, 'hero', 800, 450, 420)),
                    ('paper_boil', _ctx_boil),
                    ('gate_weave', _ctx_weave),
                    ('printshop_finish', lambda: grade.printshop_finish(d, 1.25, preset='warm_nostalgia', stock='cotton', misreg=2.0, halation_strength=0.28, halftone_alpha=0.14, boil_fps=12.0)),
                ]
                for name, fn in cases:
                    with self.subTest(grade_effect=name):
                        bg()
                        base = d.pix.copy()
                        top = d.c.getSaveCount()
                        fn()
                        self.assertEqual(d.c.getSaveCount(), top)
                        first = d.pix.copy()
                        self.assertGreater(first[:, :, :3].std(), 0.5)
                        diff = float(np.abs(first.astype(np.int16) - base.astype(np.int16)).mean())
                        self.assertGreater(diff, 0.05, f'{name} produced no visible change')
                        bg()
                        fn()
                        self.assertTrue(np.array_equal(first, d.pix), f'{name} not deterministic')

                # Enforce d.plates dependency guard on ink_cut and rim_light_cut
                with self.assertRaisesRegex(ValueError, 'dependencies'):
                    grade.ink_cut(d, 'undeclared_plate', 800, 450, 300)
                with self.assertRaisesRegex(ValueError, 'dependencies'):
                    grade.rim_light_cut(d, 'undeclared_plate', 800, 450, 300)
            finally:
                press.ASSETS = old_assets
                press.plate.cache_clear()

    def test_vfx_audio_reactive_transitions_and_rack_focus(self):
        d = Stage(320, 180)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            beat_wav = root / 'beat.wav'
            silent_wav = root / 'silent.wav'
            _synth_percussive(beat_wav, hits=(0.30, 0.90, 1.50), duration=2.0)
            sf.write(silent_wav, np.zeros(RATE, dtype=np.float32), RATE, subtype='PCM_24')

            vfx.clear_caches()
            env = vfx.audio_envelope(beat_wav, bands=True)
            peaks = env.peaks(threshold=0.35, min_gap=0.25)
            self.assertEqual(len(peaks), 3)
            for got, want in zip(peaks, (0.30, 0.90, 1.50)):
                self.assertAlmostEqual(got, want, delta=0.06)
            for band in ('rms', 'onset', 'low', 'mid', 'high'):
                val = env.level(0.32, band=band)
                self.assertTrue(0.0 <= val <= 1.0)
            self.assertGreater(env.level(0.32, band='rms'), env.level(0.05, band='rms'))
            self.assertGreater(env.onset_pulse(0.32), 0.0)

            senv = vfx.audio_envelope(silent_wav, bands=True)
            self.assertEqual(senv.level(0.5, band='rms'), 0.0)
            self.assertEqual(senv.level(0.5, band='low'), 0.0)
            self.assertEqual(senv.peaks(), [])

            # Pure non-mutating audio_camera_breath + rack_focus + DioramaCam focus_z fix
            cam0 = diorama.DioramaCam(push=0.1, dof=0.8, focus_z=1.0)
            cam_b = vfx.audio_camera_breath(cam0, 0.32, env)
            self.assertEqual(cam0.push, 0.1)
            self.assertNotEqual(cam_b.push, cam0.push)

            self.assertEqual(cam0.blur_for(diorama.Z_HERO), 0.0)
            self.assertGreater(cam0.blur_for(diorama.Z_FORE), 0.0)
            cam_fg = vfx.rack_focus(cam0, diorama.Z_HERO, diorama.Z_FORE, 1.0, dof=0.85)
            self.assertEqual(cam_fg.blur_for(diorama.Z_FORE), 0.0)
            self.assertGreater(cam_fg.blur_for(diorama.Z_HERO), 0.0)

            dolly_mid = diorama.DioramaCam.dolly(0.5, focus_z=(1.45, 0.55), dof=(0.2, 0.8))
            self.assertAlmostEqual(dolly_mid.focus_z, 1.0, delta=0.05)
            self.assertAlmostEqual(dolly_mid.dof, 0.5, delta=0.05)

            top = d.c.getSaveCount()
            with cam_fg.plane(d, diorama.Z_HERO, apply_dof=True):
                d.dot(800, 450, 120, 'ED3222')
            self.assertEqual(d.c.getSaveCount(), top)

            # All 5 organic transitions across q = 0.0, 0.5, 1.0
            for tname in vfx.VFX_TRANSITIONS:
                for qv in (0.0, 0.5, 1.0):
                    with self.subTest(transition=tname, q=qv):
                        d.rect(0, 0, 1600, 900, '112743')
                        d.dot(600, 450, 220, 'ED3222')
                        top = d.c.getSaveCount()
                        vfx.cinema_transition(d, tname, qv, lambda: d.rect(0, 0, 1600, 900, 'F3E6CA'))
                        self.assertEqual(d.c.getSaveCount(), top)
                        first = d.pix.copy()
                        d.rect(0, 0, 1600, 900, '112743')
                        d.dot(600, 450, 220, 'ED3222')
                        vfx.cinema_transition(d, tname, qv, lambda: d.rect(0, 0, 1600, 900, 'F3E6CA'))
                        self.assertTrue(np.array_equal(first, d.pix))

            # Atmosphere, storms, optics & audio-reactive drivers
            def bg():
                d.rect(0, 0, 1600, 900, '112743')
                d.dot(800, 450, 220, 'FFE6B6')

            vfx_cases = [
                ('audio_bloom', lambda: vfx.audio_bloom(d, 800, 450, env, 0.32)),
                ('audio_ripples', lambda: vfx.audio_ripples(d, 800, 450, 0.32, env)),
                ('audio_ink_ring', lambda: vfx.audio_ink_pulse(d, 0.32, env, band='rms', style='ring')),
                ('audio_ink_burst', lambda: vfx.audio_ink_pulse(d, 0.32, env, band='rms', style='burst')),
                ('audio_ink_halo', lambda: vfx.audio_ink_pulse(d, 0.32, env, band='rms', style='halo')),
                ('parallax_fog', lambda: vfx.parallax_fog(d, 1.2, z=0.5, cam_x=40)),
                ('storm_embers', lambda: vfx.weather_storm(d, 1.2, kind='embers', z=1.1, focus_z=1.0, dof=0.6)),
                ('storm_ash', lambda: vfx.weather_storm(d, 1.2, kind='ash', z=0.9)),
                ('storm_snow', lambda: vfx.weather_storm(d, 1.2, kind='snow', z=1.4, focus_z=1.0, dof=0.8)),
                ('lightning', lambda: vfx.lightning_flash(d, 1.06, 1.0)),
                ('bokeh_hex', lambda: vfx.bokeh_field(d, 1.2, shape='hex', anamorphic=1.5, halftone=True)),
                ('split_diopter', lambda: vfx.split_diopter(d, lambda d: d.rect(0, 0, 1600, 900, '112743'), lambda d: d.rect(0, 0, 1600, 900, 'FFE6B6'))),
                ('motion_blur', lambda: vfx.motion_blur(d, angle=12.0, strength=28.0)),
            ]
            for name, fn in vfx_cases:
                with self.subTest(vfx_effect=name):
                    bg()
                    base = d.pix.copy()
                    top = d.c.getSaveCount()
                    fn()
                    self.assertEqual(d.c.getSaveCount(), top)
                    first = d.pix.copy()
                    self.assertGreater(float(np.abs(first.astype(np.int16) - base.astype(np.int16)).mean()), 0.05)
                    bg()
                    fn()
                    self.assertTrue(np.array_equal(first, d.pix))

            inten, sdx, sdy = vfx.lightning_flash(d, 1.04, 1.0)
            self.assertGreater(inten, 0.1)
            self.assertEqual(vfx.lightning_flash(d, 0.2, 1.0), (0.0, 0.0, 0.0))

    def test_edit_curves_camera_rig_staging_and_audio_dsp(self):
        # Curves & time remapping
        for cname in edit.CURVES:
            self.assertAlmostEqual(edit.curve(0.0, cname), 0.0, places=3)
            self.assertAlmostEqual(edit.curve(1.0, cname), 1.0, places=3)
        self.assertGreater(edit.overshoot(0.65), 0.8)
        self.assertLess(edit.anticipation(0.1), 0.0)
        self.assertAlmostEqual(edit.spring(1.0), 1.0, places=2)
        self.assertAlmostEqual(edit.bounce(1.0), 1.0, places=3)
        self.assertEqual(edit.hold_beat(0.5, mode='plateau'), 1.0)
        self.assertEqual(edit.quantize_time(0.29, fps=12.0), 0.25)

        sr_vals = [edit.speed_ramp(i * 0.1, 2.0, [(0.0, 1.0), (0.5, 0.3), (1.0, 1.8)]) for i in range(21)]
        self.assertTrue(all(b >= a - 1e-6 for a, b in zip(sr_vals, sr_vals[1:])))
        self.assertAlmostEqual(sr_vals[-1], 2.0, places=4)

        fr_vals = [edit.freeze_frame(i * 0.1, 0.8, 0.5)[0] for i in range(21)]
        self.assertTrue(all(b >= a - 1e-6 for a, b in zip(fr_vals, fr_vals[1:])))
        _, fw = edit.freeze_frame(1.0, 0.8, 0.5)
        self.assertGreater(fw, 0.5)

        # Multi-keyframe CameraRig
        rig = (
            edit.CameraRig([
                edit.CamKeyframe(0.0, x=-40, push=0.0, focus_z=1.4, dof=0.7),
                edit.CamKeyframe(0.5, x=0, push=0.14, focus_z=1.0, dof=0.8),
                edit.CamKeyframe(1.0, x=40, push=0.24, focus_z=0.6, dof=0.7),
            ])
            .with_breath(amp_x=4.0, seed=5)
            .with_impacts([{'at': 1.0, 'trauma': 0.8}])
        )
        c_mid = rig.at(0.5, t=1.05)
        self.assertIsInstance(c_mid, diorama.DioramaCam)
        vx, vy, vp = rig.velocity(0.5, t=1.05)
        self.assertTrue(all(np.isfinite(v) for v in (vx, vy, vp)))
        whip = edit.CameraRig.whip_pan('right', distance=900.0)
        self.assertGreater(abs(whip.at(0.95).x - whip.at(0.2).x), 200.0)

        # Match cuts, split-screens & PiP (save-stack + determinism)
        d = Stage(320, 180)
        a_fn = lambda d: (d.rect(0, 0, 1600, 900, 'FFE6B6'), d.dot(600, 450, 160, 'ED3222'))
        b_fn = lambda d: (d.rect(0, 0, 1600, 900, '112743'), d.dot(1000, 450, 180, 'FFB734'))
        anc_a = edit.MatchAnchor(600, 450, 1.0)
        anc_b = edit.MatchAnchor(1000, 450, 1.2)
        for mode in ('morph', 'iris', 'zoom_through', 'crossfade'):
            with self.subTest(match_mode=mode):
                d.rect(0, 0, 1600, 900, '000000')
                top = d.c.getSaveCount()
                edit.match_cut(d, 0.5, a_fn, b_fn, anc_a, anc_b, mode=mode, edge_color='ED3222')
                self.assertEqual(d.c.getSaveCount(), top)
                first = d.pix.copy()
                d.rect(0, 0, 1600, 900, '000000')
                edit.match_cut(d, 0.5, a_fn, b_fn, anc_a, anc_b, mode=mode, edge_color='ED3222')
                self.assertTrue(np.array_equal(first, d.pix))

        for layout, n_p in (('diptych', 2), ('diptych_h', 2), ('triptych', 3), ('quad', 4), ('slant', 2)):
            with self.subTest(split_layout=layout):
                panels = [a_fn if i % 2 == 0 else b_fn for i in range(n_p)]
                top = d.c.getSaveCount()
                edit.split_screen(d, panels, layout=layout, animate='slide', q=0.75)
                self.assertEqual(d.c.getSaveCount(), top)
                self.assertGreater(d.pix[:, :, :3].std(), 1.0)

        for enter in ('pop', 'slide', 'fade'):
            with self.subTest(pip_enter=enter):
                d.rect(0, 0, 1600, 900, '151414')
                top = d.c.getSaveCount()
                edit.pip(d, a_fn, q=0.8, enter=enter, label='CAM B', tilt=-2.0)
                self.assertEqual(d.c.getSaveCount(), top)

        # Beat grid, montage cuts & onset detection
        grid = edit.beat_grid(120.0, 2.0)
        self.assertEqual(len(grid), 5)
        cuts = edit.montage_cuts(0.0, 4, bpm=120.0, pattern=(2, 1, 1, 2))
        self.assertEqual(len(cuts), 4)
        self.assertTrue(all(cuts[i][1] == cuts[i + 1][0] for i in range(3)))

        # Audio DSP & mix.py v6 integration
        t = np.arange(RATE * 2, dtype=np.float32) / RATE
        stereo = np.stack([
            0.3 * np.sin(2 * np.pi * 220 * t) + 0.3 * np.sin(2 * np.pi * 6500 * t),
            0.3 * np.sin(2 * np.pi * 220 * t) + 0.3 * np.sin(2 * np.pi * 6500 * t),
        ], axis=1).astype(np.float32)
        panned = edit.pan_envelope(stereo, -0.8, 0.8)
        self.assertGreater(np.abs(panned[:8000, 0]).mean(), np.abs(panned[:8000, 1]).mean() * 2)
        self.assertGreater(np.abs(panned[-8000:, 1]).mean(), np.abs(panned[-8000:, 0]).mean() * 2)

        lpf = edit.filter_memory_lpf(stereo, cutoff_hz=900.0)
        # High-frequency 6500 Hz component must be heavily attenuated relative to raw while 220 Hz stays warm
        fft_raw = np.abs(np.fft.rfft(stereo[:, 0]))
        fft_lpf = np.abs(np.fft.rfft(lpf[:, 0]))
        freqs = np.fft.rfftfreq(len(t), 1.0 / RATE)
        bin_220 = int(np.argmin(np.abs(freqs - 220.0)))
        bin_6500 = int(np.argmin(np.abs(freqs - 6500.0)))
        self.assertLess(fft_lpf[bin_6500], fft_raw[bin_6500] * 0.05)
        self.assertGreater(fft_lpf[bin_220], fft_raw[bin_220] * 0.5)

        for preset in ('memory', 'radio', 'telephone', 'underwater', 'distant', 'warm'):
            out = edit.apply_fx_chain(stereo, preset)
            self.assertEqual(out.shape, stereo.shape)
            self.assertTrue(np.isfinite(out).all())
            self.assertLessEqual(float(np.abs(out).max()), 1.0)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p_wav = root / 'onsets.wav'
            _synth_percussive(p_wav, hits=(0.30, 0.90, 1.50), duration=2.0)
            onsets = edit.detect_onsets(p_wav, min_gap=0.25, threshold=0.30)
            self.assertEqual(len(onsets), 3)

            ep = root / 'dsp_mix'
            for s in ('plates', 'voice', 'foley'):
                (ep / s).mkdir(parents=True)
            sf.write(ep / 'voice/voice.wav', 0.35 * np.sin(2 * np.pi * 240 * t), RATE, subtype='PCM_24')
            sf.write(ep / 'foley/bed.wav', stereo, RATE, subtype='PCM_24')
            ev_j = edit.j_cut('bed', cut_at=1.0, lead=0.4, duration=1.2)
            ev_l = edit.l_cut('bed', cut_at=1.2, start=0.2, tail=0.5, src_duration=2.0)
            self.assertAlmostEqual(ev_j['at'], 0.6, places=3)
            self.assertAlmostEqual(ev_l['trim'][1], 1.5, places=3)
            (ep / 'mix.json').write_text(json.dumps({
                'narration': [[0.1, 1.1, 0.2]],
                'voice_fx': 'radio',
                'duck': {'depth': 0.5, 'attack_ms': 15, 'release_ms': 280},
                'swells': [{'start': 1.2, 'end': 1.9, 'db': 3.0}],
                'events': [
                    {'file': 'bed', 'bus': 'score', 'at': 0.0, 'trim': [0.0, 1.9], 'db': -15, 'pan': -0.6, 'pan_to': 0.6, 'fx': 'memory'},
                ],
            }), encoding='utf-8')
            audio.mix(ep, ep / 'mix.wav', 2.0, stems=True)
            mixed, sr = sf.read(ep / 'mix.wav')
            self.assertEqual((sr, mixed.shape), (RATE, (RATE * 2, 2)))
            self.assertTrue(np.isfinite(mixed).all())
            self.assertLessEqual(float(np.abs(mixed).max()), 1.0)

    def test_index_find_cheat_inspect_and_package(self):
        # Queryable index token budget (<= 250 tok per query)
        for args in (
            ('find', 'door latch', '--kind', 'foley'),
            ('find', 'ocean', '--kind', 'score'),
            ('find', 'halation', '--kind', 'api'),
            ('find', 'mesa', '--kind', 'palette'),
            ('find', 'ink'),
        ):
            out = cli(*args).stdout
            self.assertTrue(out.strip())
            self.assertLessEqual(len(out) / 4.0, 250.0, f'{args} exceeded 250 tok: {len(out)/4:.1f}')

        hits_json = json.loads(cli('find', 'latch', '--kind', 'foley', '--json').stdout)
        self.assertGreaterEqual(len(hits_json), 1)
        self.assertIn('snippet', hits_json[0])

        # Micro-cheatsheets budget (<= 450 tok per topic)
        idx_out = cli('cheat').stdout
        self.assertLessEqual(len(idx_out) / 4.0, 300.0)
        for topic in ('workflow', 'diorama', 'cinema', 'type', 'grade', 'vfx', 'edit', 'composer', 'audio', 'isolate', 'palettes', 'qa', 'cli'):
            out = cli('cheat', topic).stdout
            self.assertTrue(out.strip(), topic)
            self.assertLessEqual(len(out) / 4.0, 450.0, f'cheat {topic} exceeded 450 tok')

        # One-shot workspace inspector
        ins_txt = cli('inspect', '--project', ASSETS / 'v6-diorama').stdout
        self.assertIn('mode=declarative', ins_txt)
        ins_json = json.loads(cli('inspect', '--project', ASSETS / 'tide', '--json').stdout)
        self.assertEqual(len(ins_json['shots']), 5)

        # Portable skill packager (dir + .tar.gz)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            pkg_dir = root / 'red-thread-core'
            rep_d = json.loads(cli('package', '--out', pkg_dir, '--tier', 'core').stdout)
            self.assertTrue((pkg_dir / 'SKILL.md').is_file())
            self.assertTrue((pkg_dir / 'scripts/direct.py').is_file())
            self.assertTrue((pkg_dir / 'agents/skill-manifest.json').is_file())
            self.assertFalse((pkg_dir / '.git').exists())
            self.assertGreater(rep_d['files'], 20)

            pkg_tar = root / 'red-thread-core.tar.gz'
            rep_t = json.loads(cli('package', '--out', pkg_tar, '--tier', 'core').stdout)
            self.assertTrue(pkg_tar.is_file())
            self.assertLess(rep_t['size_mb'], 3.0)
            with tarfile.open(pkg_tar, 'r:gz') as tf:
                names = tf.getnames()
                self.assertTrue(any(n.endswith('SKILL.md') for n in names))
                self.assertFalse(any('/.git/' in n or '/.venv/' in n for n in names))

    def test_qa_clean_and_synthetic_defect_detection(self):
        # Clean projects pass QA in <= 150 tok compact JSON
        for proj in (ASSETS / 'tide', ASSETS / 'v6-diorama'):
            raw = cli('qa', '--project', proj, '--json').stdout
            rep = json.loads(raw)
            self.assertTrue(rep['ok'], rep)
            self.assertLessEqual(len(raw) / 4.0, 150.0, f'qa json exceeded 150 tok: {len(raw)/4:.1f}')

        # Targeted board flags (--shot, --times, --width)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cli('board', '--project', ASSETS / 'tide', '--out', root / 'b_shot', '--shot', 'Listen', '--width', '384', '--labels')
            self.assertGreater((root / 'b_shot/board.jpg').stat().st_size, 2048)
            cli('board', '--project', ASSETS / 'tide', '--out', root / 'b_time', '--times', '1.0,9.0', '--width', '320')
            self.assertGreater((root / 'b_time/board.jpg').stat().st_size, 2048)

            # Synthetic project with deliberate QA defects: WHITE_BOX, EYELINE_OCCLUDE, SAVE_LEAK, DEAD_FRAME, STATIC_SHOT
            bad = root / 'bad_proj'
            for s in ('plates', 'voice', 'foley'):
                (bad / s).mkdir(parents=True)
            # Unisolated pure white box plate
            wb = np.full((140, 140, 4), 255, dtype=np.uint8)
            wb[40:100, 40:100] = [200, 50, 40, 255]
            _save_rgba(bad / 'plates/hero_box.png', wb)
            # Foreground frame blocking central eyeline
            occ = np.zeros((180, 320, 4), dtype=np.uint8)
            occ[0:100, :] = [20, 20, 24, 255]
            _save_rgba(bad / 'plates/fg_block.png', occ)
            (bad / 'mix.json').write_text(json.dumps({'narration': [], 'events': []}), encoding='utf-8')
            (bad / 'film.py').write_text(
                'from rt.core import FPS\n'
                'SHOTS = [("Dead", 0, 60, ["hero_box"]), ("Leak", 60, 120, ["fg_block"])]\n'
                'MOMENTS = [0.5, 1.5, 2.5, 3.5]\n'
                'def draw(d, _, shot, i):\n'
                '    if shot["kind"] == "Dead":\n'
                '        d.rect(0, 0, 1600, 900, "151414")\n'
                '    else:\n'
                '        d.rect(0, 0, 1600, 900, "F3E6CA")\n'
                '        d.dot(800, 450, 140, "ED3222")\n'
                '        d.c.save()\n',
                encoding='utf-8',
            )
            run_compact = cli('qa', '--project', bad, '--json', ok=False)
            self.assertNotEqual(run_compact.returncode, 0)
            rep_c = json.loads(run_compact.stdout)
            self.assertFalse(rep_c['ok'])
            self.assertTrue(all(isinstance(item, str) for item in rep_c['issues']))

            run_verb = cli('qa', '--project', bad, '--json', '--verbose', ok=False)
            self.assertNotEqual(run_verb.returncode, 0)
            rep_v = json.loads(run_verb.stdout)
            codes = {i['code'] for i in rep_v['issues']}
            for expected in ('WHITE_BOX', 'EYELINE_OCCLUDE', 'DEAD_FRAME', 'SAVE_LEAK', 'STATIC_SHOT'):
                self.assertIn(expected, codes, f'Missing {expected} in {codes}')

    def test_composer_token_ratio_escape_hatch_and_surgical_patch(self):
        # 1. Verify >=65% token reduction & <=150 lines on a realistic 18-shot 3-minute multi-plane diorama spec
        shots = []
        pals = ('mesa', 'marine', 'orchard', 'afterhours', 'brass', 'lagoon')
        for idx in range(18):
            sh = {
                'id': f's{idx + 1:02d}',
                'use': 'diorama' if idx % 3 else 'dark_reveal',
                'palette': pals[idx % len(pals)],
                'layers': [
                    ['cut', f'hero_{idx % 4}', [720, 860], 480, 560, 'hero'],
                ],
                'audio': [['paper', 1.2, -18.0]],
            }
            if idx == 0:
                sh['layers'].append(['title', 'THREE MINUTES', 'STUDIO 6'])
            elif idx == 17:
                sh['layers'] = [['closing', 'THREE MINUTES', 'RED THREAD STUDIO 6']]
                sh['replace_layers'] = True
            shots.append(sh)

        spec_3m = {
            'schema': 'red-thread/6',
            'title': 'THREE MINUTES',
            'palette': 'mesa',
            'look': {'stock': 'cotton', 'grain': 0.3, 'misreg': 1.5, 'act_presets': ['warm_nostalgia', 'cool_tension', 'cathartic_gold']},
            'audio': {'score': {'file': 'score-tide', 'db': -17.0, 'quiet': [[128.5, 131.5]]}, 'room_tone': {'file': 'wind', 'db': -34.0}},
            'defaults': {'dur': 10.0, 'tr': 'origami_fold:0.6'},
            'templates': {
                'diorama': {'bg': 'paper', 'cam': 'dolly_in', 'layers': [['hills', 'sky', 570, 65, 2], ['frame', 'fg_gate', 'fore']]},
                'dark_reveal': {'bg': 'ink', 'cam': 'rack_fg_hero', 'layers': [['atmo', 'memory_lanterns']]},
            },
            'shots': shots,
        }
        compact_json = composer.format_story_json(spec_3m)
        film_py, mix_dict, manifest = composer.compile_spec(spec_3m)
        self.assertEqual((manifest['shots'], manifest['frames']), (18, 5400))
        mix_text = json.dumps(mix_dict, indent=2)
        ratio = len(compact_json.encode('utf-8')) / (len(film_py.encode('utf-8')) + len(mix_text.encode('utf-8')))
        self.assertLessEqual(ratio, 0.35, f'Token ratio {ratio:.3f} exceeded 0.35 (>=65% reduction required)')
        self.assertLessEqual(len(compact_json.splitlines()), 150)

        # Deterministic compilation
        film_py_2, mix_dict_2, _ = composer.compile_spec(spec_3m)
        self.assertEqual(film_py, film_py_2)
        self.assertEqual(mix_dict, mix_dict_2)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            # 2. new --from v6-diorama + board renders cleanly (verifies transition codegen!)
            v6_copy = root / 'v6_ep'
            cli('new', v6_copy, '--from', 'v6-diorama')
            self.assertTrue((v6_copy / 'story.json').is_file())
            cli('board', '--project', v6_copy, '--labels')
            self.assertGreater((v6_copy / 'build/board.jpg').stat().st_size, 4096)

            # 3. Custom-Python escape hatches + warm-cache single-shot patch (rebuilt == 1)
            proj = root / 'patch_ep'
            for s in ('plates', 'voice', 'foley'):
                (proj / s).mkdir(parents=True)
            (proj / 'custom_shots.py').write_text(
                'def custom_badge(d, cam, t, q, r=60):\n'
                '    d.dot(800, 450, r, "ED3222")\n'
                'def custom_full(d, shot, t, q, col="112743"):\n'
                '    d.rect(0, 0, 1600, 900, col)\n'
                '    d.dot(800, 450, 140 + 30 * q, "FFB734")\n',
                encoding='utf-8',
            )
            p_spec = {
                'schema': 'red-thread/6',
                'title': 'PATCH TEST',
                'palette': 'mesa',
                'shots': [
                    {'id': 's1', 'dur': 1.0, 'bg': 'paper', 'layers': [{'type': 'custom', 'fn': 'custom_badge', 'z': 'hero', 'args': {'r': 75}}]},
                    {'id': 's2', 'dur': 1.0, 'custom': 'custom_full', 'args': {'col': '112743'}},
                    {'id': 's3', 'dur': 1.0, 'bg': 'paper', 'layers': [{'type': 'shape', 'kind': 'dot', 'x': 800, 'y': 450, 'r': 120}]},
                    {'id': 's4', 'dur': 1.0, 'bg': 'ink', 'layers': [{'type': 'type', 'kind': 'closing_lockup', 'text': 'END'}]},
                ],
            }
            (proj / 'story.json').write_text(json.dumps(p_spec, indent=2), encoding='utf-8')
            cli('compose', '--project', proj)
            out_mp4 = proj / 'build/preview.mp4'
            r1 = render(episode(proj), proj, out_mp4, 160)
            self.assertEqual(r1['rebuilt'], 4)
            cli('patch', '--project', proj, '--shot', 's3', '--set', 'bg=ink')
            r2 = render(episode(proj), proj, out_mp4, 160)
            self.assertEqual(r2['rebuilt'], 1)
            self.assertEqual(render(episode(proj), proj, out_mp4, 160)['rebuilt'], 0)

            # 4. Imperative project mix.json patch fallback (no story.json)
            imp = root / 'imp_ep'
            cli('new', imp)
            res = json.loads(cli('patch', '--project', imp, '--set', 'events[0].db=-13.5').stdout)
            self.assertEqual(res['target'], 'mix.json')
            self.assertEqual(load(imp / 'mix.json')['events'][0]['db'], -13.5)

    def test_v6_end_to_end_pipeline_compose_qa_board_render_verify(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            proj = root / 'v6-short'
            for s in ('plates', 'voice', 'foley'):
                (proj / s).mkdir(parents=True)

            # 1. Isolate 16:9 FG frame + hero + echo plates
            raw_fg = root / 'raw_fg.png'
            raw_hero = root / 'raw_hero.png'
            _make_frame_cutout(raw_fg)
            _make_hero_cutout(raw_hero)
            isolate.isolate_image(raw_fg, proj / 'plates/fg_gate.png', frame=True)
            isolate.isolate_image(raw_hero, proj / 'plates/hero_lantern.png', frame=False)
            isolate.isolate_image(raw_hero, proj / 'plates/echo_past.png', frame=False)

            # 2. Align narration + prepare stereo score
            raw_voice = root / 'raw_voice.wav'
            raw_score = root / 'raw_score.wav'
            script_file = root / 'script.txt'
            _synth_voice(raw_voice, phrase_durs=(0.65, 0.70), gap=0.35, sr=24000)
            _synth_score(raw_score, duration=5.5, sr=44100)
            script_file.write_text('Step through the iron gate.\nKeep the lantern lit.\n', encoding='utf-8')
            aligned = align.align_narration(raw_voice, proj, 4.5, script=script_file, reveal_pause=1.4, update_mix=True)
            pipeline.prepare_score(raw_score, proj, name='score-orig')

            # 3. Declarative Studio 6 story.json with grade + vfx + edit + audio DSP
            spec = {
                'schema': 'red-thread/6',
                'title': 'LANTERN GATE',
                'palette': 'mesa',
                'look': {
                    'stock': 'cotton',
                    'grain': 0.28,
                    'misreg': 1.4,
                    'boil_fps': 12.0,
                    'act_presets': ['warm_nostalgia', 'cool_tension', 'cathartic_gold'],
                },
                'audio': {
                    'score': {'file': 'score-orig', 'db': -17.0, 'fade_in': 0.5, 'fade_out': 0.8},
                    'room_tone': {'file': 'wind', 'db': -34.0, 'bus': 'air'},
                    'duck': {'depth': 0.45, 'attack_ms': 18, 'release_ms': 320},
                },
                'shots': [
                    {
                        'id': 'opening',
                        'dur': 1.5,
                        'palette': 'mesa',
                        'bg': 'paper',
                        'cam': 'rack_fg_hero',
                        'layers': [
                            {'type': 'hills', 'z': 'sky', 'y': 570, 'amp': 60, 'layers': 2},
                            {'type': 'cut', 'plate': 'hero_lantern', 'x': [740, 820], 'y': 510, 'w': 380, 'z': 'hero', 'boil': 12},
                            {'type': 'atmo', 'name': 'fog', 'z': 0.5, 'alpha': 0.22},
                            {'type': 'frame', 'plate': 'fg_gate', 'z': 'fore'},
                            {'type': 'grade', 'kind': 'halftone', 'alpha': 0.12},
                            {'type': 'type', 'kind': 'title_whisper', 'text': 'LANTERN GATE', 'sub': 'STUDIO 6'},
                        ],
                        'audio': [{'file': 'paper', 'at': 1.1, 'sync': 1.08, 'db': -18.0, 'pan': [-0.4, 0.4]}],
                        'transition': {'kind': 'origami_fold', 'dur': 0.4},
                    },
                    {
                        'id': 'reveal',
                        'dur': 1.5,
                        'palette': 'marine',
                        'bg': 'ink',
                        'cam': 'dolly_breath',
                        'layers': [
                            {'type': 'echo', 'plate': 'echo_past', 'x': 440, 'y': 450, 'w': 320},
                            {'type': 'vfx', 'kind': 'audio_bloom', 'wav': 'voice/voice.wav', 'x': 800, 'y': 450},
                            {'type': 'atmo', 'name': 'storm', 'kind': 'embers', 'z': 1.1, 'count': 24},
                            {'type': 'prop', 'kind': 'card_flip', 'front': {'rect': 'second'}, 'back': {'handwritten': ['Hold the light.']}},
                            {'type': 'type', 'kind': 'counter', 'from': 1999, 'to': 2026, 'corner': 'tr', 'digits': 4},
                        ],
                        'audio': [{'file': 'prop-book-open', 'at': 0.25, 'sync': 0.018, 'db': -19.0, 'fx': 'memory'}],
                        'transition': {'kind': 'ink_bleed', 'dur': 0.4, 'edge': 'signal'},
                    },
                    {
                        'id': 'closing',
                        'dur': 1.5,
                        'palette': 'brass',
                        'bg': 'ink',
                        'layers': [
                            {'type': 'type', 'kind': 'closing_lockup', 'text': 'LANTERN GATE', 'sub': 'RED THREAD STUDIO 6'},
                        ],
                    },
                ],
            }
            (proj / 'story.json').write_text(json.dumps(spec, indent=2), encoding='utf-8')

            # 4. Compose (keeping aligned narration!), pre-flight check, CPU QA & visual board
            cli('compose', '--project', proj)
            self.assertEqual(len(load(proj / 'mix.json')['narration']), len(aligned['narration']))
            chk = json.loads(cli('check', '--project', proj).stdout)
            self.assertTrue(chk['ok'], chk)
            qa_rep = json.loads(cli('qa', '--project', proj, '--json').stdout)
            self.assertTrue(qa_rep['ok'], qa_rep)
            cli('board', '--project', proj, '--guides', '--labels')
            self.assertGreater((proj / 'build/board.jpg').stat().st_size, 4096)

            # 5. Full dual delivery + broadcast verify
            cli('render', '--project', proj, '--stems', '--compact',
                '--poster-title', 'LANTERN GATE', '--poster-subtitle', 'STUDIO 6')
            report = load(proj / 'build/render.json')
            self.assertEqual(report['version'], '6.0.0')
            self.assertEqual((report['compact']['width'], report['compact']['height']), (1280, 720))
            self.assertLess(report['compact']['size_bytes'], 8 * 1024 * 1024)
            self.assertEqual((report['poster']['width'], report['poster']['height']), (1920, 1080))
            self.assertTrue((proj / 'build/compact.mp4').is_file())
            self.assertTrue((proj / 'build/poster.jpg').is_file())

            cli('verify', '--project', proj)
            ver = load(proj / 'build/verify.json')
            self.assertTrue(ver['decoded'])
            self.assertEqual(ver['frames'], 135)
            self.assertLessEqual(ver['drift'], 1 / 30)
            self.assertLessEqual(ver['peak'], -0.8)


if __name__ == '__main__':
    unittest.main()

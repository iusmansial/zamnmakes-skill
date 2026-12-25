import json
import tempfile
import unittest
from pathlib import Path

import av
import numpy as np
import skia as sk
import soundfile as sf

from test_red_thread import ASSETS, RATE, ROOT, cli, load
from rt import align, cinema, diorama, isolate, pipeline, type as ty
from rt.chapters import cues
from rt.draw import Stage
from rt.picture import episode, render


def _save_rgba(path, arr):
    im = sk.Image.fromarray(
        np.ascontiguousarray(arr, dtype=np.uint8),
        colorType=sk.kRGBA_8888_ColorType,
        alphaType=sk.kUnpremul_AlphaType,
    )
    im.save(str(path), sk.kPNG)


def _load_rgba(path):
    im = sk.Image.open(str(path))
    return im.toarray(colorType=sk.kRGBA_8888_ColorType, alphaType=sk.kUnpremul_AlphaType)


def _synth_voice(path, phrase_durs=(0.85, 0.90, 0.80, 0.95), gap=0.45, sr=22050):
    chunks = [np.zeros(int(sr * 0.2), dtype='float32')]
    for i, dur in enumerate(phrase_durs):
        n = int(sr * dur)
        t = np.arange(n, dtype='float32') / sr
        env = np.minimum(1.0, np.minimum(t * 25.0, (dur - t) * 25.0))
        sig = (0.35 * np.sin(2 * np.pi * (175 + 22 * i) * t) + 0.12 * np.sin(2 * np.pi * 410 * t)) * env
        chunks.append(sig.astype('float32'))
        chunks.append(np.zeros(int(sr * gap), dtype='float32'))
    sf.write(path, np.concatenate(chunks), sr, subtype='PCM_16')


def _synth_score(path, duration=6.0, sr=44100):
    n = int(sr * duration)
    t = np.arange(n, dtype='float32') / sr
    left = 0.22 * np.sin(2 * np.pi * 220 * t) + 0.12 * np.sin(2 * np.pi * 330 * t)
    right = 0.22 * np.sin(2 * np.pi * 220.5 * t) + 0.12 * np.sin(2 * np.pi * 277.2 * t)
    sf.write(path, np.stack([left, right], axis=1).astype('float32'), sr, subtype='PCM_16')


def _make_frame_cutout(path, w=320, h=180):
    arr = np.full((h, w, 4), 255, dtype=np.uint8)
    # Thick dark architectural border leaving open solid-#FFFFFF center.
    arr[12:36, 12:w - 12] = [30, 28, 34, 255]
    arr[h - 36:h - 12, 12:w - 12] = [30, 28, 34, 255]
    arr[12:h - 12, 12:48] = [30, 28, 34, 255]
    arr[12:h - 12, w - 48:w - 12] = [30, 28, 34, 255]
    # Small isolated watermark sparkle in bottom-right corner on white background.
    arr[h - 10:h - 4, w - 10:w - 4] = [180, 180, 190, 255]
    _save_rgba(path, arr)


def _make_hero_cutout(path, size=180):
    arr = np.full((size, size, 4), 255, dtype=np.uint8)
    # Hero silhouette with enclosed pure-white interior highlight (must stay opaque!).
    arr[30:150, 40:140] = [210, 62, 46, 255]
    arr[62:110, 68:112] = [255, 255, 255, 255]
    # Isolated corner watermark.
    arr[size - 11:size - 4, size - 11:size - 4] = [165, 165, 175, 255]
    _save_rgba(path, arr)


class StudioV5(unittest.TestCase):
    def test_v5_brief_and_v4_checks(self):
        brief = json.loads(cli('brief').stdout)
        self.assertEqual(brief['look'], 'Red Thread')
        self.assertTrue(brief['version'].startswith(('5.', '6.')), brief['version'])
        self.assertGreaterEqual(brief['revision'], 11)
        for key in ('identity', 'motion', 'audio', 'qa'):
            self.assertIn(key, brief['active'])

        for proj in (ASSETS, ASSETS / 'tide', ASSETS / 'starter'):
            res = json.loads(cli('check', '--project', proj).stdout)
            self.assertTrue(res['ok'], res)

    def test_align_voice_slicer_and_captions(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / 'raw_charon.wav'
            proj = root / 'episode'
            script = root / 'script.txt'
            _synth_voice(raw, phrase_durs=(0.8, 0.9, 0.75, 0.85), gap=0.42, sr=22050)
            script.write_text(
                'The kettle hummed before dawn.\n'
                'Two tickets rested on the counter.\n'
                'One still carried her handwriting.\n'
                'Nobody ever closed the gate.\n',
                encoding='utf-8',
            )
            res = json.loads(cli(
                'align', raw, '--project', proj, '--target', '9.5',
                '--script', script, '--pause', '1.8', '--update-mix',
            ).stdout)
            self.assertEqual(res['phrases'], 4)
            self.assertEqual(res['cues'], 4)
            self.assertGreaterEqual(len(res['reveal_pauses']), 1)
            self.assertTrue(1.4 <= res['reveal_pauses'][0]['duration'] <= 2.2)

            info = sf.info(proj / 'voice/voice.wav')
            self.assertEqual((info.samplerate, info.subtype), (RATE, 'PCM_24'))

            nar = load(proj / 'mix.json')['narration']
            self.assertEqual(len(nar), 4)
            # 100% of spoken audio preserved at 1.0x cadence and strictly inside target runtime.
            self.assertTrue(all(lo < hi <= info.duration + 0.0001 for lo, hi, _ in nar))
            self.assertTrue(all(0 <= at and at + (hi - lo) <= 9.501 for lo, hi, at in nar))
            srt_rows = list(cues(proj / 'voice/captions.srt'))
            self.assertEqual(len(srt_rows), 4)
            self.assertTrue(pipeline.validate_audio(proj, seconds=9.5)['ok'])

            # Spoken duration exceeding target must fail rather than speeding up speech.
            with self.assertRaises(ValueError):
                align.slice_timeline([(0.0, 4.0), (4.5, 9.0)], target_seconds=5.0)

    def test_isolate_archetypes_and_watermark_cleanup(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw_dir = root / 'raw'
            out_dir = root / 'plates'
            raw_dir.mkdir()
            fg_raw = raw_dir / 'fg_gate.png'
            hero_raw = raw_dir / 'hero_mug.png'
            _make_frame_cutout(fg_raw)
            _make_hero_cutout(hero_raw)

            # Frame mode: transparent outer edge, transparent center opening, watermark removed, full 16:9 kept.
            fg_meta = json.loads(cli('isolate', fg_raw, out_dir / 'fg_gate.png', '--frame').stdout)
            fg = _load_rgba(out_dir / 'fg_gate.png')
            self.assertEqual(fg.shape[:2], (180, 320))
            self.assertTrue(fg_meta['watermark_removed'])
            self.assertEqual(fg[0, 0, 3], 0)          # outer edge clear
            self.assertEqual(fg[90, 160, 3], 0)       # open center clear
            self.assertEqual(fg[24, 160, 3], 255)     # top frame bar opaque
            self.assertEqual(fg[173, 313, 3], 0)      # corner watermark removed

            # Hero mode: outer edge transparent, interior white preserved, watermark removed, tightly cropped.
            hero_meta = json.loads(cli('isolate', hero_raw, out_dir / 'hero_mug.png', '--sticker-border', '4').stdout)
            hero = _load_rgba(out_dir / 'hero_mug.png')
            self.assertTrue(hero_meta['cropped'])
            self.assertTrue(hero_meta['watermark_removed'])
            self.assertLess(hero.shape[0], 160)
            self.assertLess(hero.shape[1], 160)
            # Center of cropped hero is the enclosed white highlight and must remain solid opaque.
            ch, cw = hero.shape[0] // 2, hero.shape[1] // 2
            self.assertEqual(hero[ch, cw, 3], 255)
            self.assertGreater(int(hero[ch, cw, 0]), 240)

            # Directory batch mode auto-detects fg_* as frame and hero_* as cropped cutout.
            batch = json.loads(cli('isolate', raw_dir, root / 'batch').stdout)
            self.assertEqual(len(batch), 2)
            by_name = {Path(r['dest']).name: r for r in batch}
            self.assertTrue(by_name['fg_gate.png']['frame'])
            self.assertFalse(by_name['hero_mug.png']['frame'])

    def test_diorama_perspective_dof_and_safe_framing(self):
        cam = diorama.DioramaCam(x=60, y=-20, push=0.22, dof=0.8)
        _, _, s_sky, v_sky = cam.project(400, 300, diorama.Z_SKY)
        _, _, s_mid, v_mid = cam.project(400, 300, diorama.Z_MID)
        _, _, s_hero, v_hero = cam.project(400, 300, diorama.Z_HERO)
        _, _, s_fore, v_fore = cam.project(400, 300, diorama.Z_FORE)
        self.assertLess(s_sky, s_mid)
        self.assertLess(s_mid, s_hero)
        self.assertLess(s_hero, s_fore)
        self.assertEqual((v_sky, v_mid, v_hero, v_fore), (1.0, 1.0, 1.0, 1.0))

        # Far layers drift slower than foreground layers.
        x_sky, _, _, _ = cam.project(800, 450, diorama.Z_SKY)
        x_fore, _, _, _ = cam.project(800, 450, diorama.Z_FORE)
        self.assertGreater(abs(x_fore - 800), abs(x_sky - 800))

        # Pushing past a foreground plane smoothly fades visibility to zero instead of dividing by zero.
        past = diorama.DioramaCam(push=0.72)
        _, _, _, v_past = past.project(800, 450, diorama.Z_FORE)
        self.assertEqual(v_past, 0.0)

        # Shallow DOF softens far (z < 0.6) and extreme fg (z > 1.35) while keeping hero sharp.
        self.assertGreater(cam.blur_for(diorama.Z_SKY), 0.0)
        self.assertEqual(cam.blur_for(diorama.Z_HERO), 0.0)
        self.assertGreater(cam.blur_for(diorama.Z_FORE), 0.0)
        self.assertLess(cam.shadow_for(diorama.Z_SKY), cam.shadow_for(diorama.Z_FORE))

        # Safe framing helper keeps top-edge foreground props cleanly above character eyelines.
        prop_y = diorama.safe_top_prop_y(140, pin_y=0.0)
        chk = diorama.check_eyeline_clearance(prop_y + 140)
        self.assertTrue(chk['ok'])
        self.assertLessEqual(prop_y + 140, diorama.SAFE_FRAME['top_fg_max_y'])

        # Stage context manager & safe guide overlay keep Skia save stack balanced.
        d = Stage(320, 180)
        top = d.c.getSaveCount()
        with cam.plane(d, diorama.Z_MID):
            d.rect(400, 300, 200, 120, 'ED3222')
        diorama.draw_safe_guides(d)
        self.assertEqual(d.c.getSaveCount(), top)

        shots = [('A', 0, 150, []), ('B', 150, 300, []), ('C', 300, 450, [])]
        m = diorama.qa_moments(shots, target=18, extras=[7.25])
        self.assertGreaterEqual(len(m), 18)
        self.assertIn(7.25, m)

    def test_cinema_effects_and_printshop_typography(self):
        d = Stage(320, 180)
        cases = [
            ('card_flip_front', lambda: cinema.card_flip(d, 0.22, lambda d: d.rect(-200, -120, 400, 240, '218F96'), lambda d: d.rect(-200, -120, 400, 240, 'ED3222'), tilt=-3)),
            ('card_flip_mid', lambda: cinema.card_flip(d, 0.50, lambda d: d.rect(-200, -120, 400, 240, '218F96'), lambda d: d.rect(-200, -120, 400, 240, 'ED3222'))),
            ('card_flip_back', lambda: cinema.card_flip(d, 0.85, lambda d: d.rect(-200, -120, 400, 240, '218F96'), lambda d: d.rect(-200, -120, 400, 240, 'ED3222'), axis='x')),
            ('page_unfold', lambda: cinema.page_unfold(d, 0.78, lines=[('March ledger', True), ('Return ticket', False)])),
            ('door_part_door', lambda: cinema.door_part(d, 0.42, lambda: d.rect(0, 0, 1600, 900, 'FFB734'), style='door')),
            ('door_part_curtain', lambda: cinema.door_part(d, 0.45, style='curtain')),
            ('iris_circle', lambda: cinema.iris_tunnel(d, 260, (800, 450), '0B0B0F', 65, shape='circle')),
            ('iris_keyhole', lambda: cinema.iris_tunnel(d, 220, (800, 450), '0B0B0F', 40, shape='keyhole')),
            ('viewfinder_hud', lambda: cinema.viewfinder_hud(d, 12, 'f/2.8', '1/250', rec=True, t=1.2)),
            ('receding_windows', lambda: cinema.receding_time(d, 0.4, mode='windows')),
            ('receding_floors', lambda: cinema.receding_time(d, 0.6, mode='floors')),
            ('receding_cards', lambda: cinema.receding_time(d, 0.5, mode='notifications')),
            ('p_rain_near', lambda: cinema.p_rain(d, 1.4, layer_z=1.4, puddles=True, cam_x=40)),
            ('p_steam', lambda: cinema.p_steam(d, 800, 620, 2.3)),
            ('p_hills', lambda: cinema.p_hills(d, 120, 0.35, layers=2, palette_cols=['164E77', '112743'], ridge_line='FEEFCF')),
            ('light_shafts', lambda: cinema.light_shafts(d, 1.5)),
            ('memory_lanterns', lambda: cinema.memory_lanterns(d, 2.0, cam_x=30)),
            ('warm_bloom', lambda: cinema.warm_bloom(d, 800, 450, 0.5)),
            ('handwritten', lambda: ty.handwritten(d, ['First line', 'Second line', 'Payoff line'], 0.85)),
            ('ledger_sheet', lambda: ty.ledger_sheet(d, [('Room 4B', 'PAID', 0.4), ('Postage', 'UNPAID', None)], 0.85, header='ARCHIVE', stamp_text='x 7 YEARS', stamp_at=0.65)),
            ('counter', lambda: ty.counter(d, 4, 42, 0.62, prefix='FLOOR ', corner='tr')),
            ('title_whisper', lambda: ty.title_whisper(d, 'QUIET HARBOR', 0.45, subtitle='1999')),
            ('closing_lockup', lambda: ty.closing_lockup(d, 'QUIET HARBOR', 0.9, sublabel='RED THREAD STUDIO 5', credit='2026')),
        ]
        for name, fn in cases:
            with self.subTest(effect=name):
                d.rect(0, 0, 1600, 900, '151414')
                top = d.c.getSaveCount()
                fn()
                self.assertEqual(d.c.getSaveCount(), top)
                first = d.pix.copy()
                d.rect(0, 0, 1600, 900, '151414')
                fn()
                self.assertTrue(np.array_equal(first, d.pix))
                self.assertGreater(d.pix[:, :, :3].std(), 0.5)

    def test_preflight_validator_transition_auto_union_and_dual_delivery(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            proj = root / 'v5-short'
            for sub in ('plates', 'voice', 'foley'):
                (proj / sub).mkdir(parents=True)

            # 1. Isolate 16:9 foreground frame + hero + echo plates.
            raw_fg = root / 'raw_fg.png'
            raw_hero = root / 'raw_hero.png'
            _make_frame_cutout(raw_fg)
            _make_hero_cutout(raw_hero)
            isolate.isolate_image(raw_fg, proj / 'plates/fg_gate.png', frame=True)
            isolate.isolate_image(raw_hero, proj / 'plates/hero_mug.png', frame=False)
            isolate.isolate_image(raw_hero, proj / 'plates/echo_past.png', frame=False)

            # 2. Align raw narration + prepare silence-split original stereo score.
            raw_voice = root / 'voice_raw.wav'
            raw_score = root / 'score_raw.wav'
            script_file = root / 'script.txt'
            _synth_voice(raw_voice, phrase_durs=(0.75, 0.80, 0.75), gap=0.35, sr=24000)
            _synth_score(raw_score, duration=6.5, sr=44100)
            script_file.write_text('Open the gate.\nTurn the card over.\nRemember the porch.\n', encoding='utf-8')

            aligned = align.align_narration(raw_voice, proj, 6.0, script=script_file, reveal_pause=1.4)
            score_meta = pipeline.prepare_score(raw_score, proj, name='score-orig')
            score_events = pipeline.split_score_events(
                'score-orig', score_meta['duration'], 6.0,
                quiet_windows=[(2.4, 3.6)], db=-17.0, post_reveal_db=-15.5,
            )
            self.assertEqual(len(score_events), 2)
            self.assertEqual(score_events[0]['trim'], [0.0, 2.4])
            self.assertEqual(score_events[1]['trim'], [3.6, 6.0])
            # Also confirm shorter cues wrap strictly inside actual WAV duration.
            wrapped = pipeline.split_score_events('score-orig', 3.5, 6.0, quiet_windows=[(2.4, 3.6)])
            self.assertTrue(all(0.0 <= e['trim'][0] < e['trim'][1] <= 3.5 for e in wrapped))
            (proj / 'mix.json').write_text(json.dumps({
                'narration': aligned['narration'],
                'events': score_events,
            }, indent=2), encoding='utf-8')

            # 3. Write v5 multi-plane film where Opening transitions into Reveal via fx.transition
            #    WITHOUT listing Reveal's plates in Opening's SHOTS or reveal in Opening's CAMERAS.
            film_code = '''"""Studio 5 integration test film."""
from rt.core import FPS
from rt.press import ramp, finish
from rt import printshop as fx, diorama as dio, cinema as cin, type as ty

LOCAL_EDITS = True
SHOTS = [
    ('Opening', 0, 75, ['fg_gate', 'hero_mug']),
    ('Reveal', 75, 135, ['echo_past']),
    ('Closing', 135, 180, []),
]
MOMENTS = dio.qa_moments(SHOTS, target=18, extras=[3.5])

def opening(d, t):
    q = ramp(t, 0.0, 2.5)
    ink, paper, red, teal, gold, shadow = fx.palette('mesa')
    d.rect(0, 0, 1600, 900, paper)
    cam = dio.DioramaCam.dolly(q, push=(0.0, 0.22), pan_x=(-20, 20), dof=0.6)
    cin.p_hills(d, cam.x, dio.Z_SKY, y=590, amp=60, col=shadow)
    dio.p_cut(d, cam, 'hero_mug', 800, 480, 420, z=dio.Z_HERO)
    cin.p_steam(d, 800, 410, t)
    cam.frame(d, 'fg_gate', z=dio.Z_FORE)
    ty.title_whisper(d, 'PORCH LIGHT', q, subtitle='V5 TEST')
    if t > 2.0:
        fx.transition(d, 'pages', ramp(t, 2.0, 2.5), lambda: reveal(d, t), edge=red)

def reveal(d, t):
    q = ramp(t, 2.5, 4.5)
    ink, paper, red, teal, gold, shadow = fx.palette('marine')
    d.rect(0, 0, 1600, 900, ink)
    cin.memory_echo(d, 'echo_past', 480, 450, 380, alpha=0.35, blur=3.0, tint=gold)
    cin.card_flip(
        d, ramp(t, 2.8, 4.2),
        front_fn=lambda d: d.rect(-240, -150, 480, 300, teal),
        back_fn=lambda d: ty.handwritten(d, ['Come home.', 'Key under pot.'], ramp(t, 3.5, 4.4), x=0, y=-40),
    )
    ty.counter(d, 1999, 2014, q, corner='tr', digits=4)

def closing(d, t):
    ty.closing_lockup(d, 'PORCH LIGHT', ramp(t, 4.5, 6.0), sublabel='RED THREAD STUDIO 5')

CAMERAS = {'Opening': [opening], 'Reveal': [reveal], 'Closing': [closing]}

def draw(d, _, shot, i):
    t = (shot['start'] + i) / FPS
    CAMERAS[shot['kind']][0](d, t)
    finish(d)
'''
            (proj / 'film.py').write_text(film_code, encoding='utf-8')

            # 4. Pre-flight check passes and auto-unions Reveal's echo_past + reveal into Opening!
            chk = json.loads(cli('check', '--project', proj).stdout)
            self.assertTrue(chk['ok'], chk)
            self.assertIn('Opening', chk['auto_unioned'])
            self.assertIn('echo_past', chk['auto_unioned']['Opening']['plates'])
            self.assertIn('reveal', chk['auto_unioned']['Opening']['cameras'])

            # 5. Mandatory storyboard visual QA board (18 panels + guides + labels).
            cli('board', '--project', proj, '--guides', '--labels')
            self.assertGreater((proj / 'build/board.jpg').stat().st_size, 4096)

            # 6. Full dual delivery: 1080p master + stems + Drive-ready 720p <8 MB + 16:9 poster!
            cli('render', '--project', proj, '--stems', '--compact',
                '--poster-title', 'PORCH LIGHT', '--poster-subtitle', 'STUDIO 5')
            report = load(proj / 'build/render.json')
            self.assertTrue(report['version'].startswith(('5.', '6.')), report['version'])
            self.assertIn('compact', report)
            self.assertIn('poster', report)
            self.assertEqual((report['compact']['width'], report['compact']['height']), (1280, 720))
            self.assertLess(report['compact']['size_bytes'], 8 * 1024 * 1024)
            self.assertEqual((report['poster']['width'], report['poster']['height']), (1920, 1080))
            self.assertTrue((proj / 'build/compact.mp4').is_file())
            self.assertTrue((proj / 'build/poster.jpg').is_file())

            # Verify broadcast master decode, loudness, peak, and A/V sync.
            cli('verify', '--project', proj)
            ver = load(proj / 'build/verify.json')
            self.assertTrue(ver['decoded'])
            self.assertEqual(ver['frames'], 180)
            self.assertLessEqual(ver['drift'], 1 / 30)

            # 7. Verify pre-flight validator catches out-of-bounds trim and missing audio clip.
            bad_mix = load(proj / 'mix.json')
            bad_mix['events'].append({'file': 'score-orig', 'bus': 'score', 'at': 0, 'trim': [0.0, 99.0], 'db': -20})
            (proj / 'mix.json').write_text(json.dumps(bad_mix), encoding='utf-8')
            bad_run = cli('check', '--project', proj, ok=False)
            self.assertNotEqual(bad_run.returncode, 0)
            self.assertIn('exceeds actual WAV duration', bad_run.stdout)

            bad_mix['events'] = [{'file': 'does-not-exist', 'at': 0, 'db': -20}]
            (proj / 'mix.json').write_text(json.dumps(bad_mix), encoding='utf-8')
            bad_run2 = cli('check', '--project', proj, ok=False)
            self.assertNotEqual(bad_run2.returncode, 0)
            self.assertIn('not found', bad_run2.stdout)

            # 8. Verify genuinely undeclared plate STILL fails render() (v4 safety contract preserved).
            src = (proj / 'film.py').read_text(encoding='utf-8')
            (proj / 'film.py').write_text(
                src.replace("dio.p_cut(d, cam, 'hero_mug'", "dio.p_cut(d, cam, 'undeclared_ghost'"),
                encoding='utf-8',
            )
            with self.assertRaisesRegex(ValueError, 'dependencies'):
                render(episode(proj), proj, proj / 'build/bad.mp4', 320)


if __name__ == '__main__':
    unittest.main()

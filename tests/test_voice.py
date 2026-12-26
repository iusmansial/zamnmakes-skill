import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from test_red_thread import cli, load
from rt import align, composer, narrate
from rt.picture import episode, timeline


class VoiceDirectionTests(unittest.TestCase):
    def test_recorded_lines_compose_and_stale_picture(self):
        class Reader:
            def create(self, text, **options):
                # An interior breath must not turn a single line into two cues.
                return np.r_[np.ones(4800)*.2, np.zeros(9000), np.ones(6000)*.1], 24000

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            raw = p/'read.wav'
            lines = ['Will you wait?', 'I did.', 'All night.']
            spans = narrate.record_lines(Reader(), lines, raw, 'af_heart', 'en-us')
            spec = {'shots': [{'id': str(i), 'dur': 2} for i in range(3)]}
            spec['shots'][1].update(cue=2, cue_offset=-.12, audio=[['click', .15, -14]])
            (p/'story.json').write_text(json.dumps(spec))
            read = align.align_narration(raw, p, 9, script=lines, phrases=spans, update_mix=True)
            self.assertEqual(read['cues'], 3)
            self.assertIn('All night.', (p/'voice/captions.srt').read_text())
            cues = read['narration']
            starts = [0, round((cues[1][2]-.12)*30), round(cues[2][2]*30)]
            for _ in range(2):
                report = composer.compile_project(p/'story.json')
                self.assertEqual(report['frames'], 270)
                self.assertEqual([s['start'] for s in timeline(episode(p))], starts)
                mix = load(p/'mix.json')
                self.assertEqual(mix['narration'], cues)
                self.assertAlmostEqual(mix['events'][0]['at'], starts[1]/30+.15, places=3)
            self.assertEqual(load(p/'story.json'), spec)
            mix['narration'][1][2] += .1
            (p/'mix.json').write_text(json.dumps(mix))
            self.assertIn('compose again', cli('render','--project',p,ok=False).stderr)

    def test_split_group_and_override(self):
        voice = {'target': 8, 'narration': [[0,1,.4],[1,2,2],[2,3,5]]}
        spec = {'audio': {'voice': voice}, 'shots': [{'id': str(i)} for i in range(5)]}
        _, _, report = composer.compile_spec(spec)
        self.assertEqual(list(report['shot_starts'].values()), [0,1.2,2,5,6.5])
        spec['shots'] = spec['shots'][:2]
        _, _, report = composer.compile_spec(spec)
        self.assertEqual(report['shot_starts']['1'], 2)
        spec['shots'][1]['cue'] = 3
        self.assertEqual(composer.compile_spec(spec)[2]['shot_starts']['1'], 5)
        for bad in [dict(cue=0),dict(cue=4),dict(cue_offset=-7),dict(cue_offset='late')]:
            spec['shots'][1] = dict(id='bad', **bad)
            self.assertFalse(composer.validate_spec(spec)['ok'])

    def test_unvoiced_and_bad_takes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'demo'
            cli('new', p)
            for action in ['draft','render','mix','verify']:
                response = cli(action,'--project',p,ok=False)
                self.assertNotEqual(response.returncode,0)
                self.assertIn('--allow-no-voice', response.stderr)
            self.assertFalse((p/'build/picture.mp4').exists())
            self.assertIn('Render picture first',cli('mix','--project',p,'--allow-no-voice',ok=False).stderr)
            raw = p/'read.wav'
            sf.write(raw, np.ones(48000)*.15, 48000)
            align.align_narration(raw, p, 4, update_mix=True)
            previous = (p/'voice/voice.wav').read_bytes()
            sf.write(raw, np.ones(96000)*.35, 48000)
            with self.assertRaises(ValueError):
                align.align_narration(raw, p, 1, update_mix=True)
            self.assertEqual(previous, (p/'voice/voice.wav').read_bytes())

    def test_theme_and_accent_choices(self):
        brief = json.loads(cli('brief').stdout)['active']
        self.assertIn('theme', brief['identity'])
        self.assertIn('accent colors', brief['identity'])
        self.assertIn('Narrate every film', brief['audio'])
        spec = {'accents':['2266FF','FFAA11'], 'shots':[{'id':'a','hero':'eye','dur':2}]}
        self.assertIn("accents=['2266FF', 'FFAA11']", composer.compile_spec(spec)[0])
        for bad in [[], 'blue', ['ZZZZZZ'], ['111111']*3]:
            self.assertFalse(composer.validate_spec(dict(spec, accents=bad))['ok'])

import tempfile
import unittest
from pathlib import Path

import numpy as np
import skia as sk

from test_red_thread import ASSETS, cli, load
from rt import composer, isolate, pipeline, qa, storyboard
from rt.draw import Stage
from rt.picture import episode


class StoryboardTests(unittest.TestCase):
    def test_minimal_direction_and_validation(self):
        spec = {'shots': [{'id': str(i), 'hero': 'eye', 'dur': 2} for i in range(5)]}
        shots = composer._expand_shots(spec)
        self.assertEqual([s['beat'] for s in shots], list(storyboard.BEATS))
        self.assertEqual([s['colors'] for s in shots], [2,3,3,4,3])
        self.assertEqual(shots[1]['transition']['kind'], 'dive')
        self.assertNotIn('beat', spec['shots'][0])
        for bad in ({'colors': 5}, {'focus':[1.1,0]}, {'aim':[0,0]}, {'beat':'bad'},
                    {'cam':'static'}, {'hero':None}, {'hero':'', 'tr':'dive'}):
            with self.subTest(bad=bad):
                shot = dict(spec['shots'][0], **bad)
                self.assertFalse(composer.validate_spec({'shots':[shot]})['ok'])

    def test_template_dependency_motion_and_exact_transition(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'demo'
            cli('new', folder, '--from', 'signal')
            spec = load(folder/'story.json')
            self.assertEqual(spec, load(ASSETS/'signal/story.json'))
            for ratio, w, h in [('16:9',320,180), ('9:16',180,320)]:
                spec['aspect_ratio'] = ratio
                src, _, _ = composer.compile_spec(spec)
                (folder/'film.py').write_text(src)
                m = episode(folder)
                shots, _, _ = pipeline.union_transition_deps(m, folder)
                self.assertTrue({'tower','witness','torch','roofs'} <= set(shots[2]['art']))
                d = Stage(w,h)
                def frame(s, i):
                    d.plates = s['art']
                    m.draw(d, None, s, i)
                    self.assertEqual(d.c.getSaveCount(), 1)
                    self.assertTrue((d.pix[:,:,3] == 255).all())
                    return d.pix.copy()
                for s in shots:
                    first = frame(s,0)
                    mid = frame(s,s['frames']//2)
                    self.assertGreater(np.mean(first != mid), .03)
                for i in (2,3):
                    s = shots[i]
                    frame(s,s['frames']-9)
                    np.testing.assert_array_equal(frame(s,s['frames']-1),frame(shots[i+1],0))

    def test_only_marked_hole_is_transparent(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp)/'in.png', Path(tmp)/'out.png'
            raw = np.full((50,50,4),255,np.uint8)
            raw[5:45,5:45,:3] = 30
            raw[20:30,10:20,:3] = 255
            raw[20:30,30:40,:3] = 255
            sk.Image.fromarray(raw).save(str(src),sk.kPNG)
            cli('isolate',src,dst,'--hole','0.3','0.5','--no-crop')
            result = qa._load_rgba(dst)
            self.assertEqual(result[25,15,3],0)
            self.assertEqual(result[25,35,3],255)
            self.assertNotEqual(cli('isolate',src,dst,'--hole','1.8','0',ok=False).returncode,0)

    def test_native_matte_and_decontamination(self):
        raw = np.full((32,32,4),255,np.uint8)
        raw[5:27,5:27,:3] = 180
        raw[6:26,6:26,:3] = 30
        raw[11:19,11:19,:3] = 255
        out, info = isolate.isolate_array(raw,crop=False)
        self.assertGreater(info['unmatted_pixels'],0)
        self.assertTrue((out[16,4:6,:3] == 30).all())
        self.assertTrue(0 < out[16,5,3] < 255)
        self.assertEqual(tuple(out[15,15]), (255,255,255,255))
        out[16,5] = [255,255,255,110]
        again, info = isolate.isolate_array(out,crop=False)
        self.assertTrue(info['native_alpha'])
        np.testing.assert_array_equal(out,again)

    def test_monochrome_character_render_and_green_signal(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'plates').mkdir()
            source = np.zeros((100,100,4),np.uint8)
            source[10:90,10:50] = (238,30,42,255)
            source[10:90,50:90] = (34,224,20,255)
            sk.Image.fromarray(source,colorType=sk.kRGBA_8888_ColorType).save(
                str(folder / 'plates/face.png'),sk.kPNG)
            spec = {'look':{'grain':False}, 'shots':[
                {'id':'first','dur':2,'hero':'face','beat':'clue','tr':'cut'},
                {'id':'second','dur':2,'palette':'mesa','bg':'signal','layers':[
                    ['character','face',[640,960],450,500,{'shadow':0,'tint':'signal','blend':'multiply'}]]},
                {'id':'legacy','dur':2,'layers':[['cut','face',800,450,500]]}]}
            film, _, manifest = composer.compile_spec(spec)
            self.assertEqual(manifest['plates'],['face'])
            (folder/'film.py').write_text(film)
            mod = episode(folder)
            stage = Stage(800,450)
            def picture(idx, frame):
                mod.draw(stage,None,{'kind':spec['shots'][idx]['id'],'start':idx*60,'frames':60},frame)
                return stage.pix[:,:,:3].astype(int)
            first = picture(0,0)
            self.assertGreater(((first[:,:,1]-first[:,:,2])>90).sum(),1000)
            self.assertEqual(np.ptp(first[225,300]),0)
            self.assertEqual(np.ptp(first[225,445]),0)
            for t,x in ((0,320),(59,480)):
                pix = picture(1,t)
                self.assertEqual(np.ptp(pix[225,x-55]),0)
                self.assertEqual(np.ptp(pix[225,x+55]),0)
                self.assertGreater(pix[225,x+55,0]-pix[225,x-55,0],40)
                self.assertGreater(np.ptp(pix[225,x+108]),100)
            self.assertGreater(np.ptp(picture(2,0)[225,345]),100)
            stage = Stage(450,800)
            vertical = picture(1,0)
            ys, xs = np.nonzero(np.ptp(vertical,axis=2) == 0)
            self.assertGreater(len(xs), 10000)
            self.assertAlmostEqual(np.ptp(xs)/np.ptp(ys),1,delta=.03)
            self.assertIn('black and white',pipeline.cutout_prompt('hero_prop','sister','fern'))

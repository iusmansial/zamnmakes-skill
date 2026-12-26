import tempfile,unittest,json,sys,os
from pathlib import Path
from test_red_thread import cli,ROOT,ASSETS,load,np,sf,RATE
from rt import motion,ledger
from rt.draw import Stage
from rt.chapters import cues
from rt.audio import mix
from rt.picture import episode,render
from gallery import paint, BANK

class Studio(unittest.TestCase):
    def test_thermal_gate(self):
        from rt.queue import ThermalGate
        gate=ThermalGate(94)
        for t,heat,expected in [(0,91,False),(1,94,True),(2,90,True),(12,91,True),
                                (13,93,True),(14,91,True),(15,90,False),
                                (16,98,True),(17,85,False),(21,None,False)]:
            self.assertEqual(gate.hold(heat,t),expected)

    def test_preview(self):
        from rt import press
        press.ASSETS=ASSETS
        self.assertEqual([len(x) for x in motion.BANK.values()],[30,40,30,25,40,25])
        from rt.core import checksum
        thumbs=list((ASSETS/"motion").glob("*.jpg"))
        self.assertEqual(len(set(map(checksum,thumbs))),266)
        d=Stage(160,90)
        for section,names in BANK.items():
            for key in names:
                with self.subTest(section=section, key=key):
                    top=d.c.getSaveCount()
                    paint(d,section,key,.37)
                    self.assertEqual(d.c.getSaveCount(),top)
                    first=d.pix.copy()
                    paint(d,section,key,.37)
                    self.assertTrue(np.array_equal(first,d.pix))
                    self.assertGreater(d.pix[:,:,:3].std(),1)
                    self.assertTrue((ASSETS/'motion'/f'{section}-{key}.jpg').is_file())
    def test_bank(self):
        bank=ASSETS/'foley'
        keys=json.loads((bank/'catalog.js').read_text().split('=',1)[1].strip().rstrip(';'))
        self.assertGreaterEqual(len({v['key'] for v in keys if v['group']!='Score'}),300)
        for row in keys:
            x=sf.info(bank/(row['key']+'.wav'))
            self.assertTrue(x.frames and x.samplerate==RATE)
            self.assertTrue(0<=row['cue'].get('sync',0)<x.duration)
    def test_preferences(self):
        with tempfile.TemporaryDirectory() as w:
            p=Path(w)/'ledger';p.touch()
            ledger.record('shot','closed door','a reference',path=p,state='success',source='reel 4')
            ledger.record('color','green','test',path=p)
            ledger.record('tone','too shrill','review',path=p,state='rejected')
            ctx=ledger.context(p)
            self.assertEqual((ctx['active'],ctx['avoid'],ctx['examples']),({},{'tone':'too shrill'},{'shot':'closed door'}))
    def test_plan(self):
        with tempfile.TemporaryDirectory() as w:
            folder=Path(w);text=folder/'read.txt';dest=folder/'plan'
            text.write_text('I saw a bicycle wheel. Where was the rider? The street was empty. But the bell rang. '*46)
            cli('plan',text,'--seconds','660','--out',dest,'--motif','brass bell')
            plan=load(dest/'plan.json')
            self.assertEqual(len(plan['chapters']),11)
            self.assertEqual(sum(c['frames'] for c in plan['chapters']),19800)
            self.assertEqual(plan['chapters'][-1]['beats'][-1]['role'],'answer')
            self.assertEqual(plan['timing'],'estimated')
            for c in plan['chapters']:
                self.assertEqual(sum(b['frames'][1]-b['frames'][0] for b in c['beats']),c['frames'])
            self.assertNotEqual(cli('plan',text,'--out',dest,'--motif','new',ok=False).returncode,0)
    def test_chapters(self):
        with tempfile.TemporaryDirectory() as w:
            root=Path(w);srt=root/'test.srt';voice=root/'aligned.wav';dest=root/'study'
            srt.write_text('1\n00:00:00,050 --> 00:00:00,850\nLook again.\n\n2\n00:00:01,150 --> 00:00:01,890\nThe red thread.\n')
            x=(np.sin(np.arange(RATE*2)*.033)*np.linspace(.1,.42,RATE*2)).astype('f')
            sf.write(voice,x,RATE,subtype='FLOAT')
            cli('plan',srt,'--out',dest,'--motif','ticket','--chapter','1','--voice',voice)
            chapters=sorted(dest.glob('ch*'))
            self.assertEqual(len(chapters),2)
            for op in ('pause','resume','enqueue','work'):
                cli(op,*(chapters if op=='enqueue' else []),'--queue',root/'spool')
            status=json.loads(cli('status','--queue',root/'spool').stdout)
            self.assertEqual([r['state'] for r in status['jobs']],['done','done'])
            cli('assemble',*chapters,'--out',root/'final')
            report=load(root/'final/verify.json')
            self.assertEqual((report['frames'],report['subtitles'],report['drift']),(60,2,0))
            self.assertEqual(list(cues(root/'final/film.srt')),list(cues(srt)))
            data=np.concatenate([sf.read(c/'build/voice.wav')[0][:,0] for c in chapters])
            np.testing.assert_allclose(data,x*(10**(-4/20)/np.abs(x).max()),atol=2e-7)
            one=chapters[0]
            cli('render','--project',one,'--stems')
            self.assertTrue(load(one/'build/render.json')['delivery_reused'])
            before=(one/'build/mix.wav').stat().st_mtime_ns
            cli('draft','--project',one,'--stems')
            self.assertTrue((one/'build/draft.mp4').is_file())
            self.assertEqual(before,(one/'build/mix.wav').stat().st_mtime_ns)
            (one/'build/fx.wav').write_bytes(b'bad stem')
            cli('render','--project',one,'--stems')
            self.assertFalse(load(one/'build/render.json')['delivery_reused'])
            (one/'mix.json').write_text((one/'mix.json').read_text()+' ')
            self.assertNotEqual(cli('assemble',*chapters,'--out',root/'bad',ok=False).returncode,0)
    def test_local_edits(self):
        with tempfile.TemporaryDirectory() as w:
            folder=Path(w);text=folder/'read.txt';dest=folder/'plan'
            text.write_text('What is it? A distant star. It will shine.')
            cli('plan',text,'--seconds','9','--out',dest,'--motif','star')
            base=dest/'ch001';src=base/'film.py';pic=folder/'preview.mp4'
            first=render(episode(base),base,pic,160)
            self.assertGreater(first['rebuilt'],1)
            move=load(dest/'plan.json')['chapters'][0]['beats'][0]['move']
            src.write_text(src.read_text().replace(move,'push-reverse',1))
            self.assertEqual(render(episode(base),base,pic,160)['rebuilt'],1)
            self.assertEqual(render(episode(base),base,pic,160)['rebuilt'],0)

    def test_colour_direction(self):
        from rt.direction import TREATMENTS,bed_events,contact
        from rt import vignettes
        self.assertEqual(vignettes.select('A spinning wheel','science',[]),'wheel')
        self.assertEqual(vignettes.select('We hear a passing train','report',[]),'express')
        self.assertEqual(set(TREATMENTS),set(vignettes.PAIRS))
        self.assertEqual(len(vignettes.NAMES),24)
        from rt.printshop import PALETTES
        self.assertEqual(len(PALETTES),13)
        self.assertEqual(PALETTES['fern'].split()[2:4], ['009663', '63F5A8'])
        self.assertEqual(len({v[2] for v in TREATMENTS.values()}),12)
        for a,b,key,*_ in TREATMENTS.values():
            self.assertIn(a,PALETTES)
            self.assertIn(b,PALETTES)
            events=bed_events(key,67)
            duration=sf.info(ASSETS/'foley'/('score-'+key+'.wav')).duration
            self.assertAlmostEqual(events[-1]['at']+events[-1]['trim'][1],67)
            self.assertTrue(all(e['trim'][1]<=duration+.0001 for e in events))
        self.assertEqual(contact('A door opens','cut','plant',0)['file'],'prop-metal-latch')
        with tempfile.TemporaryDirectory() as w:
            base=Path(w);text=base/'story.txt'
            text.write_text('A camera follows a bird toward the sea. A whale rises under the water. '*10)
            choices=[]
            for i,v in enumerate([0,0,3]):
                root=base/str(i)
                cli('plan',text,'--seconds','60','--motif','feather','--pace','detail','--out',root,
                    '--variation',str(v),'--palette','marine','--score','pond')
                plan=load(root/'plan.json')
                beats=plan['chapters'][0]['beats']
                self.assertGreater(len(beats),12)
                self.assertEqual(plan['score'],'pond')
                self.assertEqual(plan['treatment'],'natural')
                self.assertTrue(all(b['colors']=='marine' and b['alternate'] for b in beats))
                self.assertGreater(len({b['layout'] for b in beats}),4)
                choices.append(beats)
            self.assertEqual(choices[0],choices[1])
            self.assertNotEqual(choices[0],choices[2])
            self.assertEqual([b['frames'] for b in choices[0]],[b['frames'] for b in choices[2]])
            cli('new',base/'copy','--from','tide')
            self.assertTrue((base/'copy'/'plates'/'whale.png').is_file())
            prompts=load(base/'copy'/'art-prompts.json')['subjects']
            self.assertEqual(set(prompts),{p.stem for p in (base/'copy'/'plates').glob('*.png')})

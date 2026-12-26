import os,sys,unittest,subprocess,tempfile,json
from pathlib import Path
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from rt.core import ROOT,ASSETS,load,RATE
from rt.ledger import record,context
from rt.picture import episode,render,timeline
from rt.audio import record as sound
from rt.delivery import check
from rt.press import plate
import numpy as np
import soundfile as sf

def cli(*args,ok=True):
    run=subprocess.run([sys.executable,str(ROOT/'scripts/direct.py'),*args],text=True,capture_output=True)
    if ok and run.returncode:raise RuntimeError(run.stdout+run.stderr)
    return run

class Tests(unittest.TestCase):
    def test_direction(self):
        with tempfile.TemporaryDirectory() as work:
            ledger=Path(work)/'log'
            ledger.touch()
            record('voice','A','chosen',True,ledger)
            record('voice','B','try',False,ledger)
            self.assertEqual(context(ledger)['active'],{'voice':'A'})
            for _ in range(2):record('voice','B','chosen',True,ledger)
            self.assertEqual(context(ledger)['active'],{'voice':'B'})
            self.assertEqual(context(ledger)['revision'],3)

    def test_sync(self):
        impulse=np.zeros((RATE,1),dtype='f')
        impulse[12000]=1
        dest=np.zeros((RATE,2),dtype='f')
        sound(dest,impulse,.7,-5,trim=(.05,.75),sync=.25,rate=.8,pan=.9,echo=.31)
        self.assertEqual(dest[:,1].argmax(),33600)
        self.assertGreater(dest[:,1].max(),dest[:,0].max()*3)

    def test_reference(self):
        m=episode(ASSETS)
        shots=timeline(m)
        self.assertEqual(sum(s['frames'] for s in shots),480)
        for name in {a for s in shots for a in s['art']}:
            pic,*_=plate(name,96)
            self.assertGreater(pic.height(),2)
        for path in (ASSETS/'foley').glob('*.wav'):
            self.assertEqual(sf.info(path).samplerate,RATE)
        for e in load(ASSETS/'mix.json')['events']:
            info=sf.info(ASSETS/'foley'/(e['file']+'.wav'))
            start,end=e.get('trim',(0,info.duration))
            self.assertTrue(0<=start<=e.get('sync',start)<end<=info.duration+.0001)
        self.assertTrue((ROOT/'references/the-reply.mp4').is_file())

    def test_project(self):
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)/'my episode'
            cli('new',folder)
            self.assertNotEqual(cli('new',folder,ok=False).returncode,0)
            self.assertEqual(load(folder/'direction.json'),context())
            cli('board','--project',folder)
            out=folder/'build'
            self.assertGreater((out/'board.jpg').stat().st_size,1024)
            cli('draft','--allow-no-voice','--project',folder,'--stems')
            info=load(out/'draft.json')
            self.assertEqual(info['rebuilt'],2)
            self.assertTrue(check(out/'draft.mp4',120,640,False,True)['decoded'])
            for bus in ['air','voice','score','fx']:
                self.assertEqual(sf.info(out/(bus+'.wav')).frames,RATE*4)
            data=load(folder/'mix.json')
            data['events'][0]['db']-=12
            (folder/'mix.json').write_text(json.dumps(data))
            cli('draft','--allow-no-voice','--project',folder)
            after=load(out/'draft.json')
            self.assertEqual(after['rebuilt'],0)
            self.assertNotEqual(after['sha256'],info['sha256'])
            # Edit the first camera only, including the same-second, same-size case.
            f=folder/'film.py'
            f.write_text(f.read_text().replace('251,INK','247,INK'))
            film=episode(folder)
            with self.assertRaises(SystemExit):
                render(film,folder,out/'preview.mp4',640,reuse_only=True)
            report=render(film,folder,out/'preview.mp4',640)
            self.assertEqual(report['rebuilt'],1)
            # An undeclared plate should fail before it becomes a reusable clip.
            f.write_text(f.read_text().replace('d.dot(350,419,247,INK)',"cut(d,'missing',350,419,247)"))
            with self.assertRaisesRegex(ValueError,'dependencies'):
                render(episode(folder),folder,out/'preview.mp4',640)

if __name__=='__main__':unittest.main()

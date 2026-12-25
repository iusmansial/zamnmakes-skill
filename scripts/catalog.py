"""Rebuild the offline audition page's compact dataset after changing the sound bank."""
from rt.core import ASSETS,load
import json
from pathlib import Path
import numpy as np
import soundfile as sf

labels=[
    ('click','Torch switch','Objects'),('04','Heavy relay','Objects'),('06','Brass latch','Objects'),
    ('03','Wood & felt','Objects'),('07','Metal ping','Objects'),('power','Power loss','Objects'),
    ('thread','Thread under tension','Paper'),('paper','Page tear','Paper'),('pencil','Wax pencil','Paper'),
    ('02','Page & scribble','Paper'),('swish','Card whip','Movement'),('boom','Blackout hit','Movement'),
    ('city','City at midnight','Space'),('wind','Rooftop gust','Space'),('08','Behind glass','Space'),
    ('01','Rain on tin','Space'),('score','The Reply','Score')]
def build():
    bank=ASSETS/'foley'
    cues=load(ASSETS/'mix.json')['events']
    out=[]
    items={item[0]:item[1:] for item in labels}
    items.update(load(bank/"takes.json"))
    for file in sorted(bank.glob('*.wav')):
        items.setdefault(file.stem,(file.stem,'Other'))
    for code,(label,group) in items.items():
        path=bank/(code+'.wav')
        if not path.exists():continue
        raw,rate=sf.read(path,dtype='float32',always_2d=True)
        x=np.max(np.abs(raw),axis=1)
        n=max(1,len(x)//164)
        bins=np.max(np.pad(x,(0,-len(x)%n)).reshape((-1,n)),axis=1)
        bars=np.maximum(1,np.rint((bins/max(.00001,bins.max()))**.63*20)).astype(int).tolist()
        # Align the first clear transient in a replacement sample, preserving the attack.
        onset=int(np.argmax(x>.18*x.max()))
        attack=round(onset/rate,5)
        cue=next((e for e in cues if e['file']==code),dict(file=code,at=max(.5,attack),db=-20,sync=attack,fade=[.001,.012]))
        if group=='Score':
            cue=dict(file=code,at=0,bus='score',db=-19,fade=[.35,1.4])
        out.append(dict(key=code,title=label,group=group,seconds=round(len(x)/rate,3),bars=bars,cue=cue))
    (bank/'catalog.js').write_text('const LIB='+json.dumps(out,ensure_ascii=False)+';\n',encoding='utf-8')
    print(len(out),'takes •',bank/'index.html')
if __name__=='__main__':build()

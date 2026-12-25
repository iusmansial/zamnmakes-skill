"""Speech first. Use actual subtitle gaps for edits and leave an editable film for every reel."""
import re,json,math
import numpy as np
from pathlib import Path
import soundfile as sf
from .core import FPS, RATE
from .chapters import stamp,cues
from .ledger import context

def cmdline(cmd):
    p=cmd.add_parser('plan',help='Build editable timing studies from timed captions or a reading script')
    p.add_argument('script',type=Path)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--seconds',type=float)
    p.add_argument('--chapter',type=float,default=60)
    p.add_argument('--voice',type=Path,help='One aligned 48 kHz WAV with SRT')
    p.add_argument('--motif',required=True,help='The physical clue to plant and pay off')
    p.set_defaults(dispatch=plan)

def ms(f):return round(1000*f/FPS)

def ingest(args):
    if args.seconds is not None and args.seconds<=0:raise ValueError('Expected a positive run time')
    if args.chapter<=0 or not args.motif.strip():raise ValueError('Set a chapter length and a visible motif')
    if args.script.suffix.lower()=='.srt':
        lines=list(cues(args.script))
        if not lines:raise ValueError('No captions')
        duration=lines[-1][1]/1000
        if args.voice:
            info=sf.info(args.voice)
            if info.samplerate!=RATE or info.channels>2:raise ValueError('Use 48 kHz mono or stereo narration')
            duration=max(duration,info.duration)
        n=round(args.seconds*FPS) if args.seconds else math.ceil(duration*FPS-1e-8)
        if n<1 or ms(n)<lines[-1][1] or (args.voice and n*(RATE//FPS)<info.frames):
            raise ValueError('Duration would cut off narration or subtitles')
        return lines,n,'timed'
    if args.voice:raise ValueError('Supply an aligned SRT with the WAV. Text timing is an estimate.')
    text=args.script.read_text(encoding='utf-8-sig').strip()
    groups=[]
    for phrase in re.split(r'(?<=[.?!])\s+|\n+',text):
        words=phrase.split()
        k=math.ceil(len(words)/11)
        for i in range(k):groups.append(' '.join(words[round(len(words)*i/k):round(len(words)*(i+1)/k)]))
    if not groups:raise ValueError('Empty script')
    weights=[len(s.split())+.85 for s in groups]
    n=round((args.seconds or sum(weights)*.40)*FPS)
    if n<len(groups)*6:raise ValueError('Too many lines for this duration')
    lines=[];total=0
    for s,w in zip(groups,weights):
        a=round(ms(n)*total/sum(weights))
        total+=w
        b=round(ms(n)*total/sum(weights))
        if b-a<2:raise ValueError('Too little reading time')
        lines.append((a,b-min(140,(b-a)//6),s))
    return lines,n,'estimated'

def partition(lines,n,seconds):
    # Candidate boundaries land on integral frames in the middle of gaps.
    points=[(0,0)]
    for j,((a,b,_),(c,_,_)) in enumerate(zip(lines,lines[1:]),1):
        f=round((b+c)*FPS/2000)
        if b<=ms(f)<=c and points[-1][0]<f<n:points.append((f,j))
    points.append((n,len(lines)))
    count=max(1,min(len(points)-1,round(n/(FPS*seconds))))
    k=0
    for j in range(1,count+1):
        stop=len(points)-1 if j==count else min(range(k+1,len(points)-count+j),key=lambda z:abs(points[z][0]-n*j/count))
        a,i=points[k];b,h=points[stop]
        yield a,b,lines[i:h]
        k=stop

def shot_groups(rows,start,end):
    lo=start;part=[]
    for j,(a,b,t) in enumerate(rows):
        part.append(t)
        if j+1==len(rows):break
        next_a,next_b,next_t=rows[j+1]
        boundary=round((b+next_a)*FPS/2000)
        if boundary-lo<1.55*FPS or end-boundary<1.45*FPS:continue
        if next_t.startswith('[') or (next_b/1000*FPS-lo<3.8*FPS and '?' not in t):continue
        yield lo-start,boundary-start,part
        lo=boundary;part=[]
    yield lo-start,end-start,part

CHOICES={
 'plant':('push-near','iris-east','dust-low','lean-soft','rings-plain','thread','Hide the clue in an ordinary action. Leave its purpose unexplained.'),
 'trace':('track-far','tear-east','dust-low','step-right','nodes-plain','paper','Follow the handoff. End on the next object at the same screen position.'),
 'witness':('drift-far','fold-west','shadow-low','nod-soft','pulse-plain','03','Let the witness notice first. Hold the silhouette through the breath.'),
 'scale':('pull-near','slats-south','speed-low','lean-left','bars-plain','pencil','Open from a detail into the real scale. Check the units against the source.'),
 'turn':('punch-near','split-west','rays-ivory','recoil-soft','chain-plain','boom','Break the established direction on the contradiction. Stop the background movement.'),
 'question':('crane-far','shutter-north','leak-red','lean-late','mesh-plain','click','Crop out the answer. Let a moving shadow point to the missing piece.'),
 'echo':('arc-far','tear-west','rain-low','rise-late','orbit-plain','swish','Revisit the opening angle. Change one detail that contradicts it.'),
 'answer':('pull-far','iris-east','dust-ivory','nod-late','rings-plain',None,'Repeat the opening geometry and let the clue resolve in silence.')
}
def choose(t,j,count,motif):
    text=t.lower()
    if j==0:return 'plant'
    if j==count-1:return 'answer'
    if re.search(r'\b(but|until|except|never|instead|nobody|yet|actually|wrong)\b',text):return 'turn'
    if '?' in t or re.search(r'\b(why|how|asked)\b',text):return 'question'
    if motif.lower() in text or (count>4 and j==count-2):return 'echo'
    if re.search(r'\b(she|he|her|father|daughter|mother|son|friend|child|people|family)\b',text):return 'witness'
    if re.search(r'\d|\b(twice|million|billion|thousand|percent|seconds|years)\b',text):return 'scale'
    return 'trace'

def caption(subject):
    words=[w.strip('.,!?“”') for w in subject.split()]
    filler=set("a at an and to or i was she he they my her his it as the is of in on by with this when had for would but then from their have that me you we been".split())
    significant=[w for w in words if w.lower() not in filler] or words
    return ' '.join(significant[-3:]).upper()

def write_json(path,x):path.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n',encoding='utf8')

def project(folder,start,end,rows,beats,voice,gain):
    for sub in ('plates','voice','foley'):(folder/sub).mkdir(parents=True)
    src=['"""Timing study. Replace symbolic marks with directed compositions. Local time per shot."""',
         'from rt import motion','from rt.core import FPS','from rt.press import finish','from pathlib import Path',
         'LOCAL_EDITS=True','def art(key):','    return [key] if (Path(__file__).parent/"plates"/(key+".png")).is_file() else []',
         'SHOTS=[']
    events=[];notes=[]
    for beat in beats:
        a,b=beat['frames'];key=beat['key']
        src.append(f'    ({key!r}, {a}, {b}, art({key!r})),')
        notes.append(f"**{key} · {a/FPS:.2f}s · {beat['role']}**  \n{beat['line']}  \n{beat['direction']}  \nPlate suggestion — {beat['subject']}")
        if beat['cue']:events.append(beat['cue'])
    src+= [']','MOMENTS=motion.moments(SHOTS)']
    for beat in beats:
        key=beat['key']
        opts={k:beat[k] for k in ['role','label','move','reveal','atmosphere','actor','diagram']}
        src.extend(['',f'def {key}(d,shot,q):',f'    motion.study(d,shot,q,**{opts!r})'])
    src+=['','CAMERAS={fn.__name__:[fn] for fn in ['+', '.join(b['key'] for b in beats)+']}',
          'def draw(d,_,shot,i):','    CAMERAS[shot["kind"]][0](d,shot,i/max(1,shot["frames"]-1))','    finish(d)']
    (folder/'film.py').write_text('\n'.join(src)+'\n',encoding='utf8')
    (folder/'story.md').write_text('# Timing study\n\n'+ '\n\n'.join(notes)+'\n',encoding='utf8')
    (folder/'voice/captions.srt').write_text('\n'.join(f'{j}\n{stamp(a-ms(start))} --> {stamp(min(ms(end-start),b-ms(start)))}\n{t}\n' for j,(a,b,t) in enumerate(rows,1)),encoding='utf8')
    nar=[]
    if voice:
        lo=start*(RATE//FPS);hi=end*(RATE//FPS)
        if lo<sf.info(voice).frames:
            x,_=sf.read(voice,start=lo,stop=hi,dtype='float32')
            sf.write(folder/'voice/voice.wav',x,RATE,subtype='FLOAT')
            nar=[[0,len(x)/RATE,0]]
    cfg=dict(narration=nar,events=events)
    if nar:cfg['continuous_gain']=gain
    if not events and not nar:events.append(dict(file='city',db=-34,at=0,bus='air'))
    write_json(folder/'mix.json',cfg)

def plan(args):
    lines,n,timing=ingest(args)
    gain=None
    if args.voice:
        peak=max((float(np.abs(b).max()) for b in sf.blocks(args.voice,blocksize=65536,dtype='float32')),default=0)
        if not np.isfinite(peak) or peak<.0001:raise ValueError('Empty or invalid narration')
        gain=10**(-4/20)/peak
    sheets=list(partition(lines,n,args.chapter))
    groups=[list(shot_groups(rows,a,b)) for a,b,rows in sheets]
    count=sum(map(len,groups))
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    write_json(out/'direction.json',context())
    j=0;chapters=[];last=None
    for ci,((start,end,rows),group) in enumerate(zip(sheets,groups),1):
        beats=[]
        for a,b,parts in group:
            t=' '.join(' '.join(x.split()) for x in parts)
            spoken=re.sub(r'\[.*?\]','',t).strip() or t
            role=choose(spoken,j,count,args.motif)
            if role==last and role not in ('answer','plant'):role='trace' if role!='trace' else 'witness'
            last=role
            move,transition,air,actor,diagram,fx,why=CHOICES[role]
            key=f's{j+1:04}'
            subject=args.motif if role in ('plant','answer','echo') else spoken
            cue=None
            if fx and (role!='witness' or j%2) and not (role=='trace' and j%3):
                cue=dict(file=fx,at=round((a+min(7,(b-a)//3))/FPS,4),db=-21 if role=='turn' else -26)
                if fx=='boom':cue.update(sync=.082)
                if fx=='paper':cue.update(trim=[1.67,2.79],sync=2.197)
                if fx=='thread':cue.update(sync=.436)
            beats.append(dict(key=key,frames=[a,b],role=role,line=t,subject=subject,direction=why,
                label=caption(subject),move=move,reveal=transition,
                atmosphere=air,actor=actor,diagram=diagram,cue=cue))
            j+=1
        name=f'ch{ci:03}'
        project(out/name,start,end,rows,beats,args.voice,gain)
        chapters.append(dict(folder=name,frame=start,frames=end-start,beats=beats))
    summary=dict(timing=timing,voice=bool(args.voice),motif=args.motif,frames=n,seconds=n/FPS,shots=count)
    write_json(out/'plan.json',dict(**summary,chapters=chapters))
    print(json.dumps(dict(**summary,chapters=len(chapters),folder=str(out)),indent=2))

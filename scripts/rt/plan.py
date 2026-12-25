"""Speech first. Use actual subtitle gaps for edits and leave an editable film for every reel."""
import re,json,math
import numpy as np
from pathlib import Path
import soundfile as sf
from .core import FPS, RATE
from .chapters import stamp,cues
from .ledger import context
from .direction import TREATMENTS, propose, treatment, bed_events, contact
from .printshop import PALETTES
from . import vignettes

def cmdline(cmd):
    p=cmd.add_parser('plan',help='Build editable timing studies from timed captions or a reading script')
    p.add_argument('script',type=Path)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--seconds',type=float)
    p.add_argument('--chapter',type=float,default=60)
    p.add_argument('--voice',type=Path,help='One aligned 48 kHz WAV with SRT')
    p.add_argument('--motif',required=True,help='The physical clue to plant and pay off')
    p.add_argument('--treatment', choices=['auto', *TREATMENTS], default='auto')
    p.add_argument('--palette', choices=list(PALETTES), help='Lock a named palette for the entire cut')
    scores=[t[2] for t in TREATMENTS.values()]
    p.add_argument('--score', choices=['auto','none', *scores], default='auto')
    p.add_argument('--pace', choices=['hold','balanced','detail'], default='balanced')
    p.add_argument('--variation', type=int, default=0, help='Change visual choices without retiming narration')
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

def shot_groups(rows,start,end,pace):
    shortest,target={'hold':(2.8,6.2),'balanced':(1.55,3.8),'detail':(1.15,2.5)}[pace]
    lo=start;part=[]
    for j,(a,b,t) in enumerate(rows):
        part.append(t)
        if j+1==len(rows):break
        next_a,next_b,next_t=rows[j+1]
        boundary=round((b+next_a)*FPS/2000)
        if boundary-lo<shortest*FPS or end-boundary<shortest*FPS:continue
        if next_t.startswith('[') or (next_b/1000*FPS-lo<target*FPS and '?' not in t):continue
        yield lo-start,boundary-start,part
        lo=boundary;part=[]
    yield lo-start,end-start,part

def detail_groups(group):
    """Place extra reaction or material inserts inside long spoken phrases."""
    for a,b,parts in group:
        count=max(1,round((b-a)/(2.45*FPS)))
        for i in range(count):
            left=a+round((b-a)*i/count)
            right=a+round((b-a)*(i+1)/count)
            yield left,right,parts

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

def project(folder,start,end,rows,beats,voice,gain,score):
    for sub in ('plates','voice','foley'):(folder/sub).mkdir(parents=True)
    src=['"""Timing study. Replace symbolic marks with directed compositions. Local time per shot."""',
         'from rt import motion, direction, printshop, vignettes','from rt.press import finish','from pathlib import Path',
         'SHARED_INPUTS=[Path(direction.__file__),Path(vignettes.__file__)]',
         'LOCAL_EDITS=True','def art(key):','    return direction.layers(Path(__file__).parent,key)',
         'SHOTS=[']
    events=bed_events(score,(end-start)/FPS);notes=[]
    for beat in beats:
        a,b=beat['frames'];key=beat['key']
        src.append(f'    ({key!r}, {a}, {b}, art({key!r})),')
        notes.append(f"**{key} · {a/FPS:.2f}s · {beat['role']}**  \n{beat['line']}  \n{beat['direction']}  \nAlternative — {beat['alternate']}  \nArt — {beat['subject']} · {beat['colors']} · {beat['layout']} · sketch {beat['illustration']}")
        if beat['cue']:events.append(beat['cue'])
    src+= [']','MOMENTS=motion.moments(SHOTS)']
    for beat in beats:
        key=beat['key']
        opts={k:beat[k] for k in ['layout','label','move','reveal','overlay','diagram','colors','gesture','illustration']}
        src.extend(['',f'def {key}(d,shot,q):',f'    direction.board_scene(d,shot,q,**{opts!r})'])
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
    groups=[list(shot_groups(rows,a,b,args.pace)) for a,b,rows in sheets]
    if args.pace=='detail':groups=[list(detail_groups(g)) for g in groups]
    film=treatment(' '.join(line for _,_,line in lines),args.treatment)
    primary,secondary,default_music,_,_=TREATMENTS[film]
    score=default_music if args.score=='auto' else args.score
    recent=[];objects=[]
    count=sum(map(len,groups))
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    write_json(out/'direction.json',context())
    j=0;chapters=[];last=None;last_hit=None
    for ci,((start,end,rows),group) in enumerate(zip(sheets,groups),1):
        beats=[]
        for a,b,parts in group:
            t=' '.join(' '.join(x.split()) for x in parts)
            spoken=re.sub(r'\[.*?\]','',t).strip() or t
            role=choose(spoken,j,count,args.motif)
            if role==last and role not in ('answer','plant'):role='trace' if role!='trace' else 'witness'
            last=role
            choice=propose(spoken,role,j,recent,film,args.variation)
            choice['overlay']=choice.pop('effect')
            choice['colors']=args.palette or (secondary if role in ('turn','answer','echo') else primary)
            choice['diagram']=['orbit','gear','nodes','pulse','mesh','rings'][j%6]+'-plain'
            key=f's{j+1:04}'
            subject=args.motif if role in ('plant','answer','echo') else spoken
            sketch=vignettes.select(subject if role in ('plant','answer') else spoken,film,objects,args.variation)
            objects.append(sketch)
            choice['illustration']=sketch
            cue=contact(spoken,choice['reveal'],role,round((a+min(7,(b-a)//3))/FPS,4))
            if cue and cue['file']==last_hit:cue=None
            last_hit=cue and cue['file']
            beats.append(dict(key=key,frames=[a,b],role=role,line=t,subject=subject,
                label=caption(subject),cue=cue,**choice))
            j+=1
        name=f'ch{ci:03}'
        project(out/name,start,end,rows,beats,args.voice,gain,score)
        chapters.append(dict(folder=name,frame=start,frames=end-start,beats=beats))
    summary=dict(treatment=film,score=score,pace=args.pace,variation=args.variation,timing=timing,voice=bool(args.voice),motif=args.motif,frames=n,seconds=n/FPS,shots=count)
    write_json(out/'plan.json',dict(**summary,chapters=chapters))
    print(json.dumps(dict(**summary,chapters=len(chapters),folder=str(out)),indent=2))

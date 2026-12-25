"""Stream verified chapter media into a single frame-accurate export."""
from pathlib import Path
import json,re,sys
from tempfile import TemporaryDirectory
import soundfile as sf
from .core import load,checksum,FPS,RATE,digest
from .reel import _join,valid,publish
from .delivery import master,check
from .receipts import inputs
from .picture import episode,render

def stamp(ms):
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'

def cues(srt):
    last=0
    def parse(value):
        h,m,s,ms=map(int,re.split('[:,.]',value))
        return ((h*60+m)*60+s)*1000+ms
    for block in re.split(r'\n\s*\n',srt.read_text(encoding='utf-8-sig').strip()):
        seq,times,words=block.split('\n',2)
        a,b=map(parse,times.split(' --> '))
        if last>a or a>=b:raise ValueError(f'Caption overlap in {srt}: {times}')
        yield a,b,words
        last=b

def assemble(args):
    out=args.out.resolve()
    out.mkdir(exist_ok=True,parents=True)
    packets=[];chapters=[];rows=[];count=0;keys=[]
    with TemporaryDirectory(dir=out) as scratch:
        temp=Path(scratch)
        mix=temp/'mix.wav'
        with sf.SoundFile(mix,'w',RATE,2,subtype='FLOAT') as bus:
            for p in args.projects:
                base=p.resolve()
                folder=base/'build'
                if out in (base,folder):raise ValueError('Choose an independent output folder')
                if not args.repeats and str(base) in [c['project'] for c in chapters]:
                    raise ValueError('Duplicate chapter. Pass --repeats if intentional.')
                verified=load(folder/'verify.json')
                receipt=load(folder/'film.receipt.json')
                picture=folder/'picture.mp4'
                report=render(episode(base),base,picture,1920,reuse_only=True)
                frames=report['frames']
                src=folder/'mix.wav'
                if not (verified['decoded'] and verified['frames']==frames and
                        checksum(folder/'film.mp4')==verified['sha256']==receipt['files']['film.mp4']
                        and receipt['files']['mix.wav']==checksum(src)
                        and receipt['key']==inputs(base,picture,'fx.wav' in receipt['files'])):
                    raise ValueError('Render and verify this chapter first: '+str(base))
                keys.append(load(picture.with_suffix('.cache.json'))['sha256'])
                packets.append((picture,frames))
                chapters.append(dict(project=str(base),frame=count,seconds=round(count/FPS,4),frames=frames))
                with sf.SoundFile(src) as audio:
                    if (audio.samplerate,audio.channels,len(audio))!=(RATE,2,frames*RATE//FPS):
                        raise ValueError('Sound length is inconsistent with picture')
                    for block in audio.blocks(blocksize=65536,dtype='float32'):bus.write(block)
                srt=base/'voice/captions.srt'
                if srt.exists():
                    for a,b,text in cues(srt):
                        if b>round(1000*frames/FPS):raise ValueError('Caption exceeds chapter duration')
                        def at(n):return stamp(round(count*1000/FPS+n))
                        rows.append(f'{len(rows)+1}\n{at(a)} --> {at(b)}\n{text}\n')
                count+=frames
        dest=out/'picture.mp4'
        key=digest(['chapters-3',keys])
        if not valid(dest,key):
            _join(temp/'picture.mp4',packets,FPS)
            publish(temp/'picture.mp4',dest,key)
        subs=temp/'film.srt'
        if rows:subs.write_text('\n'.join(rows),encoding='utf8')
        movie=out/'film.mp4'
        master(mix,subs,dest,movie,count,1920)
        if not rows:(out/'film.srt').unlink(missing_ok=True)
        mix.replace(out/'mix.wav')
    stats=check(movie,count,1920,bool(rows),True)
    stats.update(sha256=checksum(movie),chapters=chapters,subtitles=len(rows))
    if getattr(args,'compact',False):
        from .pipeline import export_compact
        stats['compact']=export_compact(movie,out/'compact.mp4',max_mb=getattr(args,'max_mb',8.0))
    (out/'verify.json').write_text(json.dumps(stats,indent=2))
    print(json.dumps(stats,indent=2))

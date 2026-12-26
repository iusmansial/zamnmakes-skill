"""Reassemble the picture without transcoding. Check the delivered movie."""
import subprocess,re,shutil,json,os
from pathlib import Path
import av
from .core import FPS, RATE
from .audio import mix

def ff(*args,level='error'):
    binary=shutil.which('ffmpeg')
    if not binary:raise SystemExit('FFmpeg is required on PATH for final audio and subtitles.')
    cmd=[binary,'-nostdin','-hide_banner','-loglevel',level,'-y',*map(str,args)]
    return subprocess.run(cmd,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)

def levels(path,mono=False):
    filter_=('pan=mono|c0=0.5*c0+0.5*c1,' if mono else '')+'ebur128=framelog=verbose:peak=true'
    log=ff('-vn','-sn','-i',path,'-vn','-sn','-af',filter_,'-f','null','-',level='info').stderr
    def get(expr):
        fields=re.findall(expr,log)
        if not fields:raise ValueError('Check FFmpeg ebur128 output')
        return float(fields[-1])
    return get(r'\bI:\s+([-\d.]+) LUFS'),get(r'Peak:\s+([-\d.]+) dBFS')

def check(path,count,width,require_subs,decode=False,*,height=None):
    if height is None:height=width*9//16
    with av.open(str(path)) as v:
        pic=v.streams.video[0]
        audio=v.streams.audio[0]
        if require_subs and not v.streams.subtitles:raise ValueError('No subtitles')
        if (pic.width,pic.height,pic.frames,pic.average_rate)!=(width,height,count,FPS):
            raise ValueError('Picture size, duration or rate differs from edit')
        if audio.rate!=RATE or audio.channels!=2:raise ValueError('Bad audio layout')
        drift=abs(float(audio.duration*audio.time_base)-count/FPS)
        if drift>1/FPS:raise ValueError(f'A/V drift {drift:.4f}s')
        engine=None
        if decode:
            from .accelerate import hardware
            engine='vaapi' if hardware(path,count) else 'cpu'
        if engine=='cpu':
            pic.thread_count=1
            i=0
            for f in v.decode(video=0):
                if f.pts*f.time_base*FPS!=i:raise ValueError(f'Discontinuity at {i}')
                i+=1
            if i!=count:raise ValueError(f'Decoded only {i} frames')
    loud,peak=levels(path)
    mono,_=levels(path,True)
    if peak>-.8 or abs(loud-mono)>6:raise ValueError(f'Check peak {peak} and mono fold-down {mono}')
    return dict(frames=count,fps=FPS,width=width,height=height,seconds=count/FPS,drift=round(drift,5),
                integrated=loud,peak=peak,mono_lufs=mono,decoded=decode,decoder=engine)

def deliver(folder,picture,dest,count,w,stems=False,*,height=None):
    dest.parent.mkdir(parents=True,exist_ok=True)
    mixpath=picture.parent/'mix.wav'
    mix(folder,mixpath,count/FPS,stems)
    srt=folder/'voice'/'captions.srt'
    return master(mixpath,srt,picture,dest,count,w,height=height)

def master(mixpath,srt,picture,dest,count,w,*,height=None):
    subs=['-i',srt] if srt.exists() else []
    tracks=['-map','2:s','-c:s','mov_text','-disposition:s:0','0','-metadata:s:s:0','language=eng'] if subs else []
    gain=min(8,-15.6-levels(mixpath)[0])
    proc=f'highpass=f=38,volume={gain:.2f}dB,alimiter=limit=0.72:level=0:attack=3:release=80'
    tmp=dest.with_suffix('.part.mp4')
    ff('-i',picture,'-i',mixpath,*subs,'-map','0:v','-map','1:a',*tracks,
       '-c:v','copy','-af',proc,'-c:a','aac','-b:a','224k','-movflags','+faststart',tmp)
    report=check(tmp,count,w,bool(subs),height=height)
    tmp.replace(dest)
    if subs:shutil.copyfile(srt,dest.with_suffix('.srt'))
    return report

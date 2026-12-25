"""Dry dialogue plus three sample-accurate buses. All times in seconds."""
from functools import lru_cache
from pathlib import Path
import numpy as np
import soundfile as sf
from .core import load,ASSETS,RATE

def frames(t):return round(t*RATE)
def level(db):return 10**(db/20)

@lru_cache(maxsize=12)
def read(p):
    x,r=sf.read(p,always_2d=True,dtype='float32')
    if r!=RATE or x.shape[1] not in (1,2):
        raise ValueError(f'Use 48 kHz stereo or mono WAV for {p}')
    return x

def insert(bus,data,start):
    i=max(0,-start)
    out=max(0,start)
    n=min(len(bus)-out,len(data)-i)
    if n>0:bus[out:out+n]+=data[i:i+n]

def shape(x,fade):
    for y,d in zip((x,x[::-1]),fade):
        n=min(frames(d),len(x))
        if n:y[:n]*=np.linspace(0,1,n,dtype='float32')[:,None]

def record(bus,source,at,db,trim=None,sync=None,rate=1,pan=0,fade=(.006,.018),soft=1,echo=0,
           pan_to=None,pan_curve='ease_in_out',fx=None):
    """Keep the transient on the named frame after trimming and rate changes."""
    start,end=trim or (0,len(source)/RATE)
    if sync is None:sync=start
    if not (0<=start<=sync<end<=len(source)/RATE+.0001 and rate>0 and abs(pan)<=1
            and (pan_to is None or abs(pan_to)<=1)):
        raise ValueError(f'Check timing or pan at {at}')
    x=source[frames(start):frames(end)].copy()
    if rate!=1:
        ids=np.arange(0,len(x)-1,rate)
        x=np.stack([np.interp(ids,np.arange(len(x)),ch) for ch in x.T],axis=1).astype('f')
    if x.shape[1]==1:x=np.repeat(x,2,axis=1)
    if soft>1:
        for ch in x.T:ch[:]=np.convolve(ch,np.ones(soft)/soft,'same')
    if fx:
        from .edit import apply_fx_chain
        x=apply_fx_chain(x,fx,sr=RATE)
    shape(x,fade)
    peak=np.abs(x).max()
    if peak<.0001:raise ValueError(f'Silent take at {at}')
    x*=level(db)/peak
    if pan_to is not None:
        from .edit import pan_envelope
        x=pan_envelope(x,pan,pan_to,curve=pan_curve)
    else:
        x*=np.sqrt([1-max(pan,0),1+min(0,pan)])
    offset=frames(at-(sync-start)/rate)
    insert(bus,x,offset)
    if echo:
        for delay,gain in ((.046,.68),(.109,.38),(.168,.21),(.29,.10)):
            insert(bus,x[:,::-1]*(gain*echo),offset+frames(delay))

def mix(folder,dest,seconds,stems=False):
    read.cache_clear()
    cfg=load(folder/'mix.json')
    tracks={n:np.zeros((frames(seconds),2),dtype='f') for n in ['voice','air','fx','score']}
    vfx=cfg.get('voice_fx')
    seg_fx={}
    if isinstance(vfx,list):
        for item in vfx:
            if isinstance(item,dict) and 'index' in item:
                seg_fx[int(item['index'])]=item.get('fx')
    if cfg.get('narration'):
        voice=read(folder/'voice/voice.wav')
        if 'continuous_gain' in cfg:
            # Exact sample boundaries and a common level across a continuous performance.
            if cfg['narration']!=[[0,len(voice)/RATE,0]] or len(voice)>len(tracks['voice']):
                raise ValueError('Use a single aligned WAV with continuous_gain')
            gain=cfg['continuous_gain']
            if not np.isfinite(gain) or gain<=0:raise ValueError('Invalid voice gain')
            tracks['voice'][:len(voice)]=voice*gain
        for idx,(lo,hi,at) in enumerate([] if 'continuous_gain' in cfg else cfg['narration']):
            if at<0 or at+hi-lo>seconds+.001:raise ValueError('Clipped voice region')
            record(tracks['voice'],voice,at,-4,trim=(lo,hi),fade=(.008,.01),fx=seg_fx.get(idx))
        if isinstance(vfx,(str,dict)):
            from .edit import apply_fx_chain
            tracks['voice']=apply_fx_chain(tracks['voice'],vfx,sr=RATE)
    for event in cfg['events']:
        e=event.copy()
        name=e.pop('file')+'.wav'
        path=folder/'foley'/name
        if not path.exists():path=ASSETS/'foley'/name
        record(tracks[e.pop('bus','fx')],read(path),**e)
    # Smooth dialogue-driven ducking. Leave the signal gap open.
    voice=tracks['voice']
    duck_cfg=cfg.get('duck')
    if isinstance(duck_cfg,dict):
        from .edit import sidechain_duck
        depths=duck_cfg.get('depths',{'air':.39,'score':.49,'fx':.23})
        att=float(duck_cfg.get('attack_ms',18.0))
        rel=float(duck_cfg.get('release_ms',380.0))
        thr=float(duck_cfg.get('threshold',0.03))
        for name,depth in depths.items():
            if name in tracks and depth:
                tracks[name]=sidechain_duck(tracks[name],voice,depth=depth,attack_ms=att,release_ms=rel,threshold=thr)
    else:
        t=np.arange(0,len(voice),480)
        peaks=np.maximum.reduceat(np.abs(voice[:,0]),t)
        mask=np.convolve(np.minimum(peaks*14,1),np.hanning(31)/15,'same')
        if len(mask)>len(t):mask=mask[(len(mask)-len(t))//2:][:len(t)]
        env=np.interp(np.arange(len(voice)),t,mask).astype('f')[:,None]
        for name,depth in [('air',.39),('score',.49),('fx',.23)]:
            tracks[name]*=1-env*depth
    if cfg.get('swells'):
        from .edit import sidechain_swell
        tracks['score']=sidechain_swell(tracks['score'],cfg['swells'])
    for name,x in tracks.items():
        if name!='voice' or 'continuous_gain' not in cfg:shape(x,(.018,.13))
        if stems:sf.write(dest.parent/(name+'.wav'),x,RATE,subtype='PCM_24')
    sf.write(dest,sum(tracks.values()),RATE,subtype='FLOAT')
    read.cache_clear()

"""Local-only scene runner. The supplied film.py is executable Python."""
import inspect, importlib.util, sys, time, linecache
from pathlib import Path
import skia as sk
from .core import FPS,ROOT,ASSETS,digest,checksum
from .draw import Stage
from .reel import render_reel
from . import press

def episode(folder):
    spec=importlib.util.spec_from_file_location('episode',folder/'film.py')
    mod=importlib.util.module_from_spec(spec)
    sys.modules['episode']=mod
    press.ASSETS=folder
    press.plate.cache_clear()
    # A quick edit can keep both the file size and the bytecode timestamp.
    linecache.clearcache()
    exec(compile((folder/'film.py').read_bytes(),mod.__file__,'exec'),mod.__dict__)
    return mod

def timeline(m):
    shots=[]
    last=0
    for kind,a,b,assets in m.SHOTS:
        if a!=last or b<=a or type(b)!=int:raise ValueError(f'Check edit at frame {a}')
        shots.append(dict(kind=kind,start=a,frames=b-a,art=assets))
        last=b
    if not shots:raise ValueError('No shots')
    return shots

def board(m,path,w=544):
    sheet=Stage(w*3,w*9//16*((len(m.MOMENTS)+2)//3))
    sheet.pix[:]=[18,18,18,255]
    d=Stage(w,w*9//16)
    shots=timeline(m)
    for j,t in enumerate(m.MOMENTS):
        n=round(t*FPS)
        s=next(s for s in shots if s['start']<=n<s['start']+s['frames'])
        m.draw(d,None,s,n-s['start'])
        x=j%3*d.w;y=j//3*d.h
        sheet.pix[y:y+d.h,x:x+d.w]=d.pix
    sheet.surface.makeImageSnapshot().save(str(path),sk.kJPEG,94)
    print(path,flush=True)

def render(m,folder,dest,w,reuse_only=False):
    shots=timeline(m)
    # A changed source clip invalidates just its consumers. A code change is shared
    # unless the episode identifies its independent camera dependencies.
    deps=getattr(m,'CAMERAS',None)
    if deps:
        from .reel import camera_keys
        functions=list(dict.fromkeys(f for group in deps.values() for f in group))
        codes=dict(zip(functions,camera_keys(m,functions)))
    folder_hash={}
    def inputs(s):
        for name in s['art']:
            if name not in folder_hash:
                folder_hash[name]=checksum(folder/'plates'/f'{name}.png')
        art=[folder_hash[n] for n in s['art']]
        return [art,[codes[f] for f in deps[s['kind']]] if deps else checksum(folder/'film.py')]
    shared=[ROOT/'scripts/rt'/n for n in ['core.py','press.py','picture.py']]
    shared += [ROOT/'references/style.json']
    # Only compositions importing the extended library depend on its implementation.
    text=(folder/'film.py').read_text(encoding='utf8')
    if 'motion' in text:shared.append(ROOT/'scripts/rt/motion.py')
    if 'printshop' in text:
        shared.append(ROOT/'scripts/rt/printshop.py')
    shared.extend(folder/x for x in getattr(m,'SHARED_INPUTS',[]))
    t=time.monotonic()
    rendered=render_reel(dest,shots,m.draw,lambda w,h:None,width=w,height=w*9//16,shared=shared,inputs=inputs,reuse_only=reuse_only)
    return dict(picture_seconds=round(time.monotonic()-t,2),rebuilt=rendered,shots=len(shots),frames=sum(s['frames'] for s in shots))

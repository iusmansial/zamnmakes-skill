"""Local-only scene runner. The supplied film.py is executable Python."""
import inspect, importlib.util, sys, time, linecache
from pathlib import Path
import skia as sk
from .core import FPS,ROOT,ASSETS,digest,checksum
from .draw import Stage
from .reel import render_reel
from . import press

def portrait(mod):
    return getattr(mod, 'ASPECT_RATIO', '16:9') == '9:16'


def frame_height(mod, width):
    return width * 16 // 9 if portrait(mod) else width * 9 // 16


def episode(folder):
    spec=importlib.util.spec_from_file_location('episode',folder/'film.py')
    mod=importlib.util.module_from_spec(spec)
    sys.modules['episode']=mod
    press.ASSETS=folder
    press.plate.cache_clear()
    # A quick edit can keep both the file size and the bytecode timestamp.
    linecache.clearcache()
    exec(compile((folder/'film.py').read_bytes(),mod.__file__,'exec'),mod.__dict__)
    # A hand-written vertical film has no compiled motion policy. Apply the
    # same default to its draw callback for boards, QA, previews and exports.
    if portrait(mod) and getattr(mod, 'MOTION', 'smooth') == 'smooth':
        from .grade import smooth_draw
        mod.draw = smooth_draw(mod.draw)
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

def board(m,path,w=544,*,cols=None,guides=False,labels=False,shots_filter=None,times=None):
    shots=timeline(m)
    total=sum(s['frames'] for s in shots)
    if times is not None:
        moments=[float(t) for t in times]
    elif shots_filter:
        wanted=set(shots_filter.split(',') if isinstance(shots_filter,str) else shots_filter)
        wanted={k.strip() for k in wanted if k.strip()}
        matched=[s for s in shots if s['kind'] in wanted]
        if not matched:raise ValueError(f'No matching shots for {sorted(wanted)}')
        moments=[]
        for s in matched:
            span=max(1,s['frames']-1)
            for frac in (0.15,0.50,0.85):
                moments.append(round((s['start']+round(span*frac))/FPS,3))
    else:
        moments=list(m.MOMENTS)
    if not moments:raise ValueError('MOMENTS is empty')
    cols=int(cols) if cols else (len(moments) if len(moments)<3 else (4 if len(moments)>18 else 3))
    rows=(len(moments)+cols-1)//cols
    w=int(w)
    h=frame_height(m,w)
    sheet=Stage(w*cols,h*rows)
    sheet.pix[:]=[18,18,18,255]
    d=Stage(w,h)
    if guides:from .diorama import draw_safe_guides
    for j,t in enumerate(moments):
        n=round(float(t)*FPS)
        if not (0<=n<total):
            raise ValueError(f'MOMENTS[{j}]={t}s (frame {n}) outside 0..{total-1}')
        s=next(s for s in shots if s['start']<=n<s['start']+s['frames'])
        m.draw(d,None,s,n-s['start'])
        if guides:draw_safe_guides(d)
        if labels:
            span=690 if portrait(m) else 340
            d.rect(14,14,span,42,'0B0B0F',r=4,a=.72)
            d.text(f'{j+1:02d} · {s["kind"]} · {n/FPS:.2f}s',26,35,20,'F5F1E9',700,align='left',limit=span-24)
        x=j%cols*d.w;y=j//cols*d.h
        sheet.pix[y:y+d.h,x:x+d.w]=d.pix
    sheet.surface.makeImageSnapshot().save(str(path),sk.kJPEG,94)
    print(path,flush=True)

def render(m,folder,dest,w,reuse_only=False):
    from .pipeline import union_transition_deps
    shots,deps,_=union_transition_deps(m,folder)
    # A changed source clip invalidates just its consumers. A code change is shared
    # unless the episode identifies its independent camera dependencies.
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
    # Only compositions importing extended v4/v5/v6 libraries depend on their implementation.
    text=(folder/'film.py').read_text(encoding='utf8')
    for mod_name in ('motion','printshop','diorama','cinema','type','pipeline','isolate','align','grade','vfx','edit','composer','storyboard'):
        if mod_name in text:
            p=ROOT/'scripts/rt'/(mod_name+'.py')
            if p.is_file():shared.append(p)
    shared.extend(folder/x for x in getattr(m,'SHARED_INPUTS',[]))
    shared.extend(folder/x for x in getattr(getattr(m,'_custom',None),'SHARED_INPUTS',[]))
    t=time.monotonic()
    rendered=render_reel(dest,shots,m.draw,lambda w,h:None,width=w,height=frame_height(m,w),shared=shared,inputs=inputs,reuse_only=reuse_only)
    return dict(picture_seconds=round(time.monotonic()-t,2),rebuilt=rendered,shots=len(shots),frames=sum(s['frames'] for s in shots))

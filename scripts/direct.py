"""Portable entry point. Run 'uv run --frozen python scripts/direct.py --help' from the skill directory."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import sys,argparse,json,shutil,subprocess
from pathlib import Path
from rt.core import ROOT,ASSETS,checksum
from rt.ledger import context,record

def main():
    p=argparse.ArgumentParser(description='Red Thread • paints the plate sequence and mixes a local soundtrack.')
    cmd=p.add_subparsers(dest='op',required=True)
    cmd.add_parser('brief')
    cmd.add_parser('doctor')
    light=cmd.add_parser('watch')
    light.add_argument('movie',type=Path)
    light.add_argument('--out',type=Path)
    light.add_argument('--compact',action='store_true',help='Use the smaller CPU review encode')
    note=cmd.add_parser('remember')
    note.add_argument('key')
    note.add_argument('decision')
    note.add_argument('--why',required=True)
    mode=note.add_mutually_exclusive_group()
    mode.add_argument('--approved',action='store_true')
    mode.add_argument('--state',choices=['trial','approved','rejected','success'])
    note.add_argument('--source')
    assemble=cmd.add_parser('assemble')
    assemble.add_argument('projects',nargs='+',type=Path)
    assemble.add_argument('--out',type=Path,required=True)
    assemble.add_argument('--repeats',action='store_true')
    from rt.chapters import assemble as join_chapters
    assemble.set_defaults(dispatch=join_chapters)
    new=cmd.add_parser('new')
    new.add_argument('folder',type=Path)
    new.add_argument('--from',dest='template',choices=['starter','reply','downline','tide'],default='starter')
    for op in ('board','draft','render','mix','verify'):
        q=cmd.add_parser(op)
        q.add_argument('--project',type=Path,default=ASSETS)
        q.add_argument('--out',type=Path)
        if op in ('render','mix','draft'):q.add_argument('--stems',action='store_true')
    from rt import plan
    plan.cmdline(cmd)
    from rt import queue
    queue.cmdline(cmd)
    args=p.parse_args()
    if hasattr(args,'dispatch'):return args.dispatch(args)
    if args.op=='doctor':
        from rt.accelerate import doctor
        print(json.dumps(doctor(),indent=2))
        return
    if args.op=='watch':
        from rt.accelerate import light
        if args.compact:os.environ['RT_GPU']='0'
        name='compact.mp4' if args.compact else 'watch.mp4'
        print(json.dumps(light(args.movie,args.out or args.movie.with_name(name)),indent=2))
        return
    if args.op=='remember':
        record(args.key,args.decision,args.why,args.approved,state=args.state,source=args.source)
    if args.op in ('brief','remember'):
        print(json.dumps(context(),ensure_ascii=False,indent=2))
        return
    if args.op=='new':
        out=args.folder.resolve()
        out.mkdir(exist_ok=False,parents=True)
        for n in ('plates','voice','foley'): (out/n).mkdir()
        src=ASSETS if args.template=='reply' else ASSETS/args.template
        for name in ('film.py','mix.json','story.md'):
            shutil.copyfile(src/name,out/name)
        if (src/'art-prompts.json').exists():
            shutil.copyfile(src/'art-prompts.json',out/'art-prompts.json')
        if args.template in ('reply','tide'):
            for sub in ('plates','voice'):
                shutil.copytree(src/sub,out/sub,dirs_exist_ok=True)
        elif args.template=='downline':
            for name in ('eye.png','roofs.png'):
                shutil.copyfile(ASSETS/'plates'/name,out/'plates'/name)
        (out/'direction.json').write_text(json.dumps(context(),indent=2,ensure_ascii=False),encoding='utf8')
        print(out)
        return
    from rt.picture import episode,board,timeline,render
    from rt.delivery import deliver,check
    folder=args.project.resolve()
    out=(args.out or (ROOT/'build' if folder==ASSETS else folder/'build')).resolve()
    out.mkdir(exist_ok=True,parents=True)
    m=episode(folder)
    if args.op=='board':
        board(m,out/'board.jpg')
        return
    w=640 if args.op=='draft' else 1920
    # Keep draft buses away from a verified master. Retain the same review file path.
    isolated=w==640 and (out/'film.mp4').exists()
    location=out/'draft-bus' if isolated else out
    location.mkdir(exist_ok=True)
    path=location/('preview.mp4' if w==640 else 'picture.mp4')
    movie=location/('draft.mp4' if w==640 else 'film.mp4')
    n=sum(s['frames'] for s in timeline(m))
    report={}
    if args.op=='verify':
        report=check(movie,n,w,(folder/'voice/captions.srt').exists(),True)
    else:
        if args.op=='mix' and not path.exists():raise SystemExit('Render picture first.')
        report=render(m,folder,path,w,reuse_only=(args.op=='mix'))
        from rt.receipts import reuse
        report.update(reuse(folder,path,movie,args.stems,lambda:deliver(folder,path,movie,n,w,args.stems)))
    if isolated:
        # A hard link is safe because delivery publishes through atomic replacement.
        from tempfile import TemporaryDirectory
        with TemporaryDirectory(dir=out) as tmp:
            target=out/'draft.mp4'
            link=Path(tmp)/target.name
            try:link.hardlink_to(movie)
            except OSError:shutil.copyfile(movie,link)
            link.replace(target)
            subs=movie.with_suffix('.srt')
            if subs.exists():shutil.copyfile(subs,target.with_suffix('.srt'))
            else:target.with_suffix('.srt').unlink(missing_ok=True)
            movie=target
    report['file']=movie.name
    report['style']=context()['look']
    report['revision']=context()['revision']
    report['sha256']=checksum(movie)
    data=json.dumps(report,indent=2)
    (out/(args.op+'.json')).write_text(data+'\n',encoding='utf-8')
    print(data)
    print(movie)
if __name__=='__main__':
    try:main()
    except subprocess.CalledProcessError as err:
        raise SystemExit(err.stderr or str(err))

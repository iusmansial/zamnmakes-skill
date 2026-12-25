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
    note=cmd.add_parser('remember')
    note.add_argument('key')
    note.add_argument('decision')
    note.add_argument('--why',required=True)
    note.add_argument('--approved',action='store_true')
    new=cmd.add_parser('new')
    new.add_argument('folder',type=Path)
    new.add_argument('--from',dest='template',choices=['starter','reply','downline'],default='starter')
    for op in ('board','draft','render','mix','verify'):
        q=cmd.add_parser(op)
        q.add_argument('--project',type=Path,default=ASSETS)
        q.add_argument('--out',type=Path)
        if op in ('render','mix','draft'):q.add_argument('--stems',action='store_true')
    args=p.parse_args()
    if args.op=='remember':
        record(args.key,args.decision,args.why,args.approved)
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
        if args.template=='reply':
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
    path=out/('preview.mp4' if w==640 else 'picture.mp4')
    movie=out/('draft.mp4' if w==640 else 'film.mp4')
    n=sum(s['frames'] for s in timeline(m))
    report={}
    if args.op=='verify':
        report=check(movie,n,w,(folder/'voice/captions.srt').exists(),True)
    else:
        if args.op=='mix' and not path.exists():raise SystemExit('Render picture first.')
        report=render(m,folder,path,w,reuse_only=(args.op=='mix'))
        report.update(deliver(folder,path,movie,n,w,args.stems))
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

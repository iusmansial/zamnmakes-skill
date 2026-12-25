"""Shared decisions. Trials are inert. Record explicit rejections and references."""
import json,os
from pathlib import Path
from .core import ROOT,STYLE
from .printshop import PALETTES

FILE=ROOT/'references/decisions.jsonl'
def entries(path=FILE):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]

def context(path=FILE):
    items=entries(path)
    active={};avoid={};wins={}
    for item in items:
        key=item['key']
        if item['state']=='trial':continue
        if item['state']=='success':
            wins[key]=item['decision']
            continue
        if item['state']=='rejected':
            avoid[key]=item['decision']
            if active.get(key)==item['decision']:active.pop(key)
        elif item['state']=='approved':
            active[key]=item['decision']
            if avoid.get(key)==item['decision']:avoid.pop(key)
    return dict(look=STYLE['name'],version=STYLE.get('version','5.0.0'),revision=len(items),active=active,
                palettes=list(PALETTES),classic=STYLE['palette'],
                avoid=avoid,examples=dict(list(wins.items())[-5:]))

def record(key,text,reason,approved=False,path=FILE,state=None,source=None):
    if not all(v.strip() for v in (key,text,reason)):raise ValueError('Add a key, decision and reason')
    if len(key)>80 or len(text)>400 or len(reason)>500:raise ValueError('Keep the decision short')
    state=state or ('approved' if approved else 'trial')
    if state not in ('trial','approved','rejected','success'):raise ValueError('Unknown state')
    line=dict(key=key,state=state,decision=text,reason=reason)
    if source:line['source']=source
    rows=entries(path)
    if rows and rows[-1]==line:return
    with path.open('a',encoding='utf-8') as file:
        file.write(json.dumps(line,ensure_ascii=False)+'\n')

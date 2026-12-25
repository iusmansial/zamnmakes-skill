"""The latest confirmed value for each preference is the active one."""
import json,os
from pathlib import Path
from .core import ROOT,STYLE

FILE=ROOT/'references/decisions.jsonl'
def entries(path=FILE):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]

def context(path=FILE):
    items=entries(path)
    active={}
    for item in items:
        if item['state']=='approved':active[item['key']]=item['decision']
    return {'look':STYLE['name'],'revision':len(items),'active':active,'master':STYLE['palette']}

def record(key,text,reason,approved=False,path=FILE):
    if not all(v.strip() for v in (key,text,reason)):raise ValueError('Add a key, decision and reason')
    if len(text)>400 or len(reason)>500:raise ValueError('Keep the decision short')
    line=dict(key=key,state='approved' if approved else 'trial',decision=text,reason=reason)
    rows=entries(path)
    if rows and rows[-1]==line:return
    with path.open('a',encoding='utf-8') as file:
        file.write(json.dumps(line,ensure_ascii=False)+'\n')

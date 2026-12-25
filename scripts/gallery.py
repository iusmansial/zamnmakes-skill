"""Render small, deterministic contact strips with the same functions used for the master."""
from rt import motion as fx
from rt.core import ASSETS
from rt.draw import Stage
from rt.press import cut, INK, IVORY, RED, thread
import json,skia as sk
from rt import printshop, vignettes
from rt.draw import grad
BANK = {**printshop.BANK, 'illustration':vignettes.NAMES, **fx.BANK}

def colour_sample(d,kind,name,q):
    ink,paper,signal,teal,gold,shadow=printshop.palette('lagoon')
    def whale():
        cut(d,ASSETS/'tide/plates/whale.png',810,490,1190,shadow=12)
    def sea():
        d.rect(0,0,1600,900,grad(300,0,950,930,teal,shadow,ink))
        d.dot(1060,332,290,gold)
        if kind=='action':
            with printshop.action(d,name,q):whale()
        else:whale()
    if kind=='transition':
        d.rect(0,0,1600,900,signal)
        d.dot(1060,333,315,paper)
        cut(d,ASSETS/'tide/plates/mesa.png',800,694,1680)
        printshop.transition(d,name,q,sea,edge=paper)
    else:
        sea()
        if kind=='effect':printshop.effect(d,name,q)


def paint(d,kind,name,q):
    if kind=='illustration':
        d.rect(0,0,1600,900,'FEEFCF')
        vignettes.draw(d,name,q,size=1.43)
        return
    if kind in printshop.BANK:
        return colour_sample(d,kind,name,q)
    d.rect(0,0,1600,900,IVORY)
    def composition():
        d.rect(-600,-600,2800,2100,IVORY)
        d.dot(970,380,320,RED)
        cut(d,'roofs',800,624,1850,alpha=.7,tint=INK)
        d.path([(-650,620),(2400,781),(2400,1400),(-650,1400)],INK)
        d.line(-100,317,1835,53,INK,5)
        def figure():cut(d,'witness',721,463,553,shadow=12)
        if kind=='actor':
            with fx.actor(d,name,q,(721,724)):figure()
        else:figure()
        thread(d,(730,425),(1710,312),1,126,8)
    if kind=='move':
        with fx.move(d,name,q):composition()
    elif kind=='reveal':
        d.rect(0,0,1600,900,INK)
        d.dot(774,435,226,RED)
        fx.reveal(d,name,q,composition)
    elif kind=='headline':fx.headline(d,name,q,'LAST SIGNAL',size=179)
    elif kind=='diagram':fx.diagram(d,name,q)
    else:
        composition()
        if kind=='atmosphere':fx.atmosphere(d,name,q)

def build(only_new=False):
    dest=ASSETS/'motion';dest.mkdir(exist_ok=True)
    w,h=224,126
    d=Stage(w,h)
    strip=Stage(w*4,h*3)
    for kind,variants in BANK.items():
        if only_new and kind in fx.BANK:continue
        for name in variants:
            for i in range(12):
                paint(d,kind,name,i/11)
                x=i%4*w;y=i//4*h
                strip.pix[y:y+h,x:x+w]=d.pix
            sk.Image.fromarray(strip.pix,colorType=sk.kBGRA_8888_ColorType).save(str(dest/(kind+'-'+name+'.jpg')),sk.kJPEG,83)
        print(kind,len(variants),flush=True)
    (dest/'index.js').write_text('const BANK='+json.dumps({k:list(v) for k,v in BANK.items()})+';\n')
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--colour-only',action='store_true')
    build(parser.parse_args().colour_only)

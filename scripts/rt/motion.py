"""Physical print moves. q is local progress [0,1]. No frame history, RNG or I/O."""
from math import sin, cos, pi, exp, hypot
from .press import INK, IVORY, RED, camera, ramp, thread, circle, beam, motes
from .draw import clamp, ease
import skia as sk

def family(names, variants):
    return {f'{n}-{v}': (n,i) for n in names.split() for i,v in enumerate(variants.split())}

BANK = {
    'move':family('push pull track crane drift arc punch reveal shoulder settle','near far reverse'),
    'reveal':family('tear shutter iris wedges slats split stairs dots fold comb','east south west north'),
    'atmosphere':family('dust rain light leak shadow snow glints smoke speed rays','low red ivory'),
    'actor':family('step lean nod recoil rise','soft firm left right late'),
    'diagram':family('line bars nodes dial pulse orbit mesh chain gear rings','plain reverse print night'),
    'headline':family('stamp type rule slide cut','bold offset red drop quiet')
}

def move(d,name,q,focus=(800,450),depth=1):
    mode,i=BANK['move'][name]
    u=ease(q if i!=2 else 1-q)
    a=sin(pi*u)
    x,y,z,r={
        'push':(0,0,.24*u,0), 'pull':(0,0,.42*(1-u),-2*(1-u)),
        'track':(220*(.5-u),0,.2,0), 'crane':(0,150*(u-.5),.22,-.8*a),
        'drift':(-130*u,42*u,.24*u,1.1*u), 'arc':(110*a,-53*a,.26,3*(u-.5)),
        'punch':(0,0,.29*ramp(u,.21,.38)-.07*ramp(u,.4,.9),-1.2*a),
        'reveal':(225*(1-u),-100*(1-u),.6*(1-u),4*(1-u)),
        'shoulder':(10*sin(u*22),6*sin(u*17),.08+.04*u,.43*sin(u*26)),
        'settle':(-48*exp(-6*u)*sin(12*u),70*(1-u)**5,.26*(1-u)**3,-2*(1-u)**4)
    }[mode]
    k=depth*(.46 if i==1 else 1)
    return camera(d,*focus,1+z*k,r*k,x*k,y*k)

def actor(d,name,q,pivot=(800,725)):
    mode,i=BANK['actor'][name]
    u=ramp(q,.32 if i==4 else 0,.97 if i==4 else .72)
    k=[.55,1.3,-1,1,.83][i]
    a=sin(pi*u)
    x,y,r={
        'step':(280*(u-1),-24*abs(sin(3*pi*u)),2.4*sin(4*pi*u)),
        'lean':(0,0,9*u-2*sin(pi*u)), 'nod':(0,14*a,10*a-2*sin(2*pi*u)),
        'recoil':(-55*a,8*sin(3*pi*u),-12*a+4*sin(2*pi*u)),
        'rise':(0,285*(1-u)-24*sin(pi*u),6*(1-u))
    }[mode]
    return camera(d,*pivot,1,r*k,x*k,y*abs(k))

def reveal(d,name,q,draw):
    """Clip incoming art over already painted outgoing art. Avoid offscreen buffers."""
    if q<=0:return
    if q>=1:return draw()
    mode,i=BANK['reveal'][name]
    w,h=(900,1600) if i%2 else (1600,900)
    p=sk.Path()
    s=ease(q)
    def box(x,y,b,l):
        if b>0 and l>0:p.addRect(sk.Rect.MakeXYWH(x,y,b,l))
    if mode in ('tear','fold'):
        x=(w+240)*s-120
        p.moveTo(-130,0)
        for j in range(61):
            p.lineTo(x+(75*sin(27*j)+32*cos(j*9) if mode=='tear' else 116-j*3.8),h*j/60)
        p.lineTo(-130,h);p.close()
    if mode=='iris':p.addCircle(w*.31,h*.5,hypot(w*.69,h*.5)*s)
    if mode=='split':box(w*.32*(1-s),0,w*s,h)
    if mode=='wedges':
        for j in range(9):
            p.moveTo(.35*w,h/2)
            for a in [j,j+s]:p.lineTo(.35*w+2600*cos(a*2*pi/9),h/2+2600*sin(a*2*pi/9))
            p.close()
    for j in range(12):
        y=j*h/12
        if mode=='slats':box(0,y,w,h/12*clamp(s*1.33-j*.03)+.2)
        if mode=='shutter':box(j*w/12,0,w/12*clamp(s*1.22-j*.02)+.2,h)
        if mode=='stairs':box(0,y,w*clamp(s*1.44-j*.04),h/12+.3)
        if mode=='comb':
            length=w*clamp(s*1.44-j*.04)
            box(0 if j%2 else w-length,y,length,h/12+.3)
        if mode=='dots':
            for k in range(12):
                p.addCircle((k+.5)*w/12,y+h/24,hypot(w,h)/23*clamp(s*1.55-k*.05))
    m=sk.Matrix()
    m.setRotate(90*i)
    m.postTranslate([0,1600,1600,0][i],[0,0,900,900][i])
    p.transform(m)
    d.c.save()
    try:
        d.c.clipPath(p,True)
        draw()
    finally:d.c.restore()

def atmosphere(d,name,q):
    mode,i=BANK['atmosphere'][name]
    c=[INK,RED,IVORY][i]
    t=clamp(q)
    if mode=='dust':return motes(d,t*5,37,c,.36)
    if mode=='leak':return d.glow(250+1350*t,90,870,c,.35)
    if mode in ('light','shadow','rays'):
        for j in range({'light':1,'shadow':6,'rays':19}[mode]):
            x=1320-1400*t+j*246
            if mode=='light':beam(d,(x,0),(x+450,970),250,.85,t)
            if mode=='rays':d.line(260,910,x-1300,-10,c,28,.11)
            if mode=='shadow':d.path([(x,0),(x+160,0),(x-190,900),(x-350,900)],c,a=.18)
        if mode=='light':d.glow(x,0,500,c,.32)
        return
    for j in range(9 if mode=='smoke' else 52):
        x=(j*397+63*t)%1700-50
        y=(j*257+t*(1740 if mode=='rain' else 270))%1020-60
        if mode=='rain':d.line((x-370*t)%1700-50,y,(x-370*t)%1700-50-18,y+82,c,2,.35)
        if mode=='snow':d.dot(x+sin(j+6*t)*18,y,2+j%6,c,.48)
        if mode=='glints':d.dot(x,y,6*max(0,sin(j+11*t))**5,c,.72)
        if mode=='smoke':d.glow(x,910-y/2-200*t,390,c,.12)
        if mode=='speed':
            x=(j*331+2700*t)%2100-320
            d.line(x,y,x+40+39*(j%9),y,c,2+j%4,.21)

def diagram(d,name,q,values=(.25,.62,.47,.9),center=(800,450),size=1):
    """Values are normalized. Abstract motifs use the final value for amplitude."""
    mode,i=BANK['diagram'][name]
    if len(values)<2 or any(not 0<=v<=1 for v in values):raise ValueError('Need at least two values in [0,1]')
    u=ease(q)
    c,b=[(RED,INK),(RED,INK),(INK,RED),(IVORY,RED)][i]
    with d.group(*center,size):
        if i==1:d.c.scale(-1,1)
        if i==3:d.rect(-594,-330,1188,660,INK)
        if i==2:d.dot(0,0,325,IVORY)
        n=len(values)
        for j,v in enumerate(values):
            t=clamp(u*n-j)
            x=-474+948*j/(n-1)
            y=250-500*v
            if mode=='bars':
                d.rect(x-315/n,250-v*500*t,630/n,v*500*t,b if j<n-1 else c)
                d.line(-550,250,550,250,b,3)
            if mode in ('nodes','chain','line'):
                if mode=='chain':y=0
                if j:
                    if mode=='nodes':thread(d,prev,(x,y),t,58,6)
                    else:d.line(*prev,prev[0]+(x-prev[0])*t,prev[1]+(y-prev[1])*t,b,8)
                d.dot(x,y,(25 if mode=='line' else 35+v*50)*t,c)
                if mode=='chain':d.dot(x,y,19*t,IVORY)
                prev=x,y
        r=values[-1]*u
        if mode=='dial':
            d.dot(0,0,250,b,edge=6)
            for j in range(41):
                with d.group(angle=j*7-140):d.rect(-3,-240,6,29 if j%5==0 else 14,b)
            with d.group(angle=280*r-140):d.line(0,0,0,-205,c,13)
            d.dot(0,0,29,c)
        if mode=='rings':
            for j,v in enumerate(values):circle(d,0,0,280*(j+1)/n,v*u,c if j%2 else b)
        if mode=='orbit':
            d.dot(0,0,74,c)
            for j in range(3):
                a=(j+1)*r*4+j*2
                radius=140+j*70
                d.dot(0,0,radius,b,edge=3)
                d.dot(radius*cos(a),radius*sin(a),19+j*5,b)
        if mode=='mesh':
            pts=[(x*160,y*180+48*sin(r*7+x+y)) for y in (-1,0,1) for x in range(-3,4)]
            for j,pt in enumerate(pts):
                if j>=7:d.line(*pts[j-7],*pt,b,3)
                if j%7:d.line(*pts[j-1],*pt,b,3)
                d.dot(*pt,15+9*sin(j+r*8),c)
        if mode=='pulse':
            d.line(-530,0,530,0,b,3)
            d.path([(x,220*sin(x*.027-9*r)*exp(-((x-720*u+360)/190)**2)) for x in range(-525,526,5)],c,10)
        if mode=='gear':
            for j in (0,1):
                with d.group(376*j-188,0,1,(1-2*j)*135*r+j*11.25):
                    col=(b,c)[j]
                    d.dot(0,0,145,col,edge=63)
                    d.dot(0,0,36,col)
                    for k in range(16):
                        with d.group(angle=k*22.5):
                            d.rect(-17,-202,34,35,col)
                            if k%4==0:d.rect(-13,-126,26,126,col)

def headline(d,name,q,text,at=(800,450),size=122,limit=1260):
    mode,i=BANK['headline'][name]
    u=ease(q)
    if u<=0:return
    col=RED if i==2 else INK
    x,y=at
    if i==1:x-=130*(1-u);y+=55
    if i==3:y-=200*(1-u)
    if mode=='slide':x-=700*(1-u)**2
    with d.group(x,y,1+.42*(1-u)**3 if mode=='stamp' else 1,-3*(1-u) if mode=='stamp' else 0):
        def line():
            d.text(text[:round(len(text)*u)] if mode=='type' else text,0,0,size,col,
                   500 if i==4 else 800,limit=limit,a=u if i==4 else min(1,5*u))
        if mode=='rule':d.rect(-limit*.45,size*.68,limit*.9*u,9,RED)
        if mode=='cut':
            d.clip(-limit/2,-size,limit*u,2*size)
            line()
        else:line()

def study(d,shot,q,*,role,label,move: str,reveal: str,atmosphere: str,actor: str,diagram: str):
    """An editable timing board. Diagrams here are symbols, never measured data."""
    from . import motion as fx
    from .press import cut
    x=1060 if role in ('plant','answer','witness','echo') else 530
    y=430
    d.rect(0,0,1600,900,RED if role=='turn' else INK)
    def scene():
        d.rect(0,0,1600,900,IVORY)
        with fx.move(d,move,q,(x,y),.42):
            d.dot(x,y,356,RED if role in ('turn','witness','answer') else IVORY)
            d.dot(x,y,354,INK,.52,2)
            d.line(-200,y+314,1900,y+314,INK,3)
        with fx.move(d,move,q,(x,y)):
            if shot['art']:
                with fx.actor(d,actor,q,(x,y+310)):
                    cut(d,shot['art'][0],x,y,742,shadow=15)
            else:fx.diagram(d,diagram,.42+.58*q,center=(x,y),size=.83)
            thread(d,(x,y),(1600-x,y+117),ramp(q,0,.33),58*(1-q))
        fx.atmosphere(d,atmosphere,q)
        at=(1600-x,y+117)
        d.rect(at[0]-293,at[1]-59,586,118,IVORY)
        headline(d,'cut-bold',ramp(q,0,.32),label,at,74,550)
        d.text(shot['kind'].upper()+'   /   '+role.upper(),74,78,27,INK,700,'left')
    fx.reveal(d,reveal,min(1,(q*(shot['frames']-1)+1)/min(10,shot['frames']*.25)),scene)

def moments(shots):
    """Give each shot one frame. Spend incomplete sheet rows on the longest actions."""
    samples=[[a,b,1] for _,a,b,_ in shots]
    for _ in range(-len(shots)%3):
        hold=max(samples,key=lambda s:(s[1]-s[0])/s[2])
        hold[2]+=1
    return [(a+round((b-a-1)*(i+.5)/n))/30 for a,b,n in samples for i in range(n)]

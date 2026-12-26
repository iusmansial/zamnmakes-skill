"""Multicolour print layers. All coordinates are logical pixels on a 1600 by 900 stage."""
from contextlib import contextmanager
from math import sin, cos, pi, exp, sqrt, floor
import skia as sk
from .draw import clamp, ease
from .press import camera

# Key, stock, signal, secondary ink, highlight, shadow.
PALETTES = {
    'lagoon': '112743 FEEFCF F85B47 10BEB9 FFD26D 164E77',
    'mesa': '341C3C FFE6B6 E94827 218F96 FFB734 944053',
    'orchard': '173E36 FEF0C5 EA493E 6BA451 FBB64B 215D4C',
    'violet': '21163D F5DBEB FF685B 7065CB F5D24C 423B84',
    'arctic': '102746 E2F2EC FF7044 46AFC4 F3BD56 33619C',
    'brass': '2D2924 F6E5BD C54024 3E7476 DE9F36 674140',
    'afterhours': '09172D FFF0D3 F84086 20D6B6 FFD660 393676',
    'clay': '321C23 FADEC4 BF4025 809050 E8A053 6A3045',
    'marine': '061633 EAF7E6 FF724F 14CFD3 FFE083 095693',
    'news': '121E30 F7EBCF ED432F 1475AC FFD553 253D5D',
    'carbon': '151414 F3E6CA ED3222 151414 F3E6CA 151414',
    'fig': '291C3B F5DBC3 BE365F 5B8F85 F5AB56 643562',
    'fern': '111512 F4EEDA 009663 63F5A8 FFD16C 14352A'
}

def palette(name):
    return PALETTES[name].split()

def blend(a, b, q):
    """Interpolate two inks in linear light."""
    def channel(i):
        x, y = (int(c[i:i+2], 16) for c in (a, b))
        return f'{round(sqrt(x*x+(y*y-x*x)*clamp(q))):02X}'
    return ''.join(channel(i) for i in (0, 2, 4))

TRANSITIONS = ('breaker','spill','bristles','checker','halftone','cloudbank','facets','turbine',
               'pages','pleats','ripples','starburst','shards','sunrise','aperture','rake',
               'vine','sprockets','weave','notches')
EFFECTS = ('shoal','bubbles','caustics','sunbeams','sparks','fireflies','sand','meteor',
           'confetti','petals','sparkle','spray','echoes','grainfall','streaks','rainbows')
ACTIONS = ('pendulum','flyby','drift','flutter','toss','hinge','jolt','cradle',
           'buoy','skid','float','spiral','land','glide','tremor','launch')
BANK = {'transition':TRANSITIONS, 'effect':EFFECTS, 'action':ACTIONS}

def rand(index):
    val = sin(index*429.71+73.81)*4453.21
    return val-floor(val)

def polygon(path, points):
    path.moveTo(*points[0])
    for pt in points[1:]:
        path.lineTo(*pt)
    path.close()

def mask(name, u):
    path = sk.Path()
    def box(x, y, w, h):
        if w > 0 and h > 0:
            path.addRect(sk.Rect.MakeXYWH(x, y, w, h))
    if name == 'breaker':
        ridge = [(x, 1020-1140*u+65*sin(x/151+u*8)+18*sin(x/49-u*6))
                 for x in range(-10,1620,10)]
        polygon(path, ridge+[(1610,930),(-10,930)])
    elif name == 'spill':
        for j in range(21):
            x, y = rand(j)*1700-50, rand(j+60)*970-35
            r = max(0, u*1250-335*rand(j+5))
            path.addCircle(x, y, r)
        path.addCircle(800,450,u*970)
    elif name == 'bristles':
        for j in range(90):
            x = (1850*u-240*rand(j))
            box(-1, j*10, x, 11.5)
    elif name in ('checker','halftone','facets'):
        for j in range(9):
            for i in range(16):
                k = clamp(u*2 - .55*i/15 - .45*rand(j*16+i))
                x, y = i*100+50, j*100+50
                if name == 'checker':box(x-51*k,y-51*k,102*k,102*k)
                if name == 'halftone':path.addCircle(x,y,k*72)
                if name == 'facets':
                    r = 102*k
                    polygon(path,[(x-r,y),(x,y+r),(x+r,y),(x,y-r)])
    elif name == 'cloudbank':
        for j in range(11):
            path.addCircle(j*160,1230-1580*u+60*sin(j*19+3*u),210+rand(j)*105)
    elif name == 'turbine':
        for i in range(6):
            rays = [(800+1150*cos(a),450+1150*sin(a)) for a in
                    ((i+u)*pi/3,(i+2*u+.001)*pi/3)]
            polygon(path,[(800,450)]+rays)
    elif name == 'pages':
        for j in range(5):
            x = 2150*u-105*j-50
            polygon(path,[(-60,j*180),(x,j*180),(x-90,j*180+181),(-60,j*180+181)])
    elif name == 'pleats':
        for j in range(11):
            x = j*200-200
            w = 201*clamp(u*1.34-.033*j)
            polygon(path,[(x,0),(x+w,0),(x+195+w,900),(x+195,900)])
    elif name == 'ripples':
        path.setFillType(sk.PathFillType.kEvenOdd)
        for j in range(6):
            path.addCircle(800,450,max(0,(j+1)*198-200*(1-u)))
            path.addCircle(800,450,(j+1)*198)
    elif name == 'starburst':
        pts=[]
        for j in range(44):
            a=j*pi/22+u*.38
            r=(980 if j%2 else 1720)*u
            pts.append((800+r*cos(a),450+r*sin(a)))
        polygon(path,pts)
    elif name == 'shards':
        for j in range(13):
            x=j*150-150
            k=clamp(1.5*u-.5*rand(j))
            y=1850*k
            polygon(path,[(x,0),(x+305,0),(x+152,y)])
    elif name == 'sunrise':
        path.addCircle(800,1060,1370*u)
    elif name == 'aperture':
        polygon(path,[(800+1110*u*cos(a+u),450+1110*u*sin(a+u)) for a in (i*pi/3 for i in range(6))])
    elif name == 'rake':
        for j in range(30):
            y=j*30
            x=1940*u-320*rand(j)
            polygon(path,[(0,y),(x+80,y),(x-8,y+31),(0,y+31)])
    elif name == 'vine':
        for j in range(31):
            path.addCircle(j*55,450+sin(j*.4)*110,max(0,1200*u-j*20))
    elif name == 'sprockets':
        for j in range(10):
            w=160*clamp(2*u-j/10)
            x=j*160
            path.addRoundRect(sk.Rect.MakeXYWH(x,450*(1-u),w+2,902*u),30*(1-u),30*(1-u))
    elif name == 'weave':
        for j in range(12):
            h=clamp(2*u-j/12)*76
            box(0,j*75,1600*u,h)
            box(1600*(1-u),(11-j)*75,1600*u,h)
    elif name == 'notches':
        x=1810*u-110
        points=[(x+(-90 if j%2 else 90),j*45) for j in range(21)]
        polygon(path,[(-210,0)]+points+[(-210,900)])
    else:raise KeyError(name)
    return path

def transition(d,name,q,draw,*,reverse=False,edge=None):
    """Expose a live incoming scene. Optional pigmented leading edge."""
    if q<=0:return
    if q>=1:return draw()
    def clipped(u,paint):
        p=mask(name,u)
        if reverse:
            m=sk.Matrix()
            m.setScale(-1,-1,800,450)
            p.transform(m)
        d.c.save()
        try:
            d.c.clipPath(p,True)
            paint()
        finally:d.c.restore()
    if edge:clipped(ease(min(1,q+.052)),lambda:d.rect(0,0,1600,900,edge))
    clipped(ease(q),draw)

def star(d,x,y,r,c,a=1):
    d.path([(x,y-r),(x+.15*r,y-.19*r),(x+.74*r,y),(x+.15*r,y+.19*r),
            (x,y+r),(x-.15*r,y+.19*r),(x-.74*r,y),(x-.15*r,y-.19*r)],c,a=a)

def fish(d,x,y,r,c,t):
    with d.group(x,y,r/30,4*sin(t*3)):
        d.path([(-25,0),(-12,-7),(6,-9),(24,-3),(30,0),(9,8),(-10,7)],c)
        tail=-37-5*cos(t*10)
        d.path([(-21,0),(tail,-11),(tail+3,0),(tail,11)],c)

def effect(d,name,q,*,colors='lagoon',density=1,alpha=1):
    """A deterministic foreground layer. q may exceed one for drifting particles."""
    if name not in EFFECTS:raise KeyError(name)
    ink,paper,red,teal,gold,shadow=palette(colors)
    count=round(density*{'rainbows':5,'echoes':7,'sunbeams':9,'caustics':14,'sand':98}.get(name,32))
    for j in range(count):
        f,g,h=rand(j),rand(j+49),rand(j+180)
        phase=2*pi*h
        t=q+f
        x=(g*1850+q*(160+380*h))%1850-120
        y=(f*1120-q*(230+590*h))%1120-100
        r=3+12*h
        a=alpha*(.28+.67*f)
        c=(paper,red,gold,teal)[j%4]
        if name=='shoal':
            x=(f*2250+q*1740)%2250-280
            fish(d,x,440+130*sin(x/303+q*4)+260*(g-.5),6+h*25,gold if j%4 else red,7*t)
        elif name=='bubbles':
            x=1600*g+18*sin(t*13)
            d.dot(x,y,r,paper,a*.46,1.8)
            d.dot(x-r*.32,y-r*.49,r*.21,paper,a)
        elif name=='caustics':
            pts=[(x,j*75+32*sin(9*t+x*.012)+15*cos(x*.026-q*7)) for x in range(-20,1630,15)]
            d.path(pts,paper,3+4*g,a*.19)
        elif name=='sunbeams':
            x=1650*g+70*sin(t*5)
            d.path([(x,-5),(x+f*95,-5),(x+260,910),(x-40,910)],paper,a*.096)
        elif name=='sparks':
            k=t%1
            x,y=800+950*k*cos(phase),510+710*k*sin(phase)+290*k*k
            d.line(x,y,x+30*cos(phase),y+30*sin(phase),gold,4,a*(1-k))
        elif name=='fireflies':
            level=.5+.5*sin(t*15)
            d.glow(x,y,r*3,gold,a*level)
            d.dot(x,y,r*.31,paper,level*a)
        elif name=='sand':
            x=(g*1930+q*(680+h*1200))%1930-190
            y=930-385*f*f+22*cos(x*.02+phase)
            d.line(x,y,x+8+44*h,y-3,paper,1+h*3,a*.47)
        elif name=='meteor':
            z=(q*1.35+g)%1
            x,y=f*2000-400*z,1190*z-230
            d.line(x,y,x+25*h,y-76*h,paper,2,a*.54)
            d.dot(x,y,3.5,paper,a)
        elif name=='confetti':
            with d.group(x,900-y,1,360*t*3):
                d.rect(-3,-r,7,r*2,c)
        elif name=='petals':
            with d.group(x+60*sin(t*6),900-y,r/12,162*sin(t*6)):
                d.path([(-18,0),(-10,-7),(0,-9),(16,-1),(4,7),(-7,6)],red,a=a)
        elif name=='sparkle':star(d,1600*g,900*f,r*1.6*max(0,sin(13*q+phase))**4,paper,a)
        elif name=='spray':
            k=t%1
            d.dot(1600*g,820-(360+380*h)*4*k*(1-k),r*(1-k),paper,a)
        elif name=='echoes':d.dot(800,450,960*(t%1),teal,a*(1-t%1),8)
        elif name=='grainfall':d.dot(x,900-y,r*.36,ink,a*.34)
        elif name=='streaks':
            x=(f*2400+q*3400)%2400-600
            d.line(x,g*900,x+h*480,g*900-55,c,2+8*h,a)
        elif name=='rainbows':d.dot(790,960,620+j*39+80*sin(q*5),c,.68*alpha,39)

@contextmanager
def action(d,name,q,pivot=(800,450),amount=1):
    """Rigid action around the attachment point of a prop, actor or terrain layer."""
    u=ease(q)
    a=sin(pi*u)
    v=1-u
    x,y,r,s={
        'pendulum':(0,0,26*sin(q*7),0),
        'flyby':(2450*(u-.5),-190*a,-12*cos(u*pi),.64*a),
        'drift':(210*(u-.5),42*sin(q*6),3*sin(q*3),0),
        'flutter':(230*sin(6*q),125*(u-.5),13*sin(q*19),.08*a),
        'toss':(410*(u-.5),-320*a,330*u,0),
        'hinge':(0,0,-98*v**2,.08*a),
        'jolt':(23*sin(u*57)*v,60*sin(u*39)*v,8*sin(u*38)*v,0),
        'cradle':(0,-18*a,7*cos(q*6),0),
        'buoy':(35*sin(q*7),66*sin(q*9),6*cos(q*9),0),
        'skid':(-1100*v**4+58*a,0,-13*v,0),
        'float':(58*cos(4*q),155*(.5-u),-9*a,.13*u),
        'spiral':(420*v*cos(7*u),300*v*sin(7*u),95*v,-.86*v),
        'land':(0,-620*v**5-54*abs(sin(10*u))*v,4*v,.25*v),
        'glide':(310*(u-.5),-50*a,-4+7*u,.18*u),
        'tremor':(6*sin(87*q),8*cos(79*q),.58*sin(97*q),0),
        'launch':(140*u**3,-1260*u**4,-15*u,-.6*u)
    }[name]
    with camera(d,*pivot,1+s*amount,r*amount,x*amount,y*amount):
        yield

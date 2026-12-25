"""The Reply. The performances and palette are fixed. Every camera is independent."""
from math import sin,cos,pi
from rt.press import (INK,RED,IVORY,cut,circle,thread,beam,wire,camera,bloom,
                      ramp,pulse,finish,wipe,motes)
from rt.draw import ease,clamp,grad

WINDOW=(1228,256)
LAMP=(454,413)
MOMENTS=[.65,2.28,2.96,4.11,5.27,6.65,8.25,9.22,10.3,10.62,11.47,12.22,12.99,13.9,14.68]
SHOTS=[
    ('Blackout',0,94,['pole','roofs']),
    ('Witness',94,179,['eye','tower','roofs','torch']),
    ('Switch',179,233,['torch','tower','roofs','witness']),
    ('Call',233,288,['tower','roofs','witness','pole']),
    ('Answer',288,326,['room','roofs','pole']),
    ('Return',326,366,['tower','roofs','witness']),
    ('Memory',366,480,['memory','roofs']),
]

def birds(d,t,x,y):
    for j in range(4):
        u=x+51*j-49*t
        v=y+40*sin(j*2+.35*t)-t*10
        h=sin(8.2*t+j*6.78)*11
        d.path([(u-16,v+h),(u-8,v-3),(u,v+4),(u+7,v-4),(u+17,v+h)],INK,3.6)

def roofs(d,t,top=604,alpha=.62,shade=None):
    cut(d,'roofs',790-t*9,top,1890,pin=(.5,0),alpha=alpha,tint=shade)

def blackout(d,t):
    k=ramp(t,0,2.61)
    d.rect(0,0,1600,900,IVORY)
    d.dot(1192-14*k,352+8*k,338+24*k,RED)
    # Keep the time readable across the entire push.
    with d.group(-26*k,0):
        d.text('02',279,242,323,INK,800)
        d.text('17',711,242,323,INK,800)
        for j in (198,298):d.dot(502,j,24,RED,1-.75*pulse(t,.97,.12,.025))
        d.text('AM',939,318,59,INK,800)
        for j in range(60):
            x=91+j*13
            d.line(x,78,x,78-(20 if j%5==0 else 8),RED if j==17 else INK,3)
        d.line(312,46,312,79,RED,6)
    birds(d,t,1110,226)
    cut(d,'roofs',781-37*k,366+21*k,1850,pin=(.5,0),shadow=9)
    # Different building depths carry the blackout across the frame in waves.
    for j in range(12):
        x=-137+j*166-83*k
        y=563+(j*131%196)+43*k
        d.rect(x,y,169,399,INK)
        d.rect(x+19,y-18,43,23,INK)
        d.line(x+31,y-54,x+31,y,INK,3)
        d.line(x+23,y-41,x+41,y-41,INK,2)
        for a in range(4):
            for b in range(6):
                if sin(7.22*j+16.4*a+8.56*b+1.7*a*b+j*b)>.052:
                    f=1-ramp(t,1.48+.079*j+.027*a+.009*b,1.55+.079*j+.027*a+.009*b)
                    d.rect(x+15+a*36,y+21+39*b,19,23,IVORY,a=.93*f)
    # Suspended copper wires and pole glide past the camera.
    px=1494-246*k
    for j in range(3):
        x=px-134+j*118
        wire(d,(-50,414+48*j+55*k),(x,189+67*k+18*j),156+13*j,3+j*.6)
        wire(d,(x,189+67*k+18*j),(1690,232+j*45),23,4)
    cut(d,'pole',px,178+70*k,566,pin=(.49,.10),angle=4,shadow=11)
    # Sharp loss of power. Only one small rectangle survives.
    d.rect(0,0,1600,900,INK,a=.32*ramp(t,1.63,2.47))
    d.rect(0,0,1600,900,INK,a=ramp(t,2.51,2.63))
    if t>2.65:
        a=ramp(t,2.69,2.95)
        x,y=WINDOW
        d.path([(x-14,y-6),(x+14,y-28),(x+14,y+6),(x-14,y+28)],RED,a=a)
        d.glow(x,y,91,RED,a*.32)

def watch(d,t):
    a=ramp(t,3.15,3.64)
    z=ramp(t,3.61,5.93)
    d.rect(0,0,1600,900,IVORY)
    d.dot(1075,124,293+24*z,RED)
    roofs(d,t,513+17*z,.58)
    cut(d,'tower',*WINDOW,733+63*z,pin=(.171,.229),shadow=15,nominal=790)
    d.rect(0,0,1600,900,INK,a=1-a)
    if a<1:
        x,y=WINDOW
        d.path([(x-14,y-6),(x+14,y-28),(x+14,y+6),(x-14,y+28)],RED,a=1-a)
    # Thread fastens to the actual pupil throughout the camera push.
    x=325+116*z-988*(1-ramp(t,3.31,3.91))
    y=416+13*z
    cut(d,'eye',x,y,1280+110*z,pin=(.611,.485),angle=-8+3*z,shadow=22,nominal=1410)
    tension=120*sin(25*(t-4.63))*clamp(1-abs(t-4.63)*3.3)
    thread(d,(x,y),WINDOW,ramp(t,4,4.63),tension,8)
    circle(d,*WINDOW,123,ramp(t,4.62,5.25))
    motes(d,t,12,INK,.26)
    if t>5.48:wipe(d,ramp(t,5.48,5.98),lambda:macro(d,t))

def macro(d,t):
    d.rect(0,0,1600,900,RED)
    q=ramp(t,5.61,7.64)
    x=1120-80*q
    y=266+70*q
    d.dot(1066,298,328+30*q,INK)
    d.dot(1066,298,310+30*q,IVORY,.94,3)
    for j in range(24):
        a=j*pi/12+.14*q
        r=349+30*q
        s=16 if j%3 else 45
        d.line(1066+r*cos(a),298+r*sin(a),1066+(r+s)*cos(a),298+(r+s)*sin(a),IVORY,3)
    roofs(d,t*3,516,.50,INK)
    cut(d,'torch',x,y,1380+200*q,pin=(.86,.326),angle=4-9*q,shadow=18,nominal=1580)
    circle(d,x+39,y,166,ramp(t,6.51,7.17))
    motes(d,t,16)
    if t>7.32:
        # Lens matched into the wide angle by an expanding circular aperture.
        d.c.save()
        import skia
        p=skia.Path()
        p.addCircle(x+36,y,ramp(t,7.32,7.77)*1400)
        d.c.clipPath(p,doAntiAlias=True)
        rooftop(d,t)
        d.c.restore()

def rooftop(d,t):
    slide=ramp(t,7.29,9.61)
    zoom=1+.078*slide+.04*ramp(t,10.8,12.45)
    dx=-25*slide
    out=pulse(t,8.13,.14,.18)+pulse(t,8.84,.14,.21)
    reply=pulse(t,11.36,.18,.51)+.68*pulse(t,10.58,.13,.28)
    d.rect(0,0,1600,900,RED)
    with camera(d,z=zoom,dx=dx):
        d.dot(245,137,86,IVORY)
        birds(d,t-6,455,166)
        roofs(d,3*slide,444,.61,INK)
        cut(d,'tower',*WINDOW,760,pin=(.171,.229),shadow=9)
        # The outgoing light is narrower. The returning light reaches the viewer.
        beam(d,LAMP,WINDOW,65,out,t)
        beam(d,WINDOW,(-150,740),359,reply,t)
        if out:d.glow(*WINDOW,81,IVORY,.69*out)
        d.path([(-80,722),(551,779),(551,818),(467,820),(467,1010),(-80,1010)],INK)
        d.line(-50,722,549,778,IVORY,3)
        cut(d,'witness',*LAMP,240,pin=(.966,.033),shadow=5)
        bloom(d,LAMP,out,76)
        if reply:d.glow(LAMP[0],LAMP[1],95,IVORY,.48*reply)
        motes(d,t,27,IVORY,.36)
    wire(d,(-180,796-19*slide),(1750,611-33*slide),276,12)
    wire(d,(-180,804-19*slide),(1750,638-33*slide),289,5)
    if 9.18<t<10:
        # Cut on the action of a near foreground post.
        x=-480+2680*ramp(t,9.18,9.95)
        cut(d,'pole',x,450,1430,blur=12,pin=(.49,.57),angle=-4,tint=INK)
    if t>11.85:
        # Take the light into a remembered photograph.
        d.dot(401,394,1750*ramp(t,11.85,12.24),IVORY)

def answer(d,t):
    d.rect(0,0,1600,900,INK)
    a=ramp(t,9.52,10.67)
    d.path([(0,640),(1600,15),(1600,278),(0,912)],RED)
    roofs(d,t,600,.24)
    x=1010-162*a
    y=395-27*a
    cut(d,'room',x,y,920+191*a,pin=(.449,.445),angle=-3+3*a,shadow=17,nominal=1080)
    # Dark slats part to expose the second figure.
    d.rect(0,0,1030*(1-a)+174,900,INK)
    d.rect(1499-28*a,0,301,900,INK)
    if t<9.98:
        cut(d,'pole',-480+2680*ramp(t,9.18,9.95),450,1430,blur=12,pin=(.49,.57),angle=-4,tint=INK)
    power=pulse(t,10.58,.14,.26)
    bloom(d,(x,y),power,316)
    if power:
        d.glow(x,y,660,IVORY,.55*power)
        d.line(x-379*power,y,x+379*power,y,'FFF8DD',3,.88*power)

def memory(d,t):
    d.rect(0,0,1600,900,IVORY)
    a=ramp(t,12.19,12.99)
    q=ramp(t,12.98,15.99)
    d.dot(1217+112*q,210,535*a,RED)
    roofs(d,t,897-381*a, .58,INK)
    x,y=777+34*q,431+9*q
    w=1075+130*q
    roll=-4.8+3.3*q
    with camera(d,x,y,1.37-.37*a,dx=80*(1-a),dy=-137*(1-a)):
        cut(d,'memory',x,y,w,angle=roll,shadow=21,alpha=a,nominal=1220)
        with d.group(x,y,w/1020,roll):
            bloom(d,(-141,188),a*(1-ramp(t,12.56,13.66)),180)
            circle(d,-141,188,105,ramp(t,13.79,14.5))
            thread(d,(-214,245),(-1060,323),ramp(t,14.33,14.92),weight=7)
    motes(d,t,18,INK,.21)
    d.rect(0,0,1600,900,INK,a=ramp(t,15.42,15.98))

def draw(d,_,s,i):
    {'Blackout':blackout,'Witness':watch,'Switch':macro,'Call':rooftop,
     'Answer':answer,'Return':rooftop,'Memory':memory}[s['kind']](d,(s['start']+i)/30)
    finish(d)

# Match shared cameras on both sides of each reveal.
CAMERAS={'Blackout':[blackout], 'Witness':[watch,macro,rooftop], 'Switch':[macro,rooftop],
         'Call':[rooftop], 'Answer':[answer], 'Return':[rooftop], 'Memory':[memory]}

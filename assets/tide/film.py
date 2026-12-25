"""A Thousand Miles. A shell, a desert sun, a tin of paint and a bedroom ceiling."""
from math import pi, sin, cos
import skia as sk
from rt.press import cut, camera, ramp, finish, wire
from rt.draw import grad, ease, paint
from rt import printshop as fx
from rt.core import FPS

LOCAL_EDITS = True
SHOTS = [
    ('Listen', 0, 102, ['shell']),
    ('Inland', 102, 231, ['shell','cabin','mesa']),
    ('Tin', 231, 308, ['mesa','cabin','brush']),
    ('Tide', 308, 456, ['whale','brush']),
    ('Room', 456, 600, ['whale','bed']),
]
MOMENTS = [.38,1.8,3.26,3.69,4.5,6.35,7.52,8.23,9.42,10.45,11.21,12.65,14.38,15.57,16.52,17.43,18.39,19.85]
navy,cream,coral,aqua,butter,blue = fx.palette('marine')
wine,stock,rust,turq,ochre,plum = fx.palette('mesa')
peach='FF9373'
jet='13162B'

def speckles(d, w, h, spacing, color, alpha):
    for j in range(int(h/spacing)):
        for i in range(int(w/spacing)):
            d.dot((i+.5*(j%2))*spacing,j*spacing,spacing*.24*(1-j*spacing/h),color,alpha)

def flock(d,t,x,y,n,scale=1):
    for i in range(n):
        f=fx.rand(i)
        with d.group(x+i*55+t*46,y+45*sin(i*23+t*.92),scale*(.6+f*.8),-17+6*sin(i+t)):
            p=sk.Path()
            up=16*sin(t*5+i*2)
            p.moveTo(-23,up)
            p.quadTo(-8,-7,0,1)
            p.quadTo(8,-7,23,up)
            p.quadTo(9,-2,0,7)
            p.quadTo(-7,0,-23,up)
            d.c.drawPath(p,paint(wine))

def foam(d,t,y,amp,color,vel,scale=1):
    pts=[]
    for x in range(-160,1810,8):
        z=x/scale+t*vel
        v=sin(z*.009)+.31*sin(z*.023)+.06*cos(z*.123)+.038*sin(z*.29)
        pts.append((x,y+amp*v))
    d.path(pts+[(1800,1400),(-180,1400)],color)

def portrait(d,t):
    d.rect(0,0,1600,900,grad(0,0,350,900,'FFDB91',peach,'F35C44'))
    d.dot(860,421,527,'F94538')
    d.dot(860,421,460,'FFB239')
    d.dot(860,421,425,'FFF1BC')
    with d.group(1250,0,1,-9):
        speckles(d,600,520,16,wine,.32)
    for i in range(4):
        foam(d,t,660+76*i,54,[rust,plum,'33214D',jet][i],50+i*35)
    flock(d,t,1050,230,5,.94)
    z=1+.86*(1-ramp(t,-.32,1.65))+.06*t
    with camera(d,585,408,z,-7+3.1*t,110*(1-ramp(t,0,2)),0):
        for i in range(4):
            p=(i*.25+t*.26)%1
            d.dot(536,413,275+560*p,stock,.68*(1-p),6*(1-p)+1)
        cut(d,'shell',753,568,1000,shadow=14)
    fx.effect(d,'fireflies',t*.16,alpha=.84,density=.51)

def cactus(d,x,y,z):
    with d.group(x,y,z):
        d.rect(-17,-311,34,341,jet,16)
        for dx,dy in [(-57,-135),(49,-211)]:
            d.rect(dx-13,dy-72,26,90,jet,12)
            d.rect(min(dx,0)-13,dy-4,abs(dx)+26,22,jet,11)
        d.rect(6,-294,4,229,plum,2)
        d.dot(-2,-311,8,coral)

def inland(d,t):
    q=ramp(t,3.3,8.28)
    night=ramp(t,5.1,8.45)
    x=1110-110*q
    y=204+123*night
    d.rect(0,0,1600,900,grad(0,0,0,840,fx.blend('EB5C59','1F2058',night),
                                fx.blend('FF9A55','B55A86',night),'FFE8AC'))
    for j in range(48):
        a,b=fx.rand(j)*1600,fx.rand(j+83)*413
        fx.star(d,a,b,2+6*fx.rand(j+155),cream,night*(.61+.34*sin(j+t*3)))
    d.dot(x,y,172,stock)
    d.glow(x,y,299,butter,.28)
    for j in range(9):
        a=fx.rand(j)*1640-110-t*15
        b=100+fx.rand(42+j)*250
        d.path([(a,b),(a+245,b-9),(a+495,b+3),(a+150,b+7)],stock,a=.36)
    flock(d,t,275,195,6,.79)
    d.path([(-30,530),(100,368),(430,488),(1440,324),(1700,500),(1700,980),(-20,980)],plum)
    cut(d,'mesa',863-155*q,550,2030)
    d.rect(0,625,1600,400,grad(0,625,0,900,'DC6337',plum))
    for j in range(53):
        a=(fx.rand(45+j)*2600-620*q)%1950-150
        b=633+fx.rand(j)*250
        d.path([(a,b),(a+22+fx.rand(j+7)*191,b-5),(a+130,b+1)],stock,a=.27)
    with d.group(838-312*q,638):
        d.path([(-200,-5),(185,-9),(469,79),(-68,55)],wine,a=.66)
        cut(d,'cabin',0,-130,496,shadow=5)
        d.glow(-93,-119,89,butter,night*.67)
        d.glow(111,-116,86,butter,night*.67)
        cactus(d,332,62,.61)
        cactus(d,263,74,.27)
    d.rect(0,0,1600,900,'15194F',a=night*.27)
    d.dot(x,y,171,fx.blend(stock,'FFDD83',night),a=night)
    fx.effect(d,'sand',t*.36,colors='mesa',alpha=.86)
    with d.group(-1420*q,0):
        for j in range(4):
            x=172+j*1102
            wire(d,(x,209),(x+1102,209),94,6,jet)
            wire(d,(x,232),(x+1102,232),113,3,jet)
            d.rect(x-15,166,31,768,jet)
            d.rect(x-88,212,176,14,jet)
            for k in (-66,0,66):d.rect(x+k-6,193,12,21,jet)
    foam(d,t,856,25,jet,246)
    cactus(d,1680-732*q,877,1.18)
    cactus(d,323-1163*q,936,1.75)
    zoom=ramp(t,7.16,8.11)
    if zoom:
        d.dot(1110-110*q-200*zoom,y+123*zoom,171+806*zoom,butter)

def tin(d,t):
    d.rect(0,0,1600,900,butter)
    z=1+1.06*(1-ramp(t,7.84,8.68))
    with camera(d,800,450,z,9*(1-ramp(t,7.8,9.7))):
        for j in range(-1,9):
            y=j*106
            d.line(0,y,1600,y,rust,3,.26)
            for k in range(5):
                x=fx.rand(5*j+k)*1680-160
                d.line(x,y+32+12*k,x+96+63*k,y+31+12*k,rust,3,.21)
        d.dot(868,504,359,plum,.61)
        for rad,col in [(358,navy),(348,cream),(329,'8A8091'),(322,navy),(307,cream),(300,blue),(288,'0B9FA7')]:
            d.dot(800,450,rad,col)
        d.glow(735,361,245,aqua,.44)
        for i in range(3):
            p=ramp(t,8.2+i*.16,9.42+i*.16)
            d.dot(800,450,282*p,cream,.8*(1-p),3+4*p)
        for i in range(15):
            a=fx.rand(i)*2*pi
            r=150+fx.rand(i+15)*121
            d.dot(800+r*cos(a),450+r*sin(a),fx.rand(i+40)*7+1,cream,.58)
        d.path([(611,317),(508,350),(467,359),(445,375),(425,372),(468,344),(533,300)],aqua)
        for j in range(16):
            d.dot(336+fx.rand(j)*190,280+fx.rand(77+j)*170,2+16*fx.rand(j+30)**4,turq)
    approach=ramp(t,8.46,9.41)
    lift=ramp(t,9.53,10.53)
    bx=1490-729*approach-817*lift
    by=1150-777*approach-695*lift
    cut(d,'brush',bx,by,926+lift*760,pin=(.23,.15),angle=-23*approach+24*lift,shadow=19,nominal=1310)

def ocean(d,t):
    u=t-10
    d.rect(0,0,1600,900,grad(320,-50,830,1010,'29E5DB','087698','082954',navy))
    d.glow(486,-84,760,'C6FFF1',.42)
    fx.effect(d,'sunbeams',u*.13,colors='marine',density=1.6)
    for i in range(16):
        x=i*130-210+55*sin(u*.8+i)
        d.path([(x,0),(x+11,0),(x+476,780),(x+324,760)],cream,a=.045)
    for j in range(6):
        a=fx.rand(j)*1740-50
        y=536+121*sin(j*41+u*.3)
        fx.fish(d,a+54*u,y,18+8*j,blue,1.7*u+j)
    fx.effect(d,'caustics',u*.11,colors='marine',alpha=.49,density=.38)
    # The little school crosses the whale's bow, then settles into painted flecks.
    f=ramp(t,10,15.4)
    x=295+554*f
    y=571-216*f+17*sin(1.4*u)
    with d.group(x,y,1,-12+6*f):
        cut(d,'whale',0,0,1390-184*f,nominal=1390,shadow=11)
    for j in range(46):
        a=fx.rand(j)*850-340+u*206
        b=690+116*sin((a-137*u)/221)+fx.rand(j+9)*112
        fx.fish(d,a,b,10+fx.rand(j+29)*19,butter if j%3 else coral,t+j)
    fx.effect(d,'bubbles',u*.27,colors='marine',density=1.25)
    fx.effect(d,'sparkle',u*.14,colors='marine',alpha=.7)
    for j in range(12):
        for sign in [-1,1]:
            a=(800+sign*(720+95*fx.rand(j)))
            h=143+205*fx.rand(j+30)
            pts=[(a+34*sin(k*.47+j+u*.53)-sign*k*6,930-h*k/21) for k in range(22)]
            d.path(pts,navy if j%3 else '0C4559',8+11*fx.rand(j),.9)

def room(d,t):
    # Tilt back from an imaginary dive. Paint stops swimming when the room comes into view.
    v=ramp(t,15.20,17.53)
    drift=ramp(t,17.45,20.2)
    mural=15.2+min(1.14,t-15.2)*(1-.5*min(1.14,t-15.2)/1.14)
    edge=302*v
    h=900-504*v-28*drift
    d.rect(0,0,1600,900,'221937')
    d.path([(0,0),(307,357),(307,900),(0,900)],'642C52')
    d.path([(1600,0),(1293,357),(1293,900),(1600,900)],'4D2854')
    d.rect(302,357,996,563,grad(471,340,564,900,'315489','162848'))
    for i in range(17):
        a=323+60*i
        d.line(a,360,a,900,'2C4270',4,.55)
    d.rect(0,823,1600,90,jet)
    d.path([(0,899),(302,813),(1298,813),(1600,899)],'3B2541')
    # Tall window and an amber bedside reading light.
    with d.group(1149,477):
        d.rect(-8,-8,129,183,stock)
        d.rect(0,0,113,167,grad(0,0,0,167,peach,ochre))
        d.dot(59,113,32,stock)
        d.path([(0,138),(58,109),(76,136),(113,118),(113,167),(0,167)],plum)
        d.rect(53,0,6,167,wine)
        d.rect(0,82,113,6,wine)
    d.path([(1150,644),(1260,644),(625,900),(53,900)],peach,a=.13)
    d.rect(286,707,169,126,wine)
    d.rect(266,704,201,14,rust)
    d.dot(367,624,145,ochre,.06)
    d.glow(369,629,255,ochre,.66)
    d.rect(361,628,9,75,stock)
    d.path([(318,554),(402,554),(434,635),(286,635)],butter)
    d.dot(365,634,12,stock)
    d.rect(327,698,76,6,stock)
    d.path([(367,775),(1117,738),(1263,834),(470,884)],jet)
    cut(d,'bed',807,648,738+23*drift,shadow=9,nominal=776)
    for j in range(24):
        a=fx.rand(j)*1580
        b=422+383*fx.rand(j+48)
        if a<260 or a>1320:fx.star(d,a,b,5+9*fx.rand(j+72),butter,.68)
    # A foreshortened ceiling fills the space between converging cornices.
    plane=sk.Matrix()
    plane.setPolyToPoly([(0,0),(1600,0),(1600,900),(0,900)],
                        [(-64*v,-25*v),(1600+64*v,-25*v),(1600-edge,h),(edge,h)])
    with d.group():
        d.c.concat(plane)
        d.clip(0,0,1600,900)
        ocean(d,mural)
    if v:
        d.path([(-64*v,0),(edge,h),(1600-edge,h),(1600+64*v,0)],jet,34*v)
        d.path([(-64*v,0),(edge,h),(1600-edge,h),(1600+64*v,0)],'C7866A',9*v)
        d.line(edge,h+6*v,1600-edge,h+6*v,stock,3*v)
    fx.effect(d,'fireflies',t*.06,density=.58,alpha=v*.7)

def listen(d,t):
    portrait(d,t)

def distance(d,t):
    if t<4.09:
        portrait(d,t)
        fx.transition(d,'breaker',ramp(t,3.40,4.07),lambda:inland(d,t),edge=stock)
    else:inland(d,t)

def color(d,t):
    if t<8.13:
        inland(d,t)
        u=ramp(t,7.72,8.13)
        if u:
            with d.group():
                path=sk.Path()
                path.addCircle(800,450,u*935)
                d.c.clipPath(path,True)
                tin(d,t)
    else:tin(d,t)
    if t>9.71:
        fx.transition(d,'bristles',ramp(t,9.71,10.26),lambda:d.rect(0,0,1600,900,'0D9EAB'),edge=aqua)

def afloat(d,t):
    if t<11.27:
        d.rect(0,0,1600,900,'0D9EAB')
        fx.transition(d,'spill',ramp(t,10.34,11.26),lambda:ocean(d,t),edge=aqua)
    else:ocean(d,t)

def discovery(d,t):room(d,t)

CAMERAS={'Listen':[listen],'Inland':[distance],'Tin':[color],'Tide':[afloat],'Room':[discovery]}
def draw(d,_,shot,i):
    t=(shot['start']+i)/FPS
    CAMERAS[shot['kind']][0](d,t)
    finish(d)

"""Small animated illustrations for blocking and for use inside a custom composition.

The drawings live around (0, 0) in a roughly 850 × 540 box. They represent ideas,
not observations or measured data. Replace with a directed plate when available.
"""
import re
from math import sin, cos, pi
from .draw import ease, clamp
from .printshop import palette, fish, star
from .core import digest

# Keep the lists short. An agent can always set an illustration by hand.
WORDS = {
    'city':'city cities street building tower office town neighbourhood apartment road',
    'microphone':'broadcast voice news radio record heard said listen interview speech music song',
    'chip':'processor data model chip board computer code ai software machine transistor power',
    'gears':'mechanism industry factory parts engine invention system inside works assembly cogs',
    'letter':'letter stamp paper mail document written wrote note reply message page promised',
    'reel':'cinema projection reel footage photograph film picture photo archive history movie frame',
    'express':'train rail railway station tracks travel arrived trip journey platform',
    'ridge':'mountains mountain valley desert dawn sunrise sunset distant far miles hill morning sun',
    'home':'home door house dad room family child children father girl mother daughter window ceiling bedroom',
    'shell':'shell seashell conch coast beach shore sand ocean sea',
    'butterfly':'butterfly wings flight flying insect garden flower bird summer',
    'reef':'fish underwater dive reef sea water whale ocean coral river tide',
    'lantern':'dark light beam night torch shadow spotlight found secret detective hidden',
    'clock':'clock minute midnight hour time seconds early late morning woke',
    'planet':'planet saturn space universe stars star orbit galaxy planets gravity',
    'moon':'moon lunar eclipse night sky earth crater sunlight shadow surface',
    'wheel':'wheel car tyres spokes bike race spinning drive turn backwards speed',
    'podium':'champion winner win medal award first race trophy won team olympics',
    'top':'top toy games game spinning play spin balance trick',
    'gift':'gift box present surprise birthday ribbon promise promised',
    'candle':'candle flame fire remember memory grief goodbye last year years anniversary birthday',
    'chair':'chair empty absent missing waiting waited sat sit gone lost room',
    'sprout':'grow growing plant leaves tree life green seed spring nature forest hope',
    'balloon':'cloud air balloon float lift flying rise rising future dream above'
}
PAIRS = dict(report='city microphone',science='chip gears',archive='letter reel',
             journey='express ridge',memory='home shell',natural='butterfly reef',
             mystery='lantern clock',scale='planet moon',sport='wheel podium',
             play='top gift',loss='candle chair',change='sprout balloon')
NAMES = tuple(WORDS)
TERMS = {name:set(words.split()) for name,words in WORDS.items()}

def select(line, film, recent, variant=0):
    tokens=set(re.findall('[a-z]+',line.lower()))
    matches={k:len(tokens & keys) for k,keys in TERMS.items()}
    pool=[k for k,n in matches.items() if n] or PAIRS[film].split()
    fresh=[k for k in pool if k not in recent[-3:]] or [k for k in pool if k not in recent[-1:]] or pool
    best=max(matches[k] for k in fresh)
    options=[k for k in fresh if matches[k]==best]
    i=int(digest([line,film])[:6],16)+variant
    return options[i%len(options)]

def draw(d,name,q,*,colors='lagoon',center=(800,450),size=1,angle=0):
    ink,paper,red,blue,gold,shade=palette(colors)
    u=ease(q)
    t=2*pi*q
    with d.group(*center,size,angle):
        if name=='city':
            d.dot(195,-116+61*cos(t/2),125,gold)
            for row in (0,1):
                for i in range(7):
                    x=111*i-353-(.5+row)*65*u
                    h=130+int((1+sin(i*3.5+row))*115)-row*46
                    y=164+row*64-h
                    d.rect(x,y,106,h,[blue,ink][row])
                    d.rect(x+54,y-32,32,36,[blue,ink][row])
                    for j in range(2,int(h/34)):
                        for k in range(3):
                            if sin(i*12+j*4+k+u*4)>.15:
                                d.rect(x+14+k*28,y-27+j*34,17,19,[paper,gold][row])
        elif name=='microphone':
            d.rect(-24,59,48,159,ink)
            d.rect(-146,196,292,30,ink,16)
            d.rect(-149,-38,298,181,ink,79,edge=21)
            d.rect(-113,-241,226,350,red,106)
            for i in range(6):d.rect(-88,-173+i*38,176,15,ink,8)
            for i in range(14):
                x=196+29*(i%7)
                h=22+116*abs(sin(t*2+1.1*i))*sin((i%7+1)*pi/8)
                d.line(x if i<7 else -x,-72-h,x if i<7 else -x,-72+h,blue,14)
        elif name=='chip':
            with d.group(0,0,.92,-8):
                for j in range(4):
                    with d.group(angle=90*j):
                        for i in range(6):
                            y=-130+i*52
                            x=250+(i%3)*43
                            d.line(162,y,x,y,blue,13)
                            d.dot(x,y,16,ink)
                            d.dot(168+(x-168)*((q*2+i*.17)%1),y,9,gold)
                d.rect(-190,-190,380,380,ink,26)
                d.rect(-140,-140,280,280,blue,10)
                for i in range(16):
                    d.rect(-125+64*(i%4),-125+64*(i//4),56,56,gold if i==int(15*u) else shade)
                d.dot(-162,-162,10,red)
        elif name=='gears':
            for j,(x,y,r) in enumerate(((-165,-32,158),(146,47,158))):
                with d.group(x,y,1,(1-2*j)*(q*96)+j*15+14):
                    c=(ink,red)[j]
                    for i in range(12):
                        with d.group(angle=i*30):d.rect(-21,-r-24,42,49,c,6)
                    d.dot(0,0,r,c)
                    d.dot(0,0,100,paper)
                    for i in range(3):
                        with d.group(angle=60*i):d.rect(-110,-15,220,30,c)
                    d.dot(0,0,50,c)
                    d.dot(0,0,22,gold)
        elif name=='letter':
            with d.group(0,33,1,-8):
                d.path([(-302,-110),(0,-308),(302,-110),(302,172),(-302,172)],shade)
                y=-114-181*u
                d.rect(-244,y,488,282,paper)
                for j,w in enumerate((105,352,328,214)):
                    d.rect(-197,y+39+36*j,w,11,ink,6)
                d.rect(124,y+27,83,87,red)
                d.dot(164,y+69,29,gold)
                d.path([(-302,-112),(0,36),(302,-112),(302,172),(-302,172)],blue)
                d.path([(-302,172),(0,-3),(302,172)],red)
                d.dot(0,34,38,gold)
        elif name=='reel':
            d.rect(-244,-49,488,252,ink,25)
            d.path([(216,41),(394,-37),(394,193),(216,127)],red)
            for x in (-129,104):
                with d.group(x,-139,1,u*177):
                    d.dot(0,0,114,shade)
                    for i in range(5):
                        with d.group(angle=72*i):d.dot(67,0,29,paper)
                    d.dot(0,0,14,gold)
            d.rect(-175,27,197,69,blue,7)
            d.dot(132,68,22,gold if sin(2*t)>0 else red)
        elif name=='express':
            d.rect(-431,167,862,17,ink)
            for i in range(12):d.rect(-416+73*i,184,33,11,shade)
            with d.group(-75+155*u,0):
                d.path([(-341,120),(-341,-128),(167,-128),(266,-96),(354,33),(339,120)],red)
                d.path([(175,-95),(250,-81),(312,4),(175,4)],ink)
                for i in range(5):d.rect(-318+94*i,-81,70,77,ink,8)
                d.rect(-340,48,684,23,gold)
                for x in (-234,-148,140,226):
                    d.dot(x,130,38,ink)
                    d.dot(x+14*cos(t),130+14*sin(t),10,paper)
        elif name=='ridge':
            d.dot(133,41-179*u,132,gold)
            for i,(c,h) in enumerate(((shade,-165),(blue,-55),(ink,27))):
                x=-55*i*u
                d.path([(-433,168),(-328+x,61),(-125+x,h),(43+x,89),(256+x,h+39),(430,176),(430,226),(-433,226)],c)
                d.path([(-200+x,h+78),(-125+x,h),(-57+x,h+103),(-113+x,h+68),(-129+x,h+88)],paper)
        elif name=='home':
            d.rect(-264,-39,528,263,red)
            d.rect(111,-215,78,178,shade)
            for i in range(3):
                p=(q+i/3)%1
                d.dot(150+94*p,-228-92*p,13+20*p,shade,.45*(1-p))
            d.path([(-352,-8),(-6,-268),(352,-8)],ink)
            d.rect(-50,43,100,181,ink)
            d.dot(22,141,8,gold)
            for x in (-214,105):
                d.rect(x,45,111,103,shade)
                d.rect(x+7,52,97,89,gold,a=clamp((q-.18-(x>0)*.31)*5))
                d.rect(x+50,48,8,98,ink)
                d.rect(x+4,90,101,8,ink)
        elif name=='shell':
            with d.group(0,86+9*cos(t),1,-8+16*u):
                for i in range(-6,7):
                    with d.group(angle=i*(9+.8*u)):
                        h=351-2*i*i
                        c=[red,gold][i%2]
                        d.path([(-43,-h),(43,-h),(0,82)],c)
                        d.dot(0,-h,42,c)
                        d.line(0,-h+4,0,39,ink,3,.42)
                d.path([(-114,142),(0,44),(114,142)],shade)
                d.dot(0,48,41,paper)
                star(d,26,19,27+11*sin(t),gold)
        elif name=='butterfly':
            with d.group(0,24*sin(t),1,-7*cos(t)):
                for i in (-1,1):
                    w=i*(.76+.24*sin(2*t))
                    d.path([(0,0),(144*w,-210),(390*w,-266),(298*w,-18),(192*w,24),(278*w,196),(133*w,237)],ink)
                    d.path([(21*w,-12),(180*w,-187),(337*w,-221),(272*w,-42),(125*w,4)],red)
                    d.path([(40*w,21),(154*w,49),(228*w,168),(145*w,193)],blue)
                    d.dot(w*222,-116,46*abs(w),gold)
                    d.line(0,-49,i*52,-143,ink,8)
                    d.dot(i*52,-143,11,ink)
                d.rect(-23,-117,46,289,ink,23)
        elif name=='reef':
            for i in range(13):
                x=(((i*.313+q*.33)%1)-.5)*730
                y=137*sin(i*4.96+t*.36)+.12*x
                fish(d,x,y,45+12*cos(i),[blue,shade,gold][i%3],t+i)
            fish(d,-230+460*u,27*sin(t),124,red,t*.7)
        elif name=='lantern':
            with d.group(-146,51,1,-19+18*sin(t)):
                d.path([(97,-79),(574,-192),(574,182),(97,79)],gold,0,.74)
                d.rect(-220,-64,268,128,ink,22)
                d.rect(-106,-81,64,33,red,8)
                d.path([(-12,-62),(119,-118),(119,118),(-12,62)],blue)
                d.rect(96,-125,36,250,ink,6)
                d.glow(164,0,241,gold,.6)
        elif name=='clock':
            d.dot(0,0,248,ink)
            d.dot(0,0,217,paper)
            for i in range(60):
                with d.group(angle=i*6):d.rect(-4,-201,8,27 if i%5==0 else 8,ink)
            for angle,length,c,w in ((-57,110,ink,24),(76+12*u,166,ink,18),(12+228*u,184,red,8)):
                with d.group(angle=angle):d.line(0,0,0,-length,c,w)
            d.dot(0,0,21,red)
        elif name=='planet':
            with d.group(0,0,1,-19):
                for start in (pi,0):
                    if not start:
                        d.dot(0,0,217,shade)
                        with d.group():
                            d.clip(-217,-217,434,434,217)
                            for i in range(7):
                                d.rect(-220,-215+i*64,440,33+i*4,(red,gold,blue)[i%3])
                    for r,c in ((390,ink),(370,gold),(318,red)):
                        d.path([(r*cos(start+j*pi/52),r*.22*sin(start+j*pi/52)) for j in range(53)],c,17)
                    a=.3+q*5.1
                    if (a>=pi)==bool(start):d.dot(369*cos(a),81*sin(a),27,paper)
        elif name=='moon':
            d.dot(0,0,239,gold)
            with d.group():
                d.clip(-239,-239,478,478,239)
                for x,y,r in ((35,130,71),(-150,36,40),(154,-62,60),(-86,-95,84),(-92,151,29),(43,-158,34)):
                    d.dot(x,y,r,shade,.44)
                    d.dot(x+12,y+8,r-7,paper,.42)
                d.dot(-444+900*u,0,242,ink,.87)
            star(d,305,-93,37+9*sin(t),red)
            star(d,-345,109,51-18*sin(t),blue)
        elif name=='wheel':
            d.dot(0,0,254,ink)
            d.dot(0,0,214,paper)
            with d.group(angle=490*q*q):
                for i in range(16):
                    with d.group(angle=22.5*i):d.line(0,0,0,-206,red if not i else shade,19 if not i else 8)
                d.dot(0,0,52,ink)
                d.dot(0,0,24,gold)
        elif name=='podium':
            for x,y,c in ((-231,28,blue),(231,89,shade),(0,-39,red)):
                height=(220-y)*ease((q+.08-abs(x)/1190)*1.8)
                d.rect(x-113,220-height,226,height,c)
            star(d,0,75-238*ease(q*1.5),86,gold)
        elif name=='top':
            with d.group(0,214,1,17*cos(t)):
                d.path([(-223,-226),(0,0),(223,-226)],ink)
                d.path([(-239,-222),(-140,-356),(139,-356),(239,-222)],red)
                d.rect(-24,-459,48,145,shade,12)
                d.rect(-241,-244,482,44,gold,16)
                d.dot(132*cos(t*3),-291,22,paper,a=clamp(4*sin(t*3)))
        elif name=='gift':
            d.rect(-211,-69,422,298,blue)
            d.rect(-37,-69,74,298,gold)
            with d.group(-45*u,-90-149*u,1,-14*u):
                d.rect(-244,-46,488,92,red)
                d.rect(-37,-46,74,92,gold)
                for i in (-1,1):
                    d.path([(0,-43),(i*124,-118),(i*110,-43)],gold)
            star(d,0,-66-71*u,49*u,gold)
        elif name=='candle':
            d.rect(-99,-31,198,253,red,14)
            d.rect(-99,-31,39,253,gold,13)
            d.rect(-7,-78,14,53,ink)
            with d.group(0,-85,1,6*cos(t*3)):
                d.glow(0,-43,238,gold,.8)
                d.path([(-46,-38),(5,-166+14*sin(3*t)),(49,-38)],gold)
                d.dot(1,-39,48,gold)
                d.dot(1,-27,25,paper)
        elif name=='chair':
            with d.group(0,41,1,7*sin(t)*(1-q)):
                for i in (-1,1):
                    d.line(139*i,-245,181*i,185,shade,31)
                    d.line(122*i,12,84*i,184,ink,20)
                d.rect(-167,-249,334,72,red,9)
                d.rect(-176,-6,352,39,red,6)
                for i in range(5):d.rect(-112+i*52,-187,17,194,shade)
        elif name=='sprout':
            h=147-330*u
            d.line(0,150,0,h,ink,14)
            for i in range(4):
                w=(1-2*(i%2))*(.24+.76*ease(q*1.46-i*.13))
                with d.group(0,h+i*72,.94,4*sin(t+i)):
                    d.path([(0,0),(47*w,-91),(200*w,-105),(149*w,-24),(41*w,4)],blue if i%2 else shade)
                    d.line(0,0,134*w,-76,gold,4)
            d.path([(-115,99),(115,99),(82,235),(-82,235)],red)
            d.rect(-132,85,264,42,gold,9)
        elif name=='balloon':
            with d.group(-99+198*u,80-160*u,.83,7*cos(t)):
                for i in (-1,1):d.line(i*102,32,i*39,191,ink,8)
                d.rect(-61,168,122,77,shade,12)
                d.dot(0,-92,181,red)
                d.path([(-159,-7),(-49,113),(49,113),(159,-7)],red)
                d.path([(0,-273),(-81,-212),(-101,-91),(-49,31),(0,113),(49,31),(101,-91),(81,-212)],gold)
                d.rect(-66,94,132,18,ink)
        else:raise KeyError(name)

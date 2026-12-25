"""Downline. The clock hand tells us where to look."""
from math import sin, pi
from rt.press import INK, RED, IVORY, camera, cut, finish, ramp, wire, bloom
from rt.core import FPS

SHOTS = [('Watch',0,33,['eye']), ('Platform',33,120,['roofs'])]
MOMENTS = [0.17,1.0,1.47,2.3,2.91,3.47]

def clock(d,x,y,r,t):
    with d.group(x,y,r/300):
        d.dot(0,0,304,INK)
        d.dot(0,0,276,IVORY)
        d.dot(0,0,262,INK,edge=3)
        for i in range(60):
            with d.group(angle=i*6):
                d.rect(-7 if i%5==0 else -2,-254,14 if i%5==0 else 4,38 if i%5==0 else 18,INK)
        d.line(-118,-75,0,0,INK,25)
        d.line(0,0,146,-99,INK,14)
        with d.group(angle=-52+23*ramp(t,.16,.25)+29*ramp(t,.79,.90)):
            d.rect(-10,-54,20,227,RED)
            d.path([(-39,154),(0,221),(39,154)],RED)
        d.dot(0,0,24,RED)
        d.dot(0,0,8,IVORY)

def watch(d,t):
    d.rect(0,0,1600,900,IVORY)
    cut(d,'eye',284+22*t,276,1120,pin=(.611,.485),angle=-6,shadow=20)
    d.text("WHERE’S",76,586,119,INK,800,'left')
    d.text('THE TRAIN?',70,728,119,INK,800,'left')
    clock(d,1200,360,368+20*t,t)

def train(d,x,y,t):
    # Lamp and head car move as one. All carriage joints have separate bogies.
    with d.group(x,y):
        d.path([(-30,-93),(1800,-243),(1800,0),(-30,-60)],IVORY,a=.52*ramp(t,2.33,2.55))
        for j in range(4):
            u=-j*565
            with d.group(u,0):
                d.rect(-576,-71,70,29,IVORY)
                for w in (-473,-410,-122,-59):
                    d.dot(w,-23,24,IVORY)
                    d.dot(w,-23,11,INK)
                if j==0:
                    d.path([(-540,-34),(-540,-250),(-145,-250),(-100,-235),(-10,-135),(0,-97),(0,-45),(-28,-34)],RED)
                    d.path([(-150,-211),(-112,-211),(-39,-130),(-150,-130)],INK)
                    d.line(-137,-202,-120,-202,IVORY,6)
                else:
                    d.rect(-540,-250,542,216,RED,18)
                d.line(-521,-87,-39,-87,IVORY,9)
                for k in range(4 if j==0 else 5):
                    d.rect(-514+93*k,-205,68,72,IVORY,8)
                    d.rect(-514+93*k,-185,68,5,INK)
        d.dot(-16,-79,19,IVORY)
        bloom(d,(-16,-79),1,98)

def platform(d,t):
    drop=ramp(t,1.65,2.30)
    d.rect(0,0,1600,900,IVORY)
    cut(d,'roofs',800-10*t,244-285*drop,1800,pin=(.5,0),alpha=.39,tint=INK)
    wire(d,(-200,60-415*drop),(1800,28-415*drop),88,5)
    with d.group(0,-452*drop):
        d.rect(1176,-20,48,363,INK)
        d.rect(0,165,670,23,INK)
        d.path([(0,188),(538,188),(0,283)],INK)
        for x in (32,450):
            d.rect(x,188,29,498,INK)
            d.line(x+14,341,x+180,188,INK,17)
        d.rect(195,190,123,123,INK)
        d.text('1',255,250,90,IVORY,800)
        for x in (585,884):
            d.rect(x,597,16,84,INK)
            d.rect(x,503,15,98,INK)
        for y in (510,546,595):
            d.rect(542,y,400,22,INK)
        clock(d,1200,360,158,t)
        d.rect(0,680,1600,750,INK)
        d.rect(0,702,1600,11,IVORY)
        for n in range(0,1600,67):
            d.rect(n,723,50,5,IVORY)
        d.path([(n,798+6*sin(n*1.55)+5*sin(.14*n)+7*sin(.032*n)) for n in range(-4,1610,3)],IVORY,4,.8)
        d.line(0,1228,1600,1228,IVORY,10)
        d.line(0,1243,1600,1243,IVORY,3)
        for h in range(0,1620,96):
            d.rect(h,1244,54,15,IVORY)
        if t>=2.33:
            train(d,-416+1415*(t-2.28),1223,t)
        # Foreground girders move a little quicker than the silhouette.
        for x in (48,1480):
            d.rect(x,813-9*drop,71,470,INK)
            for y in (842,1201):
                d.dot(x+35,y,7,IVORY)

def draw(d,_,shot,i):
    t=(i+shot['start'])/FPS
    if shot['kind']=='Watch':
        watch(d,t)
    else:
        platform(d,t)
    finish(d)

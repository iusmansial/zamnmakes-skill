"""Runnable two-beat timing study. Write a different clue and action for each story."""
from rt.press import INK, RED, IVORY, cut, camera, circle, wire, thread, ramp, finish, wipe
from rt.core import FPS

# Optional transparent PNGs live in this project's plates folder. Add their stems
# to the shot where they appear. Render from local time unless shots are linked.
MOMENTS=[0.3,1.15,1.93,2.26,2.85,3.67]
SHOTS=[('Clue',0,72,[]), ('Wide',72,120,[])]

def detail(d,t):
    d.rect(0,0,1600,900,IVORY)
    d.dot(350,419,251,INK)
    thread(d,(350,419),(1200,360),ramp(t,.38,.98),70*(1-ramp(t,.76,1.15)))
    d.dot(1200,360,38,RED)
    circle(d,1200,360,151,ramp(t,1.08,1.68))
    if t>1.9:wipe(d,ramp(t,1.9,2.4),lambda:wide(d,t))

def wide(d,t):
    d.rect(0,0,1600,900,RED)
    with camera(d,1200,360,1-.15*ramp(t,2,4)):
        d.path([(1110,-120),(1350,-120),(1560,1100),(960,1100)],INK)
        d.path([(1200,360),(-500,750),(-500,1100)],IVORY)
        d.dot(1200,360,38,IVORY)
    wire(d,(-100,590),(1960,830),110,11)

CAMERAS={'Clue':[detail,wide], 'Wide':[wide]}
def draw(d,_,shot,i):
    t=(i+shot['start'])/FPS
    (detail if shot['kind']=='Clue' else wide)(d,t)
    finish(d)

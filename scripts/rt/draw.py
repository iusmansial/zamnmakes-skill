"""Small Skia drawing vocabulary. All coordinates are in a 1600 × 900 stage."""
import math
from functools import lru_cache
from contextlib import contextmanager
import numpy as np
import skia as sk
from .core import ROOT

S=math.sin
C=math.cos
PI=math.pi
def clamp(x):return max(0,min(1,x))
def ease(x):
    v=clamp(x)
    return v*v*(3-2*v)
def pop(x):
    v=clamp(x)-1
    return 1+2.38*v*v*v+1.38*v*v
def lerp(a,b,x):return a+(b-a)*x
def color(c,alpha=1):
    return (int(c,16) if isinstance(c,str) else c)&0xffffff | round(clamp(alpha)*255)<<24

INK='16171E'
BG='0B0B0F'
PAPER='F5F1E9'
WHITE='FCFBF9'
GRAY='ABABB4'
DIM='383841'
GOLD='FFBA44'
GREEN='72D6AF'
RED='FF8165'
BLUE='739CFF'
VIOLET='AD95FF'
BLACK='06060A'

@lru_cache(maxsize=10)
def face(weight):
    f=sk.Typeface.MakeFromFile(str(ROOT/'assets/Manrope.ttf'))
    vp=sk.FontArguments.VariationPosition
    coords=vp.Coordinates([vp.Coordinate(2003265652,weight)])
    return f.makeClone(sk.FontArguments().setVariationDesignPosition(vp(coords)))

@lru_cache(maxsize=320)
def font(size,weight):
    f=sk.Font(face(weight),size)
    f.setSubpixel(True)
    f.setHinting(sk.FontHinting.kNone)
    f.setLinearMetrics(True)
    f.setEdging(sk.Font.Edging.kAntiAlias)
    return f

# Only use cached paints inside Stage. Public paint() remains mutable.
@lru_cache(320)
def _pen(c,a=1,w=0):
    return paint(c,a,w)

def paint(c,a=1,w=0):
    p=sk.Paint(AntiAlias=True)
    if isinstance(c,sk.Shader):
        p.setShader(c)
        p.setAlphaf(clamp(a))
    else:p.setColor(color(c,a))
    if w:
        p.setStrokeWidth(w)
        p.setStyle(sk.Paint.kStroke_Style)
        p.setStrokeCap(sk.Paint.kRound_Cap)
        p.setStrokeJoin(sk.Paint.kRound_Join)
    return p

def grad(x,y,u,v,*colors):
    return sk.GradientShader.MakeLinear([(x,y),(u,v)],[color(c) for c in colors])


class Stage:
    def __init__(self,w,h):
        self.w,self.h=w,h
        self.pix=np.empty((h,w,4),np.uint8)
        self.surface=sk.Surface(self.pix,colorType=sk.ColorType.kBGRA_8888_ColorType)
        self.c=self.surface.getCanvas()
        self.c.scale(w/1600,h/900)
    @contextmanager
    def group(self,x=0,y=0,z=1,angle=0,a=1):
        self.c.save()
        self.c.translate(x,y)
        self.c.scale(max(.0001,z),max(.0001,z))
        if angle:self.c.rotate(angle)
        if a<1:self.c.saveLayerAlpha(None,int(clamp(a)*255))
        try:yield
        finally:
            if a<1:self.c.restore()
            self.c.restore()
    def rect(self,x,y,w,h,c,r=0,a=1,edge=0):
        if w<=0 or h<=0 or a<=0:return
        self.c.drawRoundRect(sk.Rect.MakeXYWH(x,y,w,h),r,r,_pen(c,a,edge) if isinstance(c,(str,int)) else paint(c,a,edge))
    def dot(self,x,y,r,c,a=1,edge=0):
        if r>0 and a>0:self.c.drawCircle(x,y,r,_pen(c,a,edge) if isinstance(c,(str,int)) else paint(c,a,edge))
    def glow(self,x,y,r,c,a=.22):
        shader=sk.GradientShader.MakeRadial((x,y),r,[color(c,a),color(c,a*.27),color(c,0)],[0,.5,1])
        self.dot(x,y,r,shader)
    def line(self,x,y,u,v,c=GRAY,w=2,a=1):
        self.c.drawLine(x,y,u,v,_pen(c,a,w) if isinstance(c,(str,int)) else paint(c,a,w))
    def path(self,points,c,w=0,a=1,closed=False):
        q=sk.Path()
        q.moveTo(*points[0])
        for pt in points[1:]:q.lineTo(*pt)
        if closed or not w:q.close()
        self.c.drawPath(q,_pen(c,a,w) if isinstance(c,(str,int)) else paint(c,a,w))
    def text(self,t,x,y,size,c=WHITE,weight=700,align='center',limit=1450,a=1):
        if a<=0 or not t:return
        t=str(t)
        f=font(size,weight)
        width=f.measureText(t)
        if width>limit:
            f=font(round(size*limit/width,2),weight)
            width=f.measureText(t)
        x-=width*{'center':.5,'right':1,'left':0}[align]
        self.c.drawString(t,x,y+.354*f.getSize(),f,paint(c,a))
    def gem(self,x,y,r,a=1):
        with self.group(x,y,r/100):
            p=sk.Path()
            p.moveTo(0,-100)
            for pts in [(12,-41,41,-12,100,0),(41,12,12,41,0,100),(-12,41,-41,12,-100,0),(-41,-12,-12,-41,0,-100)]:
                p.cubicTo(*pts)
            p.close()
            self.c.drawPath(p,paint(grad(-75,83,72,-85,'FFCE50','58DCB0','3C92FF','8669EE','FF6657'),a))
            self.c.drawPath(p,paint(WHITE,.33*a,1.4))
    def pulse(self,x,y,r,c,t):
        p=t%1
        self.dot(x,y,r*(1+.63*p),c,(1-p)*.42,2)
        self.dot(x,y,r,c)
    def clip(self,x,y,w,h,r=0):
        self.c.clipRRect(sk.RRect.MakeRectXY(sk.Rect.MakeXYWH(x,y,w,h),r,r),doAntiAlias=True)

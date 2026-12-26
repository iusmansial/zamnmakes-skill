"""Ink, camera, cutouts, paper edges and light. Coordinates are on a 1600 x 900 stage."""
from contextlib import contextmanager
from functools import lru_cache
from math import sin, cos, pi, exp, hypot
from pathlib import Path
import numpy as np
import skia as sk
from .core import ASSETS, STYLE
from .draw import ease,clamp,paint,color,grad

INK,RED,IVORY=STYLE['palette']
# Neutral endpoints keep the halftone values independent of the scene inks.
MONOCHROME = ('101010', 'FFFFFF')
SAMPLE=sk.SamplingOptions(sk.FilterMode.kLinear)
TRILINEAR=sk.SamplingOptions(sk.FilterMode.kLinear, sk.MipmapMode.kLinear)

def ramp(t,a,b):
    return ease((t-a)/(b-a))

def pulse(t,at,hold=.15,decay=.18):
    return ramp(t,at-.045,at)*ramp(t,at+hold+decay,at+hold)

@contextmanager
def camera(d,x=800,y=450,z=1,roll=0,dx=0,dy=0):
    """Pivot a camera on the same point in two compositions."""
    with d.group(x+dx,y+dy,z,roll):
        d.c.translate(-x,-y)
        yield

@lru_cache(96)
def plate(file,width,blur=0,shadow=0,tint=None,*,mipmaps=False):
    # Precompose soft shadows, dye and lens blur once. Animate the cached premultiplied plate.
    src=Path(file)
    if not src.suffix:src=ASSETS/'plates'/(str(file)+'.png')
    pic=sk.Image.open(str(src))
    if pic is None:raise ValueError(src)
    w=round(width)
    h=round(w*pic.height()/pic.width())
    margin=round(4*blur+4*shadow+3)
    surface=sk.Surface(w+2*margin,h+2*margin)
    c=surface.getCanvas()
    c.clear(0)
    def draw(dx,dy,sigma,colour=None,a=1):
        brush=sk.Paint(AntiAlias=True)
        if isinstance(colour, tuple) and len(colour)==2:
            # Map luminance onto two printing inks without flattening the photo.
            matrix=[]
            for i in (0,2,4):
                lo,hi=(int(c[i:i+2],16)/255 for c in colour)
                matrix.extend([(hi-lo)*k for k in (.2126,.7152,.0722)]+[0,lo])
            brush.setColorFilter(sk.ColorFilters.Matrix(matrix+[0,0,0,1,0]))
        elif colour:brush.setColorFilter(sk.ColorFilters.Blend(color(colour),sk.BlendMode.kSrcIn))
        brush.setAlphaf(a)
        if sigma:brush.setImageFilter(sk.ImageFilters.Blur(sigma,sigma))
        c.drawImageRect(pic,sk.Rect.MakeXYWH(margin+dx,margin+dy,w,h),
                        sk.SamplingOptions(sk.CubicResampler.Mitchell()),brush)
    if shadow:draw(shadow*.62,shadow,shadow*.61,INK,.45)
    draw(0,0,blur,tint)
    image=surface.makeImageSnapshot()
    return (image.withDefaultMipmaps() if mipmaps else image),w,h,margin

def cut(d,file,x,y,width,*,pin=(.5,.5),angle=0,alpha=1,blur=0,shadow=0,tint=None,nominal=None):
    if alpha<=0 or width<=0:return
    if getattr(d,'plates',None) is not None and file not in d.plates:
        raise ValueError(f'List {file!r} in this shot’s art dependencies in SHOTS.')
    scale=d.w/(900 if d.h>d.w else 1600)
    w0=round((nominal or width)*scale)
    from .grade import is_smooth
    filtered=is_smooth() and blur<0.1
    im,w,h,pad=plate(file,max(2,w0),round(blur*scale,1),round(shadow*scale,1),tint,mipmaps=filtered)
    with d.group(x,y,width/w,angle):
        p=sk.Paint(AntiAlias=True)
        p.setAlphaf(clamp(alpha))
        d.c.drawImage(im,-w*pin[0]-pad,-h*pin[1]-pad,TRILINEAR if filtered else SAMPLE,p)

@lru_cache(3)
def grain(w,h,seed=24):
    rng=np.random.default_rng(seed)
    # A single translucent, fixed plate. Avoid temporal noise and lossy codec shimmer.
    p=np.zeros((h,w,4),dtype='uint8')
    y,x=np.ogrid[:h,:w]
    s=rng.integers(0,13,(h,w),dtype=np.uint8)
    p[:,:,:3]=(s*rng.integers(0,2,(h,w),dtype='uint8'))[:,:,None]
    p[:,:,3]=s+np.maximum(0,((x/w-.5)**2+(y/h-.5)**2)*69-9).astype('uint8')
    return sk.Image.fromarray(p,colorType=sk.kBGRA_8888_ColorType,alphaType=sk.kPremul_AlphaType)

def finish(d):
    d.c.save()
    d.c.resetMatrix()
    d.c.drawImage(grain(d.w,d.h),0,0)
    d.c.restore()

def wire(d,a,b,sag,stroke,ink=INK):
    x,y=a
    u,v=b
    p=sk.Path()
    p.moveTo(x,y)
    p.quadTo((x+u)/2,(y+v)/2+sag*2,u,v)
    d.c.drawPath(p,paint(ink,1,stroke))

def circle(d,x,y,r,q,col=RED):
    if q<=0:return
    pts=[]
    for i in range(1+int(138*clamp(q))):
        a=i*.053-.8
        u=r*(1+.012*sin(19*a)+.019*sin(3*a))*(1-i*.00069)
        pts.append((x+cos(a)*u,y+sin(a)*u*.77-u*.17*cos(a)))
    if len(pts)>1:
        d.path(pts,col,5.8)
        d.path([(x+sin(i)*1.7,y-4) for i,(x,y) in enumerate(pts)],col,1.8,.78)

def thread(d,origin,target,q,tension=0,weight=6):
    """Draw cord from a pin and let it go taut."""
    if q<=0:return
    x,y=origin
    u,v=target
    pts=[]
    for j in range(101):
        p=j*clamp(q)/100
        pts.append((x+(u-x)*p,y+(v-y)*p+sin(pi*p)*tension+.68*sin(13.4*j)))
    d.path([(x+1,y+3) for x,y in pts],INK,weight+1,.32)
    d.path(pts,RED,weight)
    d.path([(x,y-1) for x,y in pts],IVORY,.95,.5)
    for i in range(1,100,2):
        px,py=pts[i]
        d.line(px-1.5,py-2,px+1.5,py+2,INK,.85,.41)

def wipe(d,q,draw,slant=-.3):
    """Expose the complete incoming scene behind a travelling rough edge."""
    if q<=0:return
    if q>=1:
        draw()
        return
    x=-460+2520*clamp(q)
    pts=[(x+slant*(v-450)+6*sin(.16*v)+4*sin(1.45*v)+13*sin(.036*v)+sin(v*.74)*3,v)
         for v in range(-10,915,3)]
    p=sk.Path()
    p.moveTo(-640,-15)
    for u,v in pts:p.lineTo(u,v)
    p.lineTo(-640,926)
    p.close()
    d.path([(u+15,v+4) for u,v in pts],INK,32,.22)
    d.c.save()
    try:
        d.c.clipPath(p,doAntiAlias=True)
        draw()
    finally:d.c.restore()
    d.path(pts,IVORY,10)
    d.path([(u+6*sin(v),v) for u,v in pts],IVORY,3,.82)

def motes(d,t,count=20,ink=IVORY,a=.29):
    for j in range(count):
        k=(j*.618)%1
        x=(267*j+t*(27+26*k))%1650
        y=(j*427+21*sin(t*1.4+j)-t*(9+19*k))%925
        d.line(x,y,x+2+4*k,y+3*sin(t+j),ink,1.3+k,a*(.62+.38*cos(1.6*t+j)))

def bloom(d,pt,power,size=105):
    if power<=.001:return
    x,y=pt
    d.glow(x,y,size*1.35,IVORY,.43*power)
    d.glow(x,y,size*.66,'FFF8DA',.88*power)
    d.dot(x,y,size*.12*power,'FFFBF1',power)
    for j in range(4):
        a=j*pi/4
        r=size*power*(.59 if j%2 else .91)
        d.line(x-r*cos(a),y-r*sin(a),x+r*cos(a),y+r*sin(a),'FFFEF6',1.5,.72*power)

def beam(d,source,target,width,energy,t):
    if energy<=.001:return
    x,y=source
    u,v=target
    length=hypot(u-x,v-y)
    nx,ny=(y-v)/length,(u-x)/length
    for k,alpha in [(1.22,.08),(1.06,.19),(1,.94)]:
        r=k*width*(.55+.45*energy)
        d.path([(x,y),(u+nx*r,v+ny*r),(u-nx*r,v-ny*r)],IVORY,a=energy*alpha)
    for j in range(26):
        f=.1+.88*((.618*j+t*.27)%1)
        h=width*.9*f*sin(19*j+.6*t)
        d.dot(x+(u-x)*f+h*nx,y+(v-y)*f+h*ny,1.8,INK,.22*energy)
    bloom(d,source,energy,105)

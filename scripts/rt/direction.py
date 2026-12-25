"""Editable art direction for timing studies. Score and shot decisions remain local data."""
import re
from .core import digest
from math import sin, cos, pi
from .draw import ease
from .printshop import palette, transition, effect, action

# Palette pair, music, vocabulary and a shot idea grounded in the subject.
TREATMENTS = {
    'report': ('news','brass','bulletin','news election council report policy vote public city budget strike',
               'Start where the decision lands. Cut from a dated document to a street-level consequence.'),
    'science': ('arctic','lagoon','current','energy space system light orbit heat model data machine planet ai robot chip',
                'Separate the working parts. Run the mechanism once slowly and replay at the scale of the consequence.'),
    'archive': ('brass','clay','ink','archive century revolution document history war king letter photograph newspaper',
                'Register two dates in the same frame. Let a detail in the older plate survive the change of era.'),
    'journey': ('mesa','lagoon','saffron','desert road train miles travel market kitchen food coast journey town bridge',
                'Pass close to a foreground landmark and emerge at the destination. Preserve the direction of travel.'),
    'memory': ('fig','mesa','tide','remember father dad mother daughter house little years family boy girl friend home childhood',
               'Stage a small gesture at child height. Return with an adult understanding of the same space.'),
    'natural': ('orchard','marine','pond','forest tree water sea ocean garden river habitat flower bird fish whale animal',
                'Follow the movement of one living thing into a wider habitat. Restore its scale against a landmark.'),
    'mystery': ('violet','brass','fault','disappear missing found secret theft mystery hidden witness why vanished',
                'Hold two plausible causes in separate planes. Move the obstruction only when the evidence changes.'),
    'scale': ('marine','afterhours','strata','universe galaxy earth star moon gravity horizon million billion mountain',
              'Anchor a familiar size, pull out in steps, then return to the spectator. Mark any change in units.'),
    'sport': ('afterhours','news','relay','race speed record win car runner bike sport match lap engine game',
              'Hold the moving subject steady and let foreground markers accelerate. Cut on impact to the result.'),
    'play': ('lagoon','fig','mischief','joke funny surprise trick laugh silly comedy toy mistake',
             'Give the viewer time to predict the next movement. Delay the third repetition and change its direction.'),
    'loss': ('clay','arctic','dusk','grief absence loss goodbye funeral gone last empty death',
             'Build the original space first. On the return let an absence interrupt a familiar action.'),
    'change': ('afterhours','orchard','lantern','future invention build new team change hope first finally design',
               'Seed the earlier constraint in the foreground. Repeat the action after the change and let it succeed.')
}

# An agent can replace any of these studies. Each selection carries an alternative blocking.
STAGING = {
    'portal':'Look through a real opening. Pull back until its owner enters the composition.',
    'frieze':'Move laterally past three depth planes. Use a near edge as the cut.',
    'ledger':'Let the relevant source fill the frame. Expose one piece of evidence at a time.',
    'crosscut':'Compare two viewpoints on a single action. Let one side take over on the decisive word.',
    'constellation':'Reveal the relationships between separate pieces, then isolate the outlier.',
    'monument':'Make a small consequence enormous against one point of reference.',
    'contact':'Show before, action and aftermath in staggered exposures. Hold the unexpected frame.',
    'silhouette':'Animate the shadow before revealing the object that casts it.',
    'horizon':'Pull through a foreground shape to a wide location. Leave the horizon readable.',
    'cutaway':'Open the outer layer of the object and reveal the mechanism operating beneath it.',
    'type':'Let one essential word change scale on the breath. Save the rest for captions.',
    'trace':'Let a visible line follow a real route or physical connection.'
}

ROLES = {
    'plant':'portal monument frieze silhouette',
    'trace':'frieze cutaway contact horizon ledger',
    'question':'silhouette portal crosscut type',
    'turn':'crosscut contact silhouette cutaway',
    'witness':'contact frieze portal horizon',
    'scale':'monument constellation cutaway ledger',
    'echo':'contact portal frieze silhouette',
    'answer':'horizon monument portal crosscut'
}

def treatment(text, requested):
    if requested != 'auto':
        return requested
    words=set(re.findall(r"[a-z]+",text.lower()))
    scores={k:len(words.intersection(row[3].split())) for k,row in TREATMENTS.items()}
    return max(scores,key=scores.get) if any(scores.values()) else 'change'

def propose(line, role, index, recent, film, variant):
    scene=treatment(line,'auto')
    subject=scene if scene!='change' else film
    pool=ROLES[role].split()
    if re.search(r'\b(route|path|connect|river|track|map|trail)\b',line,re.I):
        pool.insert(0,'trace')
    if re.search(r'\b(inside|under|through|beneath)\b',line,re.I):
        pool.insert(0,'cutaway')
    seed=int(digest([line,index,film])[:7],16)+variant
    choices=[k for k in pool if k not in recent[-3:]] or [k for k in pool if k not in recent[-1:]]
    layout=choices[seed%len(choices)]
    alternate=next(k for k in reversed(pool) if k!=layout)
    recent.append(layout)
    moves=['push-near','pull-far','crane-far','track-near','arc-far','drift-near','settle-far']
    move=moves[seed%len(moves)]
    transitions={
        'journey':'breaker pleats pages','natural':'cloudbank vine spill','memory':'bristles spill sunrise',
        'archive':'sprockets rake pages','science':'facets halftone aperture','scale':'sunrise turbine ripples',
        'sport':'rake notches shards','play':'checker starburst weave','report':'pages pleats weave',
        'mystery':'aperture spill sprockets','change':'bristles facets turbine','loss':'cloudbank sunrise pages'
    }
    choices=transitions[subject].split()
    transition=choices[seed%len(choices)]
    if index==0 or (index%3==1 and role!='turn'):transition='cut'
    ambient={'natural':'fireflies','scale':'meteor','journey':'sand','archive':'grainfall','sport':'streaks',
             'science':'sparkle','memory':'sunbeams','play':'confetti','report':'grainfall','mystery':'sunbeams',
             'change':'sparks','loss':'petals'}[subject]
    if re.search(r'\b(sea|ocean|water|reef|whale|dive)\b',line,re.I):ambient='bubbles'
    gesture={'natural':'drift','journey':'glide','memory':'cradle','archive':'land',
             'report':'hinge','science':'float','scale':'float','sport':'skid','play':'toss',
             'mystery':'tremor','change':'glide','loss':'drift'}[subject]
    if ambient=='bubbles':gesture='buoy'
    if re.search(r'\b(bird|wings|butterfly|leaves)\b',line,re.I):gesture='flutter'
    if layout in ('ledger','type') or index%4==2:gesture=None
    return dict(layout=layout,move=move,reveal=transition,effect=ambient,gesture=gesture,
                direction=STAGING[layout]+' '+TREATMENTS[subject][4],
                alternate=STAGING[alternate])

def contact(line, transition, role, at):
    """Prefer the sound of the pictured material to an editorial accent."""
    words=set(re.findall('[a-z]+',line.lower()))
    for names,key,sync in (
        ('coin coins cash money','prop-handle-coins',.147),
        ('page book letter diary journal','prop-book-open',.018),
        ('latch door lock','prop-metal-latch',.043),
        ('step steps walked footstep','prop-footstep-3',.02),
        ('chop cut knife','prop-chop',.05),
        ('pot stove pan','prop-metal-pot-1',.091),
        ('camera photo photograph','scene-camera',.316),
        ('bird wings pigeon birds','scene-pigeons',.839),
        ('brush paint painted painting','scene-brush',.681),
        ('robot chip digital data','prop-power-up-4',.138)):
        if words.intersection(names.split()):
            return dict(file=key,sync=sync,at=at,db=-23)
    sounds={'bristles':('scene-brush',.681),'sprockets':('scene-filmstop',.082),
            'pages':('prop-book-open',.018),'shards':('scene-sub',.095),
            'facets':('prop-phase-jump-1',.122),'aperture':('scene-camera',.316),
            'starburst':('scene-glass',.374),'weave':('scene-pass',.437),
            'rake':('scene-pass',.437),'notches':('prop-metal-latch',.043)}
    if transition in sounds:
        key,sync=sounds[transition]
        return dict(file=key,sync=sync,at=at,db=-26)
    if role=='turn':return dict(file='scene-sub',sync=.095,at=at,db=-23)

def bed_events(score, seconds):
    """Build an editable cue sheet with overlapping tails and room for the last beat."""
    if score=='none':return []
    duration=20 if score=='tide' else 32
    events=[]
    start=0
    while start<seconds:
        end=min(seconds,start+duration)
        events.append(dict(file='score-'+score,bus='score',at=start,trim=[0,end-start],db=-21,
                           fade=[.5 if start==0 else 1.6,min(1.6,(end-start)*.32)]))
        if end==seconds:break
        start=end-1.6
    return events

def layers(folder,key):
    """Collect numbered rear, action and occlusion plates in paint order."""
    prefix=folder/'plates'
    found=sorted(prefix.glob(key+'-*.png'))
    main=prefix/(key+'.png')
    if main.is_file():found.insert(0,main)
    return [f.stem for f in found]

def board_scene(d,shot,q,*,colors,layout,move,reveal,overlay,label,diagram,gesture=None):
    """Editable blocking. Each source may have any number of registered layers."""
    from . import motion
    from .press import cut,ramp,thread
    ink,paper,signal,second,light,shadow=palette(colors)
    u=ease(q)
    dark=layout in ('portal','silhouette','horizon','constellation')
    bg,fg=(ink,paper) if dark else (paper,ink)
    d.rect(0,0,1600,900,shadow)
    def subject(x,y,size,angle=0):
        plates=shot['art']
        if not plates:
            with d.group(x,y,size/1100,angle):
                if layout in ('cutaway','constellation','trace'):
                    motion.diagram(d,diagram,q,center=(0,0),size=.8)
                else:
                    # Paper silhouettes mark the planes until the artist supplies plates.
                    with motion.move(d,move,q,(0,0)):
                        d.dot(0,-70,196,fg)
                        d.path([(-324,228),(-56,-85),(80,-16),(360,228)],fg)
                        d.path([(-152,-155),(128,-170),(155,35),(-122,42)],signal)
                        d.dot(42,-71,44,light)
            return
        for j,key in enumerate(plates):
            depth=j/max(1,len(plates)-1)
            with motion.move(d,move,q,(x,y),depth=.18+.86*depth):
                if gesture and j==(len(plates)-1)//2:
                    with action(d,gesture,q,(x,y),amount=.5):
                        cut(d,key,x,y,size,angle=angle,shadow=5+9*depth)
                else:
                    cut(d,key,x,y,size,angle=angle,shadow=5+9*depth)
    def draw():
        d.rect(0,0,1600,900,bg)
        x,y=800,454
        title=(795,765)
        if layout=='portal':
            d.dot(920,443,415,signal)
            with d.group():
                d.clip(566,84,725,725,360)
                d.rect(540,82,820,790,light)
                subject(923,432,870)
            title=(349,680)
        elif layout=='frieze':
            for j in range(8):
                d.rect(j*312-450*u,118,236,610,second if j%2 else light)
            subject(753,435,985)
            d.rect(-195+235*u,0,138,900,ink)
        elif layout=='ledger':
            for j in range(3):
                with d.group(800,390,1,(-10+j*5)*(1-.39*u)):
                    d.rect(-489,-301,980,592,[shadow,light,paper][j],edge=5 if j==2 else 0)
            subject(801,400,845)
            d.rect(441,695,718*u,18,signal)
        elif layout=='crosscut':
            x=440+700*u
            d.path([(0,0),(x+260,0),(x-180,900),(0,900)],second)
            subject(427,406,655,-5)
            subject(1178,419,644,5)
        elif layout=='constellation':
            for i in range(11):
                a=i*2*pi/11+.71*u
                d.dot(800+595*cos(a),410+303*sin(a),15+i*2,signal if i==4 else light)
            subject(800,389,760)
        elif layout=='monument':
            d.path([(457,890),(770,0),(1365,0),(1096,890)],second)
            subject(929,378,1200)
            title=(478,733)
        elif layout=='contact':
            for j in range(3):
                with d.group(282+518*j,422+57*sin(4*j)-72*ramp(q,j*.14,j*.14+.26),1,4*j-4):
                    d.rect(-234,-243,468,520,[second,signal,light][j])
                    d.clip(-221,-228,442,486)
                    subject(0,0,515+j*105,j*7)
        elif layout=='silhouette':
            d.path([(495-155*u,0),(984,0),(1560,900),(210,900)],second)
            d.dot(791,384,284,light)
            subject(840,375,877)
        elif layout=='horizon':
            d.dot(1167,290-71*u,154,light)
            for j,c in enumerate((shadow,second,signal)):
                y=450+j*140
                d.path([(-20,y+32),(650-115*u,y-180),(1660,y+67),(1620,920),(-20,920)],c)
            subject(711,412,886)
        elif layout=='cutaway':
            subject(800,393,870)
            for side in (-1,1):
                x=800+side*(315+387*u)
                d.rect(x-303,95,606,525,second if side==1 else signal)
        elif layout=='type':
            d.rect(0,217,1600,430,light)
            subject(1091,401,670)
            title=(541,449)
        elif layout=='trace':
            thread(d,(195,600),(1262,228),ramp(q,0,.73),84,9)
            subject(752,450,738)
        else:raise KeyError(layout)
        effect(d,overlay,q,colors=colors,alpha=.39,density=.6)
        x,y=title
        d.rect(x-314,y-56,628,112,bg)
        d.text(label,x,y,74,fg,800,limit=586)
    if reveal=='cut':draw()
    else:transition(d,reveal,(1+q*(shot['frames']-1))/min(13,shot['frames']*.3),draw,edge=signal)

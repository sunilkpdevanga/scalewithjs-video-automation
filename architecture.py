"""Narration-selected, perspective-projected 3D system diagrams."""
import math
from functools import lru_cache
import subprocess
from pathlib import Path

# Nodes are ordered from the far row to the near row. Directed edge tuples
# describe real traffic, never a Redis-to-database automatic refresh.
CYAN=(75,216,255)
GREEN=(85,248,180)
RED=(255,103,76)
AMBER=(255,191,81)
GRAY=(105,127,151)
TAGS={
 'retry':['exponential backoff','retry with jitter'],
 'replica':['read replica','read replicas'],
 'limit':['rate limiter','rate limiting'],
 'hit':['cache hit','cached response','served from cache','redis holds'],
 'burst':['cache stampede','duplicate queries','database overload','without coordination'],
 'single':['request coalescing','single flight','coalesce requests','one shared fetch'],
 'lock':['distributed lock','lock holder','across instances'],
 'balance':['load balancer','load balancing','round robin'],
 'jobs':['message queue','job queue','asynchronous workers','queue consumers'],
 'edge':['content delivery network','cdn','edge cache']
}
def graph(kind, props=None):
    nodes={}
    edges=[]
    def row(y,items,style,color):
        for n,label in enumerate(items):
            x=(n-(len(items)-1)/2)*(2.54 if len(items)==3 else 3.3)
            nodes[label]=(x,y,style,color)
    def link(a,b,color):
        edges.append((a,b,color))
    apps=['API 1','API 2','API 3']
    if kind=='story':
        (problem, problem_prop), (mechanism, mechanism_prop), (response, response_prop) = props
        row(-3.45,[problem],problem_prop,RED)
        row(0,[mechanism],mechanism_prop,AMBER)
        row(3.06,[response],response_prop,GREEN)
        link(problem,mechanism,AMBER)
        link(mechanism,response,GREEN)
    elif kind in ('hit','burst','single','lock'):
        hot=kind=='burst'
        shared=kind in ('single','lock')
        if kind=='hit':
            row(3.06,['Redis','DB idle'],'disk',CYAN)
            nodes['DB idle']=(*nodes['DB idle'][:3],GRAY)
        else:
            row(3.06,['Database'],'disk',RED if hot else GREEN)
        if shared:
            apps=['Wait 1','Lock holder' if kind=='lock' else 'Leader','Wait 2']
        row(0,apps,'server',RED if hot else CYAN)
        row(-3.45,['Clients'],'clients',CYAN)
        for i,app in enumerate(apps):
            link('Clients',app,CYAN)
            if kind=='hit':
                link(app,'Redis',CYAN)
            elif hot or i==1:
                link(app,'Database',RED if hot else GREEN)
            else:
                nodes[app]=(*nodes[app][:3],AMBER)
        if shared:
            nodes[apps[1]]=(*nodes[apps[1]][:3],GREEN)
    elif kind in ('balance','jobs'):
        queue=kind=='jobs'
        source='Producer' if queue else 'Clients'
        middle='Queue' if queue else 'Balancer'
        row(-3.45,[source],'clients',CYAN)
        row(0,[middle],'disk' if queue else 'server',AMBER)
        row(3.06,apps if not queue else ['Worker 1','Worker 2','Worker 3'],'server',GREEN)
        link(source,middle,CYAN)
        for node in list(nodes)[2:]:
            link(middle,node,GREEN)
    elif kind=='retry':
        row(-3.45,['Clients'],'clients',CYAN)
        row(0,['Retry timer'],'server',AMBER)
        row(3.06,['API'],'server',GREEN)
        link('Clients','Retry timer',CYAN)
        link('Retry timer','API',GREEN)
    elif kind=='replica':
        row(-3.45,['API'],'server',CYAN)
        row(0,['Primary'],'disk',AMBER)
        row(3.06,['Replica A','Replica B'],'disk',GREEN)
        link('API','Primary',AMBER)
        for replica in ['Replica A','Replica B']:
            link('Primary',replica,GREEN)
            link('API',replica,CYAN)
    elif kind=='limit':
        row(-3.45,['Clients'],'clients',CYAN)
        row(0,['Rate limiter'],'server',AMBER)
        row(3.06,['API','Rejected'],'server',GREEN)
        nodes['Rejected']=(*nodes['Rejected'][:3],RED)
        link('Clients','Rate limiter',CYAN)
        link('Rate limiter','API',GREEN)
        link('Rate limiter','Rejected',RED)
    elif kind=='edge':
        row(3.06,['Origin'],'server',AMBER)
        row(0,['Edge A','Edge B','Edge C'],'disk',GREEN)
        row(-3.45,['Clients'],'clients',CYAN)
        for node in ['Edge A','Edge B','Edge C']:
            link('Origin',node,AMBER)
            link(node,'Clients',GREEN)
    else:
        raise ValueError('No topology: '+kind)
    return nodes,edges

def select(events,cues,topic):
    """Preserve narrative footage. Switch only on explicit design concepts."""
    import re
    enabled=topic.get('architecture',True)
    if not enabled:
        return
    for event in events:
        if event['shot'] not in {'aisle','cache','miss','load','share','recover','architecture'}:
            continue
        phrase=' '.join(w for _,_,group in cues for a,b,w in group
                        if event['start']<=a<event['end']).casefold()
        phrase=' '.join(re.findall(r'\w+',phrase))
        kind=event.get('topology')
        if not kind:
            matches=[(len(tag),k) for k,tags in TAGS.items() for tag in tags
                     if ' '+tag+' ' in ' '+phrase+' ']
            if matches:
                kind=max(matches)[1]
        if kind:
            nodes,_=graph(kind,event.get('props'))
            # Track the actual spoken noun, independent of the sentence length.
            focus=[]
            for _,_,group in cues:
                for at,_,word in group:
                    if not event['start']<=at<event['end']:
                        continue
                    noun=re.sub('[^a-z]','',word.lower()).rstrip('s')
                    if len(noun)<3:
                        continue
                    hits=[label for label in nodes if noun in
                          [part.rstrip('s') for part in label.lower().split()]]
                    if hits:
                        focus.append([round(at,4),hits])
            if focus:
                event['focus']=focus
            event.update(shot='architecture',topology=kind)

def tint(c,f):
    return tuple(min(255,int(k*f)) for k in c)

@lru_cache(maxsize=4)
def backdrop(theme=None):
    from PIL import Image
    import numpy as np
    y,x=np.ogrid[:1920,:1080]
    light=np.exp(-((x-517)/662)**2-((y-927)/674)**2)
    if theme:
        from visual_theme import PALETTES
        base,accent,_,_=PALETTES[theme]
        return Image.fromarray(np.stack([np.clip(255*(b*.55+a*.32*light),0,255) for b,a in zip(base,accent)],axis=2).astype('uint8'))
    return Image.fromarray(np.stack([5+10*light,10+24*light,22+36*light],axis=2).astype('uint8'))

@lru_cache(maxsize=8)
def font(size):
    from PIL import ImageFont
    return ImageFont.truetype('DejaVuSans-Bold.ttf',size)

def packet_progress(kind,src,dst,u,index):
    if kind=='retry':
        return u/.27 if src=='Clients' else (u-.63)/.34
    if kind=='replica':
        if dst=='Primary':
            return u/.22
        if src=='Primary':
            return (u-.22)/.31
        return (u-.54-.09*(index%3))/.27
    if kind=='limit':
        phase=(2*u)%1
        if src=='Clients':
            return phase/.44
        if (dst=='Rejected') != (u>=.5):
            return -1
        return (phase-.44)/.54
    return (u*2.25+index*.21)%1

def render_frame(kind,u,focus=(),angle=None,props=None,theme=None):
    from PIL import ImageDraw,Image,ImageFilter,ImageChops
    nodes,edges=graph(kind,props)
    if theme:
        from visual_theme import accent
        color=tuple(round(v*255) for v in accent(theme))
        nodes={k:(x,y,style,color if c==CYAN else c) for k,(x,y,style,c) in nodes.items()}
        edges=[(a,b,color if c==CYAN else c) for a,b,c in edges]
    canvas=backdrop(theme).copy()
    draw=ImageDraw.Draw(canvas)
    bloom=Image.new('RGB',(360,640))
    glow=ImageDraw.Draw(bloom)
    theta=.21*math.sin((u-.5)*2.5) if angle is None else angle
    ca,sa=math.cos(theta),math.sin(theta)
    def project(x,y,z=0):
        h=x*sa+y*ca
        r=(1870+60*u)/(15+.665*h-.747*z)
        return (round(525+r*(x*ca-y*sa)),round(911-r*(.747*h+.665*z)))
    def path(points,color,width=3,bright=False):
        p=[project(*v) for v in points]
        draw.line(p,fill=color,width=width,joint='curve')
        if bright:
            glow.line([(a//3,b//3) for a,b in p],fill=color,width=max(3,width//3+2))
    def face(points,color):
        draw.polygon([project(*v) for v in points],fill=color)
    def solid(x,y,z,w,d,h,c):
        corners=[(x+i*w/2,y+j*d/2) for i,j in [(-1,-1),(1,-1),(1,1),(-1,1)]]
        top=[(*a,z+h) for a in corners]
        for i in (1,3,0,2):
            a,b=corners[i],corners[(i+1)%4]
            face([(*a,z),(*b,z),(*b,z+h),(*a,z+h)],tint(c,[.52,.34,.22,.36][i]))
        face(top,c)
        path(top+[top[0]],tint(c,1.32),2)
    def disk(x,y,z,c):
        def ring(height):
            return [(x+.83*math.cos(i*math.pi/32),y+.83*math.sin(i*math.pi/32),height) for i in range(65)]
        a,b=ring(z),ring(z+.27)
        for i in range(64):
            if math.sin((i+.5)*math.pi/32+theta)<0:
                face([a[i],a[i+1],b[i+1],b[i]],tint((76,107,142),.42+.58*math.cos(i*.1+1.1)**6))
        face(b,(48,73,107))
        path(b,c,4,True)
    for i in range(-14,15):
        path([(i,-8,0),(i,10,0)],(24,50,73),2)
        path([(-8,i,0),(8,i,0)],(24,50,73),2)
    for k,(src,dst,c) in enumerate(edges):
        x,y,*_=nodes[src]
        a,b,*_=nodes[dst]
        def point(q):
            return (x+(a-x)*q,y+(b-y)*q,.13+.25*math.sin(q*math.pi))
        steps=[point(j/30) for j in range(31)]
        path(steps,(5,14,27),17)
        path(steps,tint(c,.56),5,True)
        # The shared read leaves the leader exactly once. Waiting nodes
        # never issue independent reads.
        once=kind in ('single','lock') and dst=='Database'
        n=3 if kind=='burst' and dst=='Database' else 1
        for j in range(n):
            t=(u-.18)/.48 if once else ((u*2.25+k*.21+j/n)%1 if n>1 else packet_progress(kind,src,dst,u,k))
            if not 0<t<1:
                continue
            path([point(max(0,t-.13)),point(t)],c,13,True)
            px,py=project(*point(t))
            draw.ellipse((px-8,py-8,px+8,py+8),fill='white')
    labels=[]
    for label,(x,y,style,c) in sorted(nodes.items(),key=lambda n:-n[1][1]):
        if kind=='retry' and label=='Retry timer' and .27<=u<=.63:
            remaining=round(48*(.63-u)/.36)
            if remaining:
                path([(x+1.32*math.cos(j*math.pi/24),y+1.32*math.sin(j*math.pi/24),.08)
                      for j in range(remaining+1)],AMBER,8,True)
        if label in focus:
            for radius in (1.14,1.26):
                path([(x+radius*math.cos(j*math.pi/24),y+radius*math.sin(j*math.pi/24),.08)
                      for j in range(49)],(255,225,108),5,True)
            c=(255,225,108)
        solid(x,y,0,1.86,1.54,.13,(41,66,93))
        solid(x,y,.13,1.72,1.42,.045,c)
        solid(x,y,.175,1.76,1.46,.12,(69,93,122))
        if kind=='story':
            if style=='building':
                solid(x,y,.30,1.28,1.0,1.18,(105,130,158))
                for floor in (.52,.86,1.20):
                    for dx in (-.37,0,.37):
                        solid(x+dx,y-.51,floor,.19,.06,.17,c)
            elif style=='road':
                solid(x,y,.30,1.65,1.26,.09,(45,52,63))
                for dx in (-.53,0,.53):
                    solid(x+dx,y,.40,.27,.09,.02,c)
            elif style=='water':
                for j in (-1,0,1):
                    solid(x,y+j*.35,.31,1.48,.28,.09,CYAN)
                    solid(x+j*.26,y+j*.35,.41,.6,.05,.03,(210,246,255))
            elif style=='phone':
                solid(x,y,.31,.77,1.24,.18,(105,130,158))
                solid(x,y,.50,.62,1.06,.04,c)
            elif style=='power':
                solid(x,y,.31,1.12,.72,.64,c)
                solid(x,y,.96,.42,.45,.17,(181,201,220))
            elif style=='money':
                for level in range(3):
                    disk(x,y,.32+.17*level,AMBER)
            elif style=='vehicle':
                solid(x,y,.31,1.43,.73,.31,c)
                solid(x+.20,y,.62,.70,.64,.33,(120,170,205))
                for dx in (-.45,.45):
                    solid(x+dx,y-.39,.31,.28,.16,.24,(18,26,42))
            elif style=='nature':
                solid(x,y,.31,.18,.18,.64,(141,98,57))
                solid(x,y,.75,.88,.81,.60,GREEN)
        elif style=='disk':
            for j in range(3):
                disk(x,y,.31+.32*j,c)
        elif style=='clients':
            for j in range(-1,2):
                xx=x+j*.54
                solid(xx,y,.32,.48,.98,.11,(138,170,196))
                solid(xx,y,.44,.425,.92,.025,(12,29,52))
                solid(xx,y,.475,.35,.65,.012,tint(c,.75))
        else:
            for j in range(3):
                z=.31+j*.31
                solid(x,y,z,1.44,1.13,.27,(97,127,158))
                path([(x-.62,y-.572,z+.12),(x+.6,y-.572,z+.12)],(9,20,35),12)
                path([(x-.56,y-.58,z+.12),(x+.18,y-.58,z+.12)],c,5,True)
        px,py=project(x,y-.86,0)
        if y>3:
            px,py=project(x,y+.78,1.38)
            py-=36
        labels.append((px,py+26,label.strip(),c))
    canvas=ImageChops.add(canvas,bloom.filter(ImageFilter.GaussianBlur(6)).resize(canvas.size))
    draw=ImageDraw.Draw(canvas)
    for x,y,txt,color in labels:
        f=font(36 if len(txt)<9 else 32)
        w=round(draw.textlength(txt,font=f)/2)+18
        draw.rounded_rectangle((x-w,y-29,x+w,y+29),14,fill=(5,15,27),outline=tint(color,.72),width=2)
        draw.text((x,y-1),txt,font=f,anchor='mm',fill=(239,247,255))
    return canvas

def event_frame(event,t,size=(1080,1920)):
    if event.get("topology")=="mechanism":
        from mechanism_visual import render
        return render(event,t,size)
    from device_view import phone
    u=max(0,min(1,(t-event["start"])/(event["end"]-event["start"])))
    active=next((labels for at,labels in reversed(event.get("focus",[])) if 0<=t-at<1.3),())
    if event.get("active_prop"):active=(event["active_prop"],)
    theme=event.get("theme")
    if event.get("device"):
        result=phone(event["topology"],u,event["device"]=="ready",theme=theme)
    else:
        result=render_frame(event["topology"],u,active,.20*math.sin(t*.49),event.get("props"),theme)
    return result if result.size==size else result.resize(size)

def render_clip(out,events,fps=24):
    jobs=[(e,i) for e in events if e['shot']=='architecture'
          for i in range(math.ceil(e['start']*fps),math.ceil(e['end']*fps))]
    if not jobs:return
    with subprocess.Popen(['ffmpeg','-y','-v','error','-f','rawvideo','-pix_fmt','rgb24',
        '-s','1080x1920','-r',str(fps),'-i','-','-c:v','libx264','-preset','veryfast',
        '-crf','13','-pix_fmt','yuv420p',out/'architecture.mkv'],stdin=subprocess.PIPE) as p:
        for index,(event,frame) in enumerate(jobs,1):
            if index==1 or index%120==0 or index==len(jobs):
                print(f"Architecture frame {index}/{len(jobs)}",flush=True)
            p.stdin.write(event_frame(event,frame/fps).tobytes())
        p.stdin.close()
        if p.wait():raise RuntimeError('Architecture render failed')

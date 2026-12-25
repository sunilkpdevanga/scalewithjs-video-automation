"""Word-triggered relationship graphics with stable, readable trajectories."""
import math


def route(source,target):
    """Curve between object silhouettes; never route through node centers."""
    x,y=source;xx,yy=target
    dx,dy=xx-x,yy-y;length=math.hypot(dx,dy)
    if length<1:return []
    ux,uy=dx/length,dy/length
    # Elliptical object boundary, leaving the headline and labels unobstructed.
    radius=1/math.sqrt((ux/75)**2+(uy/75)**2)
    inset=min(radius,length*.35)
    a=(x+ux*inset,y+uy*inset);b=(xx-ux*inset,yy-uy*inset)
    bend=min(33,length*.14)
    control=((a[0]+b[0])/2-uy*bend,(a[1]+b[1])/2+ux*bend)
    return [((1-q)**2*a[0]+2*(1-q)*q*control[0]+q*q*b[0],
             (1-q)**2*a[1]+2*(1-q)*q*control[1]+q*q*b[1])
            for q in (i/48 for i in range(49))]


def relationships(actions,now):
    """Keep completed relationships visible, deduplicate, never anticipate."""
    unique={}
    for a in actions:
        if a["at"]<=now and a.get("source") and a["source"]!=a["target"]:
            key=(a["source"],a["target"]) if a["directed"] else tuple(sorted((a["source"],a["target"])))
            unique[key]=a
    return sorted(unique.values(),key=lambda a:a["at"])[-4:]


def draw(d,actions,positions,now,accent):
    def shade(f):return tuple(round(c*f) for c in accent)
    for a in relationships(actions,now):
        if a["source"] not in positions or a["target"] not in positions:continue
        points=route(positions[a["source"]],positions[a["target"]])
        if not points:continue
        age=now-a["at"]
        live=age<=1.3
        progress=min(1,age/.55)
        progress=progress*progress*(3-2*progress)
        shown=points[:max(2,1+int(progress*48))] if a["directed"] else points
        if live:
            for w,f in ((17,.12),(11,.27),(6,.65),(2,1)):
                d.line(shown,fill=shade(f),width=w,joint="curve")
        else:d.line(points,fill=shade(.39),width=3,joint="curve")
        if a["directed"]:
            i=min(len(shown)-1,35)
            if i>=2:
                x,y=shown[i];xx,yy=shown[i-2];angle=math.atan2(y-yy,x-xx)
                d.polygon([(x+6*math.cos(angle),y+6*math.sin(angle)),
                           (x+9*math.cos(angle+2.4),y+9*math.sin(angle+2.4)),
                           (x+9*math.cos(angle-2.4),y+9*math.sin(angle-2.4))],fill=accent if live else shade(.55))
            if live:
                k=round(min(1,age/.85)*48)
                x,y=points[k]
                for r,f in ((12,.24),(9,.53)):d.ellipse((x-r,y-r,x+r,y+r),fill=shade(f))
                d.rounded_rectangle((x-6,y-5,x+6,y+5),3,fill=(245,250,255),outline=accent,width=1)
        elif live:
            # Both anchors illuminate: mapping/comparison is not network traffic.
            for i in (round(progress*24),48-round(progress*24)):
                x,y=points[i];d.ellipse((x-4,y-4,x+4,y+4),fill=accent)

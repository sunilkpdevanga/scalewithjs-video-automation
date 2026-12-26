"""Bounded, declarative per-component motion for original model-designed assets."""
import math

SCHEMA={"type":"array","maxItems":4,"items":{"type":"array","minItems":8,"maxItems":8,"items":{"type":"integer"}}}
MODES=("slide","spin","spread")

def attach(parts,raw,scale,bottom,radius):
    if not isinstance(raw,list) or len(raw)>4:raise ValueError("Too many component motions")
    occupied=set()
    for row in raw:
        if not isinstance(row,list) or len(row)!=8 or any(type(v) is not int for v in row):raise ValueError("Malformed component motion")
        first,last,mode,axis,amount,x,y,z=row
        if not (0<=first<=last<len(parts) and last-first+1<len(parts) and mode in range(3) and axis in range(3)
                and max(abs(x),abs(y),abs(z))<=100):raise ValueError("Unsafe component motion group")
        if not (5<=abs(amount)<=360 if mode==1 else 3<=abs(amount)<=65):raise ValueError("Unsafe component motion amount")
        pivot=[x*.01*scale,y*.01*scale,(z*.01-bottom)*scale]
        if mode==1:
            for moving in (True,False):
                if not any((first<=i<=last)==moving and
                           math.sqrt(sum((pivot[k]-p["center"][k])**2 for k in range(3) if k!=axis))<=radius(p)+.025
                           for i,p in enumerate(parts)):raise ValueError("Detached spin joint")
        normalized=amount if mode==1 else round(amount*.01*scale,6)
        if mode!=1 and not .015<=abs(normalized)<=.65:raise ValueError("Normalized translation outside safe motion extent")
        for i in range(first,last+1):
            if (i,mode) in occupied:raise ValueError("Conflicting component motions")
            occupied.add((i,mode))
            parts[i].setdefault("motions",[]).append(dict(mode=MODES[mode],axis="XYZ"[axis],
                amount=normalized,pivot=pivot))
    return parts

def validate_channel(channel):
    if not isinstance(channel,dict) or set(channel)!={"mode","axis","amount","pivot"}:
        raise ValueError("Malformed normalized motion")
    mode=channel["mode"];amount=channel["amount"];pivot=channel["pivot"]
    if mode not in MODES or channel["axis"] not in ("X","Y","Z") or type(amount) not in (int,float) or not math.isfinite(amount):
        raise ValueError("Unknown normalized motion")
    if not (5<=abs(amount)<=360 if mode=="spin" else .015<=abs(amount)<=.65):raise ValueError("Normalized motion outside bounds")
    if not isinstance(pivot,list) or len(pivot)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>10 for v in pivot):
        raise ValueError("Invalid normalized pivot")

def amount_at(channel,events,frame):
    """Replay absolute word-clock action states without resetting between cuts."""
    mode=channel["mode"];level=0.
    for a in events:
        if a["frame"]>frame:break
        q=max(0.,min(1.,(frame-a["frame"])/max(1,a["end"]-a["frame"])))
        q=q*q*(3-2*q)
        if mode=="spin" and a["kind"]=="rotate":level+=q
        elif a["kind"]=="restore":level*=1-q
        elif mode=="slide" and a["kind"] in {"open","close"}:
            level+=((1. if a["kind"]=="open" else 0.)-level)*q
        elif mode=="spread" and a["kind"] in {"disassemble","assemble"}:
            level+=((1. if a["kind"]=="disassemble" else 0.)-level)*q
    return level*channel["amount"]

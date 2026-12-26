"""Replayable physical human motion, shared by planning, renderer and audit.

This is a bounded, original procedural choreography system. No mocap service,
models, or executable generated animation code. All actions use word onsets.
"""
import math

WALK={"walk"}
GRASP={"lift","place"}
HANDHELD={"phone","tablet","watch","chip","semantic_record","custom"}
CONTACT={"tap","scan","verify","open","close","rotate","install","remove","record","process","move","press",*GRASP}

def ease(q):
    q=max(0.,min(1.,q))
    return q*q*(3-2*q)

def fraction(a,frame):
    return max(0.,min(1.,(frame-a["frame"])/max(1,a["end"]-a["frame"])))

def configure_motion(entities,actions,fps):
    """Approach an existing work surface instead of sliding through it.
    Physical targets are scaled and staged before this pass.
    """
    for e in entities.values():
        if e["kind"]!="person":continue
        related=[a for a in actions if a["actor"]==e["id"]]
        contacts=[a for a in related if a.get("contact")]
        first=min((a["frame"] for a in contacts),default=None)
        yaw=e.get("yaw",0.)
        forward=(math.sin(yaw),-math.cos(yaw))
        # A walk before a previously staged interaction approaches the desk.
        approach=[0.,0.]
        for a in related:
            if a["kind"]!="walk":continue
            next_frame=min((b["frame"] for b in related if b["frame"]>a["frame"]),default=a["end"])
            a["end"]=max(a["frame"]+1,min(a["end"],next_frame))
            distance=min(.58,.60*(a["end"]-a["frame"])/fps)
            if first is not None and a["frame"]>=first:
                # Later lateral movement runs alongside the desk rather than
                # through it. Keep trajectory bounded by its physical width.
                direction=(-1.,0.) if sum(b.get("walk_vector",[0.,0.])[0] for b in related if b["frame"]<a["frame"])>=0 else (1.,0.)
                distance=min(distance,.42)
            else:direction=forward
            a["walk_vector"]=[round(direction[i]*distance,6) for i in (0,1)]
            if first is not None and a["frame"]<first:
                for i in (0,1):approach[i]+=a["walk_vector"][i]
        for i in (0,1):e["position"][i]=round(e["position"][i]-approach[i],6)
    # Every grasp is a grounded relationship to a real-scale asset. If the
    # first action is placement, the spoken action implies it starts held.
    for e in entities.values():
        if e["kind"] not in HANDHELD or not e.get("handled_by"):continue
        holders=[a for a in actions if a["target"]==e["id"] and a["actor"]==e["handled_by"] and a.get("contact") and a["kind"] in GRASP]
        held=False
        for i,a in enumerate(holders):
            if i==0 and a["kind"]=="place" and e["first_frame"]==a.get("shot_first"):
                held=True;e["initial_grasp"]=True
            a["grasp"]=True;a["held_before"]=held
            held=a["kind"]=="lift"
            if i+1<len(holders):a["end"]=max(a["frame"]+1,min(a["end"],holders[i+1]["frame"]))
            e["grasp_track"]=True
    # This rig currently supports one persistent grip. Reject incompatible
    # simultaneous lifts rather than silently render a second floating prop.
    holding={}
    for a in actions:
        if not a.get("grasp"):continue
        actor=a["actor"];prior=holding.get(actor)
        if a["kind"]=="lift":
            if prior is not None and prior!=a["target"]:raise ValueError("Overlapping persistent grips require separate hand choreography")
            holding[actor]=a["target"]
        elif prior==a["target"]:holding.pop(actor,None)
        elif prior is not None:raise ValueError("Placement conflicts with persistent grip")

def walk_offset(world,entity,frame):
    out=[0.,0.]
    for a in world["actions"]:
        if a["frame"]>frame:break
        if a["actor"]==entity["id"] and a.get("walk_vector"):
            q=ease(fraction(a,frame))
            for i in (0,1):out[i]+=a["walk_vector"][i]*q
    return tuple(out)

def gait(world,e,frame):
    """Two alternating steps. A supporting foot's world position is fixed.
    Swing foot advances in the travel direction, with physically bounded lift.
    Return local offsets relative to the moving root, not accumulated rotations.
    """
    a=next((a for a in reversed(world["actions"]) if a.get("walk_vector") and
            a["actor"]==e["id"] and a["frame"]<=frame<=a["end"]),None)
    if a is None:return None
    q=fraction(a,frame);travel=ease(q)
    vx,vy=a["walk_vector"];yaw=e.get("yaw",0.);c,s=math.cos(yaw),math.sin(yaw)
    dx,dy=c*vx+s*vy,-s*vx+c*vy
    steps={};pitch={}
    for side,phase in (("l",q*2),("r",q*2-1)):
        u=max(0.,min(1.,phase));foot=ease(u)
        lift=.105*math.sin(math.pi*u)**2
        steps[side]=((foot-travel)*dx,(foot-travel)*dy,lift)
        pitch[side]=.21*math.sin(2*math.pi*u)*math.sin(math.pi*u)
    return dict(action=a,phase=q,feet=steps,pitch=pitch,bob=.037*math.sin(2*math.pi*q)**2,
                sway=.025*math.sin(2*math.pi*q)*math.sin(math.pi*q),
                twist=.11*math.sin(2*math.pi*q)*math.sin(math.pi*q),
                arm=.13*math.sin(2*math.pi*q)*math.sin(math.pi*q))

def grasp(world,e,frame):
    """Return stable held height, actor offset, and reach engagement.
    No pre-onset lift; no reset at a camera cut. On release, the displaced
    position is retained. A later pickup resumes from that same position.
    """
    if not e.get("grasp_track"):return dict(lift=0.,offset=(0.,0.),engagement=0.)
    owner=next((x for x in world["entities"] if x["id"]==e.get("handled_by")),None)
    if owner is None:return dict(lift=0.,offset=(0.,0.),engagement=0.)
    held=bool(e.get("initial_grasp"));level=1. if held else 0.
    engagement=level;offset=[0.,0.]
    start=walk_offset(world,owner,e["first_frame"])
    for a in world["actions"]:
        if a["frame"]>frame:break
        if a["target"]!=e["id"] or not a.get("grasp"):continue
        q=fraction(a,frame)
        if a["kind"]=="lift":
            if not held:
                start=walk_offset(world,owner,a["frame"])
                held=True
            level=1. if a["held_before"] else ease((q-.34)/.58)
            engagement=1. if a["held_before"] else ease(q/.34)
        else:
            level=1-ease(q/.72) if a["held_before"] else ease(q/.24)*(1-ease((q-.30)/.50))
            engagement=1-ease((q-.73)/.27) if a["held_before"] else ease(q/.24)*(1-ease((q-.78)/.22))
            if q>=.72 and held:
                motion=walk_offset(world,owner,a["frame"]+math.ceil(.72*(a["end"]-a["frame"])))
                for i in (0,1):offset[i]+=motion[i]-start[i]
                held=False
    if held:
        now=walk_offset(world,owner,frame)
        for i in (0,1):offset[i]+=now[i]-start[i]
    # Heights chosen to keep hand controls within reach of the same skeleton.
    return dict(lift=.23*level,offset=tuple(offset),engagement=engagement)

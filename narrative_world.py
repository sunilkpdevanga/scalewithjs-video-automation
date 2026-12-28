"""Deterministic real-world staging and physical action clocks.

These are reusable directing rules, not a particular video's shot list.
All subjects/actions originate in the existing literal narration compiler.
One set, object scale, actor position and accumulated transform are kept
for each continuity scope. Rendering and release verification use the
same data with no external asset/model service.
"""
import math

VERSION="physical-story-v1"
from character_motion import CONTACT as CONTACT_KINDS
# Native assets were originally metre-scale exhibit models. Scale only
# objects demonstrably manipulated by a human, and keep that scale across cuts.
HAND_SCALE={"phone":.16,"tablet":.23,"laptop":.27,"watch":.14,"chip":.20,
            "semantic_payment":.26,"semantic_record":.22,"semantic_interface":.40,
            "semantic_energy":.40,"semantic_mechanical":.42,"custom":.22}
ROOMS={"network lab":"data_center","operations center":"operations","domestic interior":"home",
       "clinical lab":"clinic","commerce studio":"retail","mechanical workshop":"workshop",
       "studio":"studio","workbench":"office"}
TRAVEL={"drive","roll","steer","brake"}
def smooth(q):
    q=max(0.,min(1.,q));return q*q*(3-2*q)

def choose_set(layout,entities,actions,plan):
    words={w.casefold() for shot in plan for w,_ in shot.get("words",[])}
    vehicles=[e for e in entities.values() if e["kind"]=="semantic_vehicle"]
    road=bool(vehicles and (words&{"road","street","highway","drives","driving","travels","brakes","steers","navigates"}
             or any(a["kind"] in TRAVEL and a["target"] in {e["id"] for e in vehicles} for a in actions)))
    profile="road" if road else ROOMS.get(layout,"office")
    if not road and words & {"checkout","cashier","merchant","storefront","supermarket"}:
        profile="retail"
    elif not road and words & {"home","livingroom","kitchen","bedroom"}:
        profile="home"
    # An environment is context, not a newly asserted narrated entity.
    # Weather is never inferred for a generic computing or indoor topic.
    wet=road and bool(words&{"rain","rains","raining","wet"})
    return dict(policy=VERSION,kind=profile,wet=wet)

def configure(entities,actions,plan,layout,fps=24):
    style=choose_set(layout,entities,actions,plan)
    used={}
    for e in entities.values():
        if e["kind"]=="semantic_vehicle" and style["kind"]=="road":
            e["physical_scale"]=2.55
            e["position"][2]=.035
            # The road's centre is behind the explanatory lane.
            e["position"][1]=0.
        if e["kind"]=="person":e["yaw"]=0.;e["position"][2]=0.
    for a in actions:
        actor=entities[a["actor"]];target=entities[a["target"]]
        if actor["kind"]!="person" or a["target"]==a["actor"] or a["kind"] not in CONTACT_KINDS:continue
        scale=HAND_SCALE.get(target["kind"])
        if scale is None or style["kind"]=="road":continue
        owner=target.get("handled_by")
        if owner and owner!=actor["id"]:continue
        slots=used.setdefault(actor["id"],[])
        if target["id"] not in slots:
            if len(slots)>=2:continue
            slots.append(target["id"])
        sign=-1 if slots.index(target["id"]) else 1
        x,y,z=actor["position"]
        # Negative-Y device front faces the actor, who therefore faces +Y.
        # Desk lies in front of the character instead of intersecting the body.
        target["handled_by"]=actor["id"]
        target["handled_slot"]=slots.index(target["id"])
        target["physical_scale"]=scale
        target["position"]=[round(x+sign*.26,4),round(y+.40,4),.96]
        actor["yaw"]=math.pi
        a["contact"]=True
    for owner,slots in used.items():
        for eid in slots:entities[eid]["handled_group"]=[owner,*slots]
    # If a component is first introduced with install/attach, hold it offscreen
    # until the narrated installation starts; ordinary already-present objects
    # are not silently hidden. The target stays installed on succeeding cuts.
    for a in actions:
        e=entities[a["target"]]
        if a["kind"]=="install" and a["target"]!=a["actor"] and e["first_frame"]<=a["frame"] and not any(
                x["target"]==e["id"] and x["frame"]<a["frame"] for x in actions):
            # A prior scene that explicitly showed the component wins.
            previous=any(s["stop"]<=a["frame"] and s["first"]<e["first_frame"]+1 and
                         e["id"] in s.get("entity_ids",[]) for s in plan)
            if not previous:e.setdefault("install_frame",a["frame"])
    from character_motion import configure_motion
    configure_motion(entities,actions,fps)
    return style

def progress(frame,a):
    return smooth((frame-a["frame"])/max(1,a["end"]-a["frame"]))

def displacement(world,e,frame):
    """Accumulate actual spatial displacement, never reset at shot boundaries."""
    x=y=z=0.
    for a in world["actions"]:
        if a["frame"]>frame:break
        if a["target"]!=e["id"]:continue
        q=progress(frame,a)
        if e["kind"]=="semantic_vehicle" and world.get("story_set",{}).get("kind")=="road":
            if a["kind"] in {"drive","roll","move","steer"}:
                # Bounded illustrative travel; not a numerical physics claim.
                x+=1.7*q
            elif a["kind"]=="brake":
                x+=.50*(2*q-q*q)
        if a["kind"]=="install" and frame<=a["end"]:z+=.40*(1-q)
        if a["kind"]=="remove" and frame<=a["end"]:z+=.40*q
    from character_motion import walk_offset,grasp
    if e["kind"]=="person":
        dx,dy=walk_offset(world,e,frame);x+=dx;y+=dy
    elif e.get("grasp_track"):
        held=grasp(world,e,frame);x+=held["offset"][0];y+=held["offset"][1];z+=held["lift"]
    return x,y,z

def position(world,e,frame):
    return tuple(a+b for a,b in zip(e["position"],displacement(world,e,frame)))

def contact_point(world,e,frame,kind):
    """Actual local feature coordinates for built-in control surfaces."""
    x,y,z=position(world,e,frame);s=e.get("physical_scale",1.)
    coords={"phone":(0,-.13,.66),"tablet":(0,-.13,.68),
            "laptop":(0,-.32,.18),"watch":(0,-.16,.48),"chip":(0,-.20,.28),
            "semantic_payment":(-.25,-.29,.37),"semantic_interface":(0,-.12,.65),
            "semantic_record":(0,-.32,.30),"semantic_energy":(0,-.15,.66),
            "semantic_mechanical":(0,-.15,.50)}
    dx,dy,dz=coords.get(e["kind"],(0,-.15,.70))
    if kind in {"lift","place","hold"} and e["kind"] in {"phone","tablet","watch"}:
        # Hand approaches the nearer edge of the actual native device.
        dx={"phone":.49,"tablet":.70,"watch":.34}[e["kind"]]*(-1 if e.get("handled_slot",0) else 1)
        dy=-.13;dz=.61
    return x+s*dx,y+s*dy,z+s*dz

def physical_bounds(e,base):
    s=e.get("physical_scale",1.)
    return tuple(s*v for v in base)

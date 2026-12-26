"""Bind the spoken interaction to the device mesh, including across render shards."""
import math
from reaction import storyboard, state, animate, build

DEVICES={"phone","laptop","tablet"}


def bind(plan, entities, fps):
    events=[dict(shot="real_world",spoken=s.get("words",[]),at=s.get("at",s["first"]/fps)) for s in plan]
    current=None
    last=-3
    for i,action in sorted(storyboard(events).items()):
        shot=plan[i]
        if i-last>2:current=None
        local=[entities[key] for key in shot["entity_ids"] if entities[key]["kind"] in DEVICES]
        if local:
            current=next((e for e in local if e["kind"]==action["device"]),local[0])
        elif current is None or i-last>2:
            continue
        else:
            if current["id"] not in shot["entity_ids"]:
                shot["entity_ids"].append(current["id"])
        last=i
        cue=dict(action,device=current["kind"],first=shot["first"],stop=shot["stop"],fps=fps)
        current.setdefault("display_track",[]).append(cue)
        shot["display_id"]=current["id"]
        shot["display_cue"]=cue


def install(e,box,cylinder,paint):
    import bpy
    from mathutils import Vector
    before=set(bpy.context.scene.objects)
    build(box,cylinder,paint)
    # Keep the real chassis, keys and surroundings from the production world.
    for o in set(bpy.context.scene.objects)-before:
        if o.name.startswith(("Phone","Laptop","Backdrop","Studio","Server","Packet")):
            bpy.data.objects.remove(o,do_unlink=True)
            continue
        o["entity_id"]=e["id"]
        o["entity_role"]="screen_art"
        o["local_origin"]=tuple(o.location)
        o["part"]=o.name.split(".")[0]
        for mat in o.data.materials:
            if mat.name.startswith(("Vermilion","Aqua","Sunlight","Snow","Sea glass","Ivory","Error","Sky")):
                node=mat.node_tree.nodes.get("Principled BSDF")
                node.inputs["Emission Color"].default_value=node.inputs["Base Color"].default_value
                node.inputs["Emission Strength"].default_value=1.15
        o.location=Vector(e["position"])


def evaluate(e,frame):
    track=e["display_track"]
    cue=next((c for c in reversed(track) if c["first"]<=frame),track[0])
    t=frame/cue["fps"]
    # Preserve the prior result while the narrator introduces a new outcome.
    if frame>=cue["first"] and t<cue["at"] and cue["action"] not in ("tap","press"):
        index=track.index(cue)
        if index and track[index-1].get("family")==cue.get("family"):
            cue=track[index-1]
    return cue,t,state(cue,t,cue["fps"])


def checkpoints(shot):
    cue=shot.get("display_cue")
    if not cue:return []
    times=[cue["at"],cue.get("light_at",cue["at"])]
    times.extend(t for _,t in cue.get("beats",[])+list(cue.get("reaction_beats",[])))
    return sorted({math.ceil(t*cue["fps"]) for t in times
                   if shot["first"]<=math.ceil(t*cue["fps"])<shot["stop"]})


def prompt(shot,frame):
    cue=shot["display_cue"]
    t=frame/cue["fps"]
    pose=state(cue,t,cue["fps"])
    if "family" in cue:
        detail=cue["family"]+" interface showing "+pose[1]
    else:
        detail="a photo with "+("a bright red heart" if pose[4] else "an outlined heart")
    if cue["action"] in ("tap","press") and abs(t-cue["at"])<.2:
        detail+=(", cursor clicking" if cue["device"]=="laptop" else ", fingertip touching the screen")
    return "a close-up of a "+cue["device"]+" showing "+detail


def place(o,e,sample):
    from mathutils import Vector
    cue,t,pose=sample
    p=Vector(o["local_origin"])
    o.location=p
    animate(o,p,cue,t,pose)
    o.hide_render=o.location.y>2 or o.scale.x<.0001
    if o.hide_render:return
    size,y,z={"phone":(.415,-.065,.59),"tablet":(.53,-.05,.66),"laptop":(.46,.391,.64)}[e["kind"]]
    o.location=Vector(e["position"])+Vector((0,y,z))+size*(o.location-Vector((0,0,1.70)))
    o.scale*=size


def camera(e,frame,cue):
    # A steady, front-facing closeup keeps small state changes legible.
    x,y,z=e["position"]
    laptop=e["kind"]=="laptop"
    z+=.67 if laptop else .6
    y+=.34 if laptop else 0
    distance=3.05 if laptop else 2.58
    u=frame/cue["fps"]
    yaw=.13*math.sin(.91*u)
    distance+=.11*math.cos(.73*u)
    return dict(style="macro",lens=51,target=(x,y,z),
        location=(x+distance*math.sin(yaw),y-distance*math.cos(yaw),z+.21),
        distance=distance,aperture=7.1,entities=[e["id"]])

"""Bind the spoken interaction to the device mesh, including across render shards."""
import math
from reaction import storyboard, state, animate, build

DEVICES={"phone","laptop","tablet"}


def bind(plan, entities, fps):
    events=[dict(shot="real_world",spoken=s.get("words",[]),at=s.get("at",s["first"]/fps)) for s in plan]
    current=None
    last=-3
    recipes=storyboard(events)
    for i,shot in enumerate(plan):
        words=" ".join(w for w,_ in shot.get("words",[]))
        if "message queue" in words and "request" in words:
            recipes.pop(i,None)
    # Lifecycle events are scoped to a single already grounded device; do not
    # steal scenes illustrating transfers or relationships between objects.
    from lifecycle_screen import beats as lifecycle_beats
    history={}
    for i,shot in enumerate(plan):
        local=[entities[key] for key in shot["entity_ids"]]
        if len(local)!=1 or local[0]["kind"] not in DEVICES:
            continue
        device=local[0]
        existing=recipes.get(i)
        # A failure during a payment or message is feedback in that actual
        # application, not evidence that the operating system has crashed.
        if existing and existing.get("family")!="transfer":
            history.pop(device["id"],None)
            continue
        remembered=history.get(device["id"])
        previous=remembered[1] if remembered else None
        transitions=lifecycle_beats(shot.get("words",[]),active=bool(remembered and i-remembered[0]<=2))
        if not transitions:
            if i in recipes:history.pop(device["id"],None)
            continue
        recipes[i]=dict(family="lifecycle",action=transitions[0][0],at=transitions[0][1],
                        device=device["kind"],beats=transitions,initial=previous or ("idle",transitions[0][1]))
        history[device["id"]]=(i,transitions[-1])
    # An explicit device opening/showing a named interface should expose that
    # interface *on the same device*, not cut away to an unrelated monitor.
    for i,shot in enumerate(plan):
        if i in recipes:continue
        local=[entities[key] for key in shot["entity_ids"]]
        device=next((e for e in local if e["kind"] in DEVICES),None)
        spoken=shot.get("words",[])
        verb=next(((j,t) for j,(w,t) in enumerate(spoken) if w in
                   {"opens","open","shows","show","displays","display","launches","launch","loads","load"}),None)
        if not device or verb is None:continue
        if {w for w,_ in spoken[max(0,verb[0]-3):verb[0]]}&{"not","never","without"}:continue
        interface=next((r for r in shot.get("adaptive_entities",[]) if r["kind"]=="semantic_interface"
                        and r["at"]>=verb[1]),None)
        if interface:
            recipes[i]=dict(family="workspace",action="done",at=verb[1],device=device["kind"],
                            beats=[("busy",verb[1]),("done",max(verb[1],interface["at"]))],
                            view=interface["name"])
    for i,action in sorted(recipes.items()):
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


    for e in entities.values():
        if e["kind"] in {"phone","tablet"} and not e.get("display_track"):
            e["dashboard"]=dashboard_cues(plan,e["id"],fps)


def install(e,box,cylinder,paint):
    import bpy
    from mathutils import Vector
    before=set(bpy.context.scene.objects)
    families={c.get("family") for c in e["display_track"]}
    if families!={"lifecycle"}:
        build(box,cylinder,paint)
    if "lifecycle" in families:
        from lifecycle_screen import build as build_lifecycle
        def label(name,value,x,z,size,mat):
            bpy.ops.object.text_add(location=(x,-.25,z),rotation=(math.pi/2,0,0))
            o=bpy.context.object;o.data.body=value;o.data.align_x="CENTER";o.data.align_y="CENTER"
            o.data.size=size;o.data.extrude=.002;o.data.materials.append(mat)
            bpy.ops.object.convert(target="MESH");o.name=name
        build_lifecycle(box,cylinder,paint,label)
    views=sorted({c["view"] for c in e["display_track"] if c.get("family")=="workspace"})
    if views:
        panel=paint("Workspace paper",(.72,.80,.86),.55)
        text=paint("Workspace ink",(.028,.054,.09),.64)
        accent=paint("Workspace highlight",(.04,.32,.35),.36)
        # Idle home screen remains visibly functional before the named result.
        for j in range(3):
            for k in range(3):
                x=-.37+.37*k;z=2.16-j*.35
                box("UIworkspaceHome",(x,-.186,z),(.25,.022,.23),panel,.035)
                box("UIworkspaceHome",(x,-.203,z),(.106,.012,.095),accent,.025)
        for j in range(3):
            z=2.03-j*.28
            box("UIworkspaceCard",(0,-.181,z),(1.06,.022,.215),panel,.015)
            box("UIworkspaceIcon",(-.41,-.203,z),(.15,.012,.13),accent,.012)
            box("UIworkspaceLine",(.04,-.203,z+.043),(.54,.012,.027),text,.004)
            box("UIworkspaceLine",(-.06,-.203,z-.035),(.34,.012,.019),text,.003)
        for view in views:
            bpy.ops.object.text_add(location=(0,-.225,2.34),rotation=(math.pi/2,0,0))
            o=bpy.context.object;o.data.body=view.upper()[:24];o.data.align_x="CENTER";o.data.align_y="CENTER"
            o.data.size=min(.15,1.6/max(1,len(view)));o.data.materials.append(panel)
            bpy.ops.object.convert(target="MESH");o.name="UIworkspaceTitle";o["workspace_view"]=view
    # Keep the real chassis, keys and surroundings from the production world.
    for o in set(bpy.context.scene.objects)-before:
        if o.name.startswith(("Phone","Laptop","Backdrop","Studio","Server","Packet")) or (e.get("handled_by") and o.name.startswith(("Finger","Pointer"))):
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
    if cue.get("family")=="lifecycle":
        from lifecycle_screen import pose
        return cue,t,pose(cue,t)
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
    if cue.get("family")=="lifecycle":
        from lifecycle_screen import pose,description
        return "a close-up of a "+cue["device"]+" showing "+description(pose(cue,t)[1])
    pose=state(cue,t,cue["fps"])
    if cue.get("family")=="workspace":
        detail=(cue["view"]+" interface" if pose[1]=="done" else "an interface loading")
    elif "family" in cue:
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
    life=o.get("part",o.name).startswith("Life")
    if cue.get("family")=="lifecycle":
        o.scale=(1,1,1)
        if life:
            from lifecycle_screen import animate as animate_lifecycle
            animate_lifecycle(o,p,pose)
        else:o.location.y=5
    elif life:
        o.location.y=5
    else:
        animate(o,p,cue,t,pose)
    o.hide_render=o.location.y>2 or o.scale.x<.0001
    if o.hide_render:return
    size,y,z={"phone":(.415,-.065,.59),"tablet":(.53,-.05,.66),"laptop":(.46,.391,.64)}[e["kind"]]
    if life and e["kind"]=="laptop":size,y,z=.31,.408,.65
    elif life and e["kind"]=="tablet":size=.46
    o.location=Vector(e["position"])+Vector((0,y,z))+size*(o.location-Vector((0,0,1.70)))
    o.scale*=size


def camera(e,frame,cue):
    # A steady, front-facing closeup keeps small state changes legible.
    x,y,z=e["position"];scale=e.get("physical_scale",1.)
    laptop=e["kind"]=="laptop"
    z+=(.67 if laptop else .6)*scale
    y+=(.34 if laptop else 0)*scale
    distance=(3.05 if laptop else 2.58)*scale
    u=frame/cue["fps"]
    yaw=.13*math.sin(.91*u)
    distance+=.11*scale*math.cos(.73*u)
    return dict(style="macro",lens=51,target=(x,y,z),
        location=(x+distance*math.sin(yaw),y-distance*math.cos(yaw),z+.21*scale),
        distance=distance,aperture=7.1,entities=[e["id"]])

# Absolute speech cues for devices without a more specific interaction recipe.
def dashboard_cues(plan,device,fps):
    cues=[]
    for shot in plan:
        if device not in shot["entity_ids"]:continue
        for word,t in shot.get("words",[]):
            word=word.lower()
            view=next((v for v,terms in (
                ("Sending",{"sends","send","sending","uploads","uploading"}),
                ("Received",{"receives","received","arrives"}),
                ("Storage",{"storage","cache","space","files","cleanup"}),
                ("Recent calls",{"calls","logs"}),
                ("Notifications",{"notifications","notification"}),
                ("History",{"history","browsing"}),
                ("Apps",{"apps","applications","multitasking"}),
                ("Privacy",{"privacy","permissions","permission"}),
                ("Settings",{"settings","preferences"})) if word in terms),None)
            if view:cues.append((math.ceil(t*fps),view))
    return sorted(cues)

def dashboard_state(cues,frame):
    onset,view=next(((t,v) for t,v in reversed(cues) if t<=frame),(None,"Apps"))
    progress=1 if onset is None else min(1,(frame-onset)/(32 if view=="Sending" else 9))
    return view,progress*progress*(3-2*progress)

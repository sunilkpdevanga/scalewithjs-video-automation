"""CPU-bounded native cinematography, physically based surfaces and lighting.

No network assets. Camera decisions are a deterministic function of the shot,
palette, entity bounds and absolute frame, so distributed workers agree.
"""
import math
from cinematic_profiles import pick


def smooth(x):
    x=max(0.,min(1.,x))
    return x*x*(3-2*x)


# Conservative local dimensions around each asset's persistent origin (metres).
BOUNDS={"doorbell":(.36,.25,1.28),"thermostat":(.54,.25,.93),"watch":(.36,.33,.92),"phone":(.43,.23,1.30),"tablet":(.65,.25,1.44),"laptop":(.77,.58,1.22),
        "person":(.40,.35,1.77),"server":(.65,.62,1.54),"resolver":(.65,.62,1.54),
        "cache":(.65,.62,1.54),"queue":(.65,.62,1.54),"router":(.73,.43,1.15),
        "hostname":(.77,.27,1.40),"address":(.77,.27,1.40),"chip":(.76,.76,.36),
        "model":(.76,.76,.36),"database":(.62,.62,1.10),"replica":(.62,.62,1.10)}

BOUNDS.update({k:(.79,.54,1.32) for k in ("semantic_interface","semantic_media","semantic_clock","semantic_signal","semantic_health","semantic_neural","semantic_commerce","custom")})
BOUNDS.update({k:(.75,.45,.86) for k in ("semantic_state","semantic_queue","semantic_record","semantic_energy","semantic_mechanical","semantic_payment","semantic_vehicle")})
BOUNDS.update(semantic_record=(.65,.49,.38),semantic_state=(.76,.49,.63),semantic_queue=(.76,.48,.76),semantic_energy=(.74,.48,.91),semantic_mechanical=(.76,.44,1.02),semantic_vehicle=(.75,.43,.84))

BOUNDS.update({k:(.77,.48,1.27) for k in ("semantic_graph","semantic_layer","semantic_filter","semantic_wave","semantic_optics","semantic_transform")})

def shot_style(shot,theme,multiple):
    """Editorial camera vocabulary: reveal, inspection, tracking and overview."""
    composition=shot.get("composition") or shot.get("camera")
    if multiple:
        return "relationship"
    if composition in {"detail","macro","close"} or shot["subject"] in {"silicon","optics"}:
        return "macro"
    if composition=="tracking" or any(a.get("kind") in {"send","move","install","scan"} for a in shot.get("actions",[])):
        return "tracking"
    if composition=="establish":
        return "establish"
    if composition=="reveal":
        return "reveal"
    return pick(("portrait","reveal","macro"),theme,shot["subject"],shot["first"])


def actor_axes(actor, actor_position, object_position):
    """Face-relative axes with the open side towards the manipulated object."""
    yaw=actor.get("yaw",0.)
    f=(math.sin(yaw),-math.cos(yaw))
    side=(math.cos(yaw),math.sin(yaw))
    delta=tuple(b-a for a,b in zip(actor_position,object_position))
    sign=1 if sum(a*b for a,b in zip(delta,side))>=0 else -1
    return f,tuple(sign*v for v in side)


def world_camera(world,shot,frame,theme):
    """Fit the complete narrated subject and interaction in a portrait safe area.

    The lens, orbital path and focus plane are jointly selected. Bounding corners
    are projected analytically (including depth), not approximated by grid span.
    """
    if shot.get("transfer_view"):
        # Frame the actual transfer rig, not the carried document or distant
        # entities referenced by the original cut. It has a fixed local origin.
        eid=shot["native_primary"]
        x,y,z=next(e["position"] for e in world["entities"] if e["id"]==eid)
        u=smooth((frame-shot["first"])/max(1,shot["stop"]-shot["first"]-1))
        target=(x,y,z+.70)
        location=(x+.46-.82*u,y-3.78+.14*u,z+1.22)
        return dict(style="tracking",target=target,location=location,lens=41,
                    distance=math.dist(target,location),aperture=9.5,entities=[eid])
    result_target=None
    from narrative_world import position,physical_bounds
    if world.get("adaptive") and shot.get("native_variant","auto")=="auto":
        wc=shot.get("walk_cue")
        walk=next((a for a in world["actions"] if a.get("walk_vector") and a["actor"] in shot.get("entity_ids",[])
                   and (a["frame"]<=frame<=a["end"] or (wc and wc["actor"]==a["actor"] and wc["onset"]==a["frame"]
                        and (not shot.get("gesture") or frame<shot["gesture"]["onset"])))),None)
        if walk:
            actor=next(e for e in world["entities"] if e["id"]==walk["actor"])
            x,y,z=position(world,actor,frame)
            yaw=actor.get("yaw",0.);f=(math.sin(yaw),-math.cos(yaw));side=(math.cos(yaw),math.sin(yaw))
            return dict(style="walk_tracking",target=(x,y,z+.88),
                location=(x+2.8*side[0]+2.45*f[0],y+2.8*side[1]+2.45*f[1],z+1.46),
                distance=3.72,lens=44,aperture=6.3,entities=[actor["id"]])
        cue=shot.get("gesture")
        actor_id=cue["actor"] if cue else shot.get("primary_entity")
        actor=next((e for e in world["entities"] if e["kind"]=="person" and e["id"]==actor_id),None)
        if actor:
            first=shot["first"]
            cut=cue["cut"] if cue else shot["stop"]
            partner=next((e for e in world["entities"] if cue and e["id"]==cue["target"]),None)
            if partner and cut<=frame<=cue["end"]+2:result_target=partner["id"]
            if partner and cue.get("contact") and cue["onset"]<frame<(cue["end"]+1 if cue.get("grasp") else cut):
                # Cut on the actual gesture to an over-the-side two-shot;
                # both actor and manipulated object stay visibly grounded.
                x,y,z=position(world,actor,frame)
                px,py,pz=position(world,partner,frame)
                forward,side=actor_axes(actor,(x,y,z),(px,py,pz))
                grasp=cue.get("grasp")
                # Interpret camera placement in the actor's facing direction,
                # not world -Y. Keep the hand, device and face in profile.
                lateral,front=(2.05,.95) if grasp else (2.85,.75)
                location=(x+side[0]*lateral+forward[0]*front,
                          y+side[1]*lateral+forward[1]*front,z+1.65)
                return dict(style="grasp_interaction" if grasp else "interaction",
                    target=((x+px)*.5,(y+py)*.5,z+(1.19 if grasp else 1.02)),
                    location=location,distance=math.hypot(lateral,front),
                    lens=40 if grasp else 38,aperture=8.,entities=sorted([actor["id"],partner["id"]]))
            if cut-first>=14 and frame<cut:
                u=smooth((frame-first)/max(1,cut-first-1))
                x,y,z=position(world,actor,frame)
                direction=0 if not partner else max(-1,min(1,partner["position"][0]-x))
                d=3.32-.06*u if partner else 2.56-.14*u
                yaw=actor.get("yaw",0.);f=(math.sin(yaw),-math.cos(yaw))
                return dict(style="portrait",actor_portrait=True,target=(x+.19*direction,y+f[1]*.065,z+(1.32 if partner else 1.47)),
                    location=(x+.36-.28*u+f[0]*d,y+f[1]*d,z+1.54),distance=d,lens=52,
                    aperture=4.5,entities=[actor["id"]])
    if shot.get("display_id") and not shot.get("operation_focus") and shot.get("native_variant","auto")=="auto":
        from native_screen import camera
        e=next(e for e in world["entities"] if e["id"]==shot["display_id"])
        design=camera(dict(e,position=position(world,e,frame)),frame,shot["display_cue"])
        owner=next((a for a in world["entities"] if a["id"]==e.get("handled_by")),None)
        if owner:
            f,side=actor_axes(owner,position(world,owner,frame),position(world,e,frame))
            x,y,z=design["target"];d=design["distance"]
            # An oblique front-screen insert clears the actor without moving
            # the actual device. Preserve the original display timing.
            design["location"]=(x+d*(.80*side[0]-.60*f[0]),
                                y+d*(.80*side[1]-.60*f[1]),z+.27*d)
        return design
    ids=set(shot.get("entity_ids",[]))
    for a in world["actions"]:
        if a["frame"]<shot["stop"] and a["end"]>=shot["first"]:
            if a["actor"] in ids or a["target"] in ids:
                ids.update((a["actor"],a["target"]))
    es=[e for e in world["entities"] if e["id"] in ids]
    # In portrait format, make the spoken subject fill the usable frame.
    # Establishing every possible object at once is not cinematic coverage.
    if world.get("adaptive") and len(es)>1:
        related=[a for a in world["actions"] if shot["first"]<=a["frame"]<shot["stop"] and a["target"] in ids]
        ongoing=next((a for a in reversed(related) if a["frame"]<=frame<=a["end"]+2),None)
        variant=shot.get("native_variant","auto")
        if result_target:
            focus={result_target}
        elif (ongoing and ongoing["kind"]=="send" and ongoing["actor"]==shot["primary_entity"]
              and variant!="relationship" and any(e["id"]==ongoing["actor"] and
              e["kind"] in {"phone","tablet","laptop","chip","camera","wearable"} for e in es)
              and not any(c["entity"]==ongoing["target"] and c["frame"]<=frame and c["entity"] not in {"request","requests","response","responses"}
                          for c in shot.get("entity_focus",[]))):
            # A diagonal two-shot turns a portrait display edge-on. Keep its
            # animated UI legible until the named recipient enters narration.
            focus={ongoing["actor"]}
        elif shot.get("operation_focus") and not shot.get("gesture"):
            focus={shot["operation_focus"]}
        elif variant=="hero" and not ongoing:
            focus={shot["primary_entity"]}
        elif variant=="relationship" and len(es)<=3:
            focus={e["id"] for e in es}
        elif ongoing:
            focus={ongoing["actor"] if ongoing["kind"] in {"process","record","verify","scan"} else ongoing["target"]}
            if ongoing["kind"] in {"send","confirm","compare","sync"} and ongoing["actor"]!=ongoing["target"]:
                focus.add(ongoing["actor"])
        else:
            # Use the first entity as hero, then cut on a grounded noun
            # only after the minimum 0.5-second hold. No filler-word cuts.
            named=[a for a in shot.get("entity_focus",[]) if a["frame"]<=frame and a["frame"]>=shot["first"]+12]
            focus={named[-1]["entity"] if named else shot["primary_entity"]}
        selected=[e for e in es if e["id"] in focus]
        if selected:es=selected
    if not es:
        es=world["entities"][:1]
    if not es:
        raise ValueError("Cinematic shot has no entity")
    if world.get("adaptive"):
        es=[dict(e,position=position(world,e,frame)) for e in es]
    style=shot_style(shot,theme,len(es)>1)
    if world.get("adaptive") and len(es)==1:
        if shot.get("native_variant")=="inspection":style="macro"
        elif shot.get("native_variant")=="action":style="tracking"
    q=smooth((frame-shot["first"])/max(1,shot["stop"]-shot["first"]-1))
    direction=pick((-1,1),theme,shot["subject"],shot["first"])
    # Long-lens compression for a detail, wider lens and stronger parallax for reveals.
    optics={"relationship":(35,.64,.14,.38),"macro":(57,.40,.18,.36),
            "tracking":(44,.40,.23,.34),"establish":(32,.32,.20,.46),
            "portrait":(50,.22,.13,.22),"reveal":(38,.44,.26,.38)}
    lens,yaw,travel,elevation=optics[style]
    angle=direction*(yaw-travel*2*q)
    if world.get("story_set",{}).get("kind")=="road" and len(es)==1 and es[0]["kind"]=="semantic_vehicle":
        # Low chase/side camera follows the moving chassis rather than
        # oscillating on a static tabletop. Wide first shot establishes place.
        lens=35 if style in {"tracking","establish","relationship"} else 49
        angle=direction*(.75-.28*q);elevation=.16 if style=="tracking" else .24
    if style=="relationship" and world.get("adaptive"):
        # Diagonal staging compresses a wide two-subject layout while still
        # preserving the actual packet trajectory and physical positions.
        dx=es[-1]["position"][0]-es[0]["position"][0]
        dy=es[-1]["position"][1]-es[0]["position"][1]
        angle=math.atan2(-dx,dy)+direction*(.32-.14*q)
        if math.cos(angle)<0:angle+=math.pi
        elevation=.57
    elif style=="relationship":
        # A deep relationship is easier to read when viewed diagonally.
        dx=max(e["position"][0] for e in es)-min(e["position"][0] for e in es)
        dy=max(e["position"][1] for e in es)-min(e["position"][1] for e in es)
        if dy>dx:angle=direction*(.35-.12*q)
    if world.get("adaptive") and len(es)==1 and es[0].get("handled_by"):
        e=es[0]
        owner=next((a for a in world["entities"] if a["id"]==e["handled_by"]),None)
        if owner:
            f,side=actor_axes(owner,position(world,owner,frame),e["position"])
            # Look past the outer shoulder rather than straight through the
            # body. Re-solve the same projected bounds at this angle.
            vx,vy=(.88*s-.48*v for s,v in zip(side,f))
            angle=math.atan2(vx,-vy)
            elevation=.37
    corners=[]
    for e in es:
        x,y,z=e["position"]
        base=BOUNDS.get(e["kind"],(.70,.62,1.18))
        if e.get("operation"):
            base=BOUNDS["phone"] if e["operation"]["view"]=="handset" else (.74,.47,1.16)
        if e["kind"]=="custom" and e.get("recipe"):
            expansion=[0.,0.,0.]
            from custom_motion import amount_at
            relevant=[a for a in world["actions"] if a["target"]==e["id"]]
            for part in e["recipe"]:
                for channel in part.get("motions",[]):
                    if channel["mode"]!="spin":
                        i="XYZ".index(channel["axis"]);expansion[i]=max(expansion[i],abs(amount_at(channel,relevant,frame)))
            base=tuple(a+b for a,b in zip(base,expansion))
        w,d,h=physical_bounds(e,base)
        for sx in (-1,1):
            for sy in (-1,1):
                for zz in (z-.15*e.get("physical_scale",1.),z+h):
                    corners.append((x+sx*w,y+sy*d,zz))
    target=tuple((min(p[i] for p in corners)+max(p[i] for p in corners))*.5 for i in range(3))
    # A little extra focus headroom for flying packets between entities.
    if len(es)>1:target=(target[0],target[1],target[2]+.06)
    # Small rack-focus/pan follows a named entity, with framing recomputed below.
    mention=next((a for a in reversed(shot.get("entity_focus",[])) if a["frame"]<=frame and a["entity"] in ids),None)
    if mention:
        e=next((e for e in es if e["id"]==mention["entity"]),None)
        if e:
            weight=.12*smooth((frame-mention["frame"])/9)
            target=tuple(t+(v-t)*weight if i<2 else t for i,(t,v) in enumerate(zip(target,e["position"])))
    # Camera basis: right, up, direction towards the camera.
    s,c=math.sin(angle),math.cos(angle)
    ce,se=math.cos(elevation),math.sin(elevation)
    right=(c,s,0);up=(-s*se,c*se,ce);back=(s*ce,-c*ce,se)
    dot=lambda a,b:sum(x*y for x,y in zip(a,b))
    tan_y=18/lens;tan_x=tan_y*9/16
    # Visual safe region leaves room for watermark and word highlights.
    required=0.
    for p in corners:
        off=tuple(x-y for x,y in zip(p,target))
        required=max(required,dot(off,back)+abs(dot(off,right))/(tan_x*.85),
                     dot(off,back)+abs(dot(off,up))/(tan_y*.69))
    if world.get("adaptive"):
        # Less breathing room and tighter framing around the actual geometry.
        small=len(es)==1 and es[0].get("physical_scale",1.)<.65
        if small:distance=max(.25,(required+.012)*1.04)
        elif world.get("story_set",{}).get("kind")=="road":distance=max(2.6,(required+.04)*1.04)
        else:distance=max(1.42,(required+.04)*(.88-.035*q))
    else:distance=max(2.55,required+.17)*(1.12-.065*q)
    location=tuple(t+distance*b for t,b in zip(target,back))
    return dict(style=style,lens=lens,target=target,location=location,distance=distance,
                aperture=9.5 if len(es)>1 else 5.6 if style=="macro" else 7.1,
                entities=sorted(e["id"] for e in es))


def surface(material,name,roughness,metal):
    """Native PBR microfinish (no downloaded textures and no displacement cost)."""
    s=material.node_tree.nodes.get("Principled BSDF");n=name.lower()
    if "skin" in n:
        s.inputs["Subsurface Weight"].default_value=.075
        s.inputs["Subsurface Radius"].default_value=(1.,.46,.24)
        s.inputs["Subsurface Scale"].default_value=.012
        s.inputs["IOR"].default_value=1.42
        s.inputs["Roughness"].default_value=.51
    elif any(v in n for v in ("glass","glaze","enamel","painted")):
        # Coated opaque device glass; do not make screens transparent.
        s.inputs["Coat Weight"].default_value=.35
        s.inputs["Coat Roughness"].default_value=.15
        s.inputs["IOR"].default_value=1.47
    elif metal>.4:
        s.inputs["Anisotropic"].default_value=.30
    fabric=any(v in n for v in ("fabric","jacket","denim","cloth"))
    if fabric:s.inputs["Sheen Weight"].default_value=.32
    if not (fabric or "skin" in n or metal>.4 or any(v in n for v in ("wood","concrete","asphalt","rubber","polymer","plaster"))):
        return
    nodes,links=material.node_tree.nodes,material.node_tree.links
    tex=nodes.new("ShaderNodeTexCoord")
    noise=nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value=140 if fabric else 105 if metal>.4 else 75 if "skin" in n else 42
    noise.inputs["Detail"].default_value=2
    if metal>.4:
        scale=nodes.new("ShaderNodeVectorMath");scale.operation="MULTIPLY"
        scale.inputs[1].default_value=(.30,9.,1.8)
        links.new(tex.outputs["Object"],scale.inputs[0]);links.new(scale.outputs[0],noise.inputs["Vector"])
    else:links.new(tex.outputs["Object"],noise.inputs["Vector"])
    bump=nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value=.15 if fabric else .09 if metal>.4 or "skin" in n else .24
    bump.inputs["Distance"].default_value=.004 if fabric or metal>.4 or "skin" in n else .012
    links.new(noise.outputs["Fac"],bump.inputs["Height"]);links.new(bump.outputs["Normal"],s.inputs["Normal"])
    ramp=nodes.new("ShaderNodeMapRange")
    ramp.inputs["To Min"].default_value=max(.06,roughness-.085)
    ramp.inputs["To Max"].default_value=min(.95,roughness+.10)
    links.new(noise.outputs["Fac"],ramp.inputs["Value"]);links.new(ramp.outputs["Result"],s.inputs["Roughness"])


def lighting(scene,theme,prop,world,aim):
    """Layered neutral soft boxes + palette-controlled rim and motivated bounce."""
    import bpy
    from visual_theme import PALETTES
    from cinematic_profiles import lighting_variant
    bg,base,metal,glass=PALETTES[theme]
    variant=lighting_variant(theme,prop)
    side=variant["side"]
    outdoor=prop in {"road","vehicle","water","bridge","building","nature"}
    scene.world=bpy.data.worlds.new("Physical ambient fill")
    scene.world.use_nodes=True
    b=scene.world.node_tree.nodes["Background"]
    b.inputs["Color"].default_value=(*tuple(.20+.50*v for v in bg),1)
    b.inputs["Strength"].default_value=.42 if outdoor else .17 if world and world.get("adaptive") else .26
    tint=lambda c,amount:tuple(1-amount+amount*v/max(.01,max(c)) for v in c)
    def area(name,location,target,power,size,color,shape="DISK",width=None):
        l=bpy.data.lights.new(name,"AREA");l.energy=power;l.color=color;l.shape=shape;l.size=size
        if width is not None:l.size_y=width
        o=bpy.data.objects.new(name,l);scene.collection.objects.link(o);o.location=location;aim(o,target)
    rows=max(1,math.ceil(len(world["entities"])/3)) if world else 1
    for j in range(rows):
        y=j*2.25;target=(0,y,1.45)
        area("Large soft key",(side*2.8,y-3.5,5.3),target,1350 if j==0 else 1000,
             variant["softness"],(1,.95,.87),"RECTANGLE",3.)
        area("Neutral front bounce",(-side*3.5,y-2.9,3.5),target,390 if j==0 else 235,4.,(.88,.95,1))
        area("Motivated edge strip",(-side*2.4,y+2.,3.8),target,950 if j==0 else 700,2.7,tint(base,.48),"RECTANGLE",.9)
    if outdoor:
        l=bpy.data.lights.new("Daylight direction","SUN");l.energy=1.7;l.angle=.14;l.color=(1,.94,.82)
        o=bpy.data.objects.new("Daylight direction",l);scene.collection.objects.link(o);o.location=(4,-6,9);aim(o,(0,0,0))
    scene.view_settings.view_transform="AgX"
    # Medium contrast, not a crushed-black grading preset.
    try:scene.view_settings.look="AgX - Medium High Contrast"
    except TypeError:pass


def architecture_details(world,box,cylinder,paint):
    """Distinct functional surroundings, confined to the edge/back of the stage."""
    layout=world["layout"]
    rows=max(1,math.ceil(len(world["entities"])/3))
    rear=(rows-1)*2.25+2.0
    steel=paint("Environment brushed alloy",(.32,.37,.40),.36,.7)
    dark=paint("Environment powder-coated metal",(.056,.066,.077),.48,.3)
    pale=paint("Environment plaster",(.40,.39,.35),.72)
    wood=paint("Environment walnut wood",(.22,.115,.058),.47)
    glass=paint("Environment display glass",(.035,.063,.075),.25,.2)
    lamp=paint("Environment practical light",(.78,.83,.88),.3)
    shader=lamp.node_tree.nodes["Principled BSDF"]
    shader.inputs["Emission Color"].default_value=(.82,.89,1,1)
    shader.inputs["Emission Strength"].default_value=1.5
    for j in range(rows):
        y=j*2.25
        for x in (-3.25,3.25):
            # Overhead industrial cable trays and suspended luminaires create real parallax.
            box("Environment suspended light",(x,y,3.65),(.26,1.55,.10),dark,.025)
            box("Environment luminous diffuser",(x,y,3.58),(.20,1.46,.025),lamp,.012)
            if layout in {"network lab","operations center"}:
                box("Environment cable tray",(x,y,3.25),(.34,1.85,.08),steel,.012)
                for k in range(4):
                    box("Environment cable run",(x-.105+k*.07,y,3.31),(.026,1.85,.032),dark,.005)
            elif layout=="workbench" and x<0:
                box("Environment work surface",(x,y,1.0),(.82,1.6,.10),wood,.025)
                for k in (-.66,.66):
                    box("Environment bench support",(x,y+k,.49),(.064,.064,.98),steel,.008)
                for k in range(3):
                    cylinder("Environment hand tool",(x-.22+k*.14,y,.115+1.0),.034,.31,dark,(math.pi/2,0,.25))
            elif layout=="studio":
                for k in range(6):
                    box("Environment acoustic slat",(x,y-.90+k*.31,1.8),(.17,.18,2.55),wood,.014)
    # Back wall doubles as a specific environmental cue; no invented numbers or labels.
    if layout=="operations center":
        for x in (-1.7,0,1.7):
            box("Environment control wall monitor",(x,rear-.17,2.75),(1.54,.075,.84),steel,.04)
            box("Environment control wall display",(x,rear-.225,2.75),(1.42,.025,.72),glass,.025)
            for k in range(3):
                box("Environment display trace",(x,rear-.247,2.53+k*.19),(1.16-k*.22,.014,.018),lamp,.003)
    elif layout=="workbench":
        box("Environment perforated tool wall",(0,rear-.15,2.75),(4.3,.075,1.20),pale,.035)
        for k in range(14):
            for r in range(3):
                box("Environment wall perforation",(-1.95+k*.30,rear-.199,2.42+r*.30),(.06,.012,.06),dark,.01)
    elif layout=="network lab":
        for x in (-1.58,0,1.58):
            box("Environment rear distribution panel",(x,rear-.19,2.70),(1.35,.13,.72),steel,.025)
            for k in range(6):
                box("Environment patch port",(x-.50+k*.20,rear-.268,2.70),(.10,.022,.13),dark,.008)


def character_detail(eid,origin,paint):
    """Original anatomical proxy with facial landmarks, fitted fabric and hair.

    Deliberately a procedural reconstruction, not a scanned/photoreal human.
    All attached pieces carry the persistent body role and move together.
    """
    import bpy
    from mathutils import Vector
    skin=paint("Skin warm neutral",(.52,.29,.19),.54)
    hair=paint("Hair dark brown",(.028,.017,.014),.6)
    white=paint("Eye sclera",(.82,.80,.74),.27)
    iris=paint("Eye iris",(.074,.045,.025),.25)
    pupil=paint("Eye pupil",(.004,.004,.005),.23)
    lip=paint("Lip natural",(.37,.13,.095),.56)
    cloth=paint("Jacket fabric",(.15,.19,.24),.69)
    seam=paint("Cloth seam",(.065,.078,.087),.72)
    def ell(name,loc,size,mat,role="body"):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=16,location=origin+Vector(loc))
        o=bpy.context.object;o.name=eid+" "+name;o.scale=size
        bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
        o.data.materials.append(mat)
        for f in o.data.polygons:f.use_smooth=True
        o["entity_id"]=eid;o["entity_role"]=role
        return o
    # Human proportions: small head, shoulder-width torso, full-length limbs.
    # The face's coordinates use a local sculpting space, then scale to body size.
    def face(name,loc,size,mat):
        return ell(name,(loc[0]*.79,loc[1]*.79,1.57+(loc[2]-1.19)*.79),
                   tuple(v*.79 for v in size),mat)
    face("cranial volume",(0,.008,1.19),(.154,.136,.193),skin)
    face("jaw",(0,-.018,1.065),(.113,.117,.087),skin)
    face("chin",(0,-.062,1.024),(.075,.069,.04),skin)
    for side in (-1,1):
        face("cheek",(side*.078,-.083,1.127),(.071,.069,.062),skin)
        face("ear",(side*.153,-.002,1.158),(.029,.042,.062),skin)
        face("outer brow",(side*.060,-.116,1.224),(.036,.012,.009),hair)
        face("eye socket",(side*.061,-.124,1.191),(.037,.017,.022),skin)
        face("eye sclera",(side*.061,-.143,1.191),(.025,.006,.009),white)
        face("iris",(side*.061,-.149,1.191),(.009,.004,.009),iris)
        face("pupil",(side*.061,-.153,1.191),(.004,.002,.004),pupil)
    face("nose bridge",(0,-.128,1.163),(.023,.028,.044),skin)
    face("nose tip",(0,-.154,1.132),(.026,.020,.019),skin)
    face("mouth",(0,-.124,1.079),(.035,.007,.007),lip)
    face("hair sculpt",(0,.027,1.29),(.156,.135,.093),hair)
    for k in range(6):
        tuft=face("hair contour",(-.09+k*.036,-.042,1.318),(.033,.07,.035),hair)
        tuft.rotation_euler.y=-.35
    ell("neck",(0,0,1.421),(.061,.066,.095),skin)
    ell("fitted jacket",(0,0,1.10),(.237,.145,.285),cloth)
    ell("shirt front",(0,-.126,1.17),(.073,.037,.192),seam)
    pants=paint("Denim fabric",(.065,.080,.095),.74)
    shoe=paint("Shoe leather",(.026,.023,.021),.46)
    ell("fitted trousers hip",(0,0,.82),(.185,.123,.135),pants)
    for side,sign in (("left",-1),("right",1)):
        lapel=ell("jacket lapel",(sign*.072,-.128,1.218),(.034,.018,.12),cloth)
        lapel.rotation_euler.y=sign*.25
        x=sign*.265
        # Rounded sleeves and trousers overlap naturally at their hinge.
        upper="arm_"+side+"_upper";lower="arm_"+side+"_lower"
        ell("shoulder",(sign*.216,0,1.305),(.088,.085,.092),cloth,upper)
        ell("upper sleeve",(x,0,1.18),(.072,.073,.17),cloth,upper)
        ell("elbow",(x,0,1.045),(.064,.065,.072),cloth,upper)
        ell("lower sleeve",(x,0,.925),(.058,.061,.139),cloth,lower)
        ell("cuff",(x,0,.815),(.054,.057,.025),seam,lower)
        ell("hand",(x,0,.755),(.044,.032,.071),skin,lower)
        ell("thumb",(x-sign*.035,-.020,.773),(.018,.020,.035),skin,lower)
        x=sign*.105
        upper="leg_"+side+"_upper";lower="leg_"+side+"_lower"
        ell("trouser thigh",(x,0,.645),(.093,.101,.245),pants,upper)
        ell("knee",(x,0,.43),(.071,.079,.077),pants,upper)
        ell("trouser shin",(x,0,.263),(.068,.077,.21),pants,lower)
        ell("shoe",(x,-.053,.055),(.074,.151,.056),shoe,lower)
    for z in (.96,1.06):
        ell("jacket button",(0,-.148,z),(.010,.005,.010),seam)
    return cloth,skin


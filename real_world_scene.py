"""Blender scene plates for the objects named in a news episode."""
import math, json, struct
from array import array
from pathlib import Path
import sys

import bpy
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tech_scenes
import reaction
from mathutils import Vector


def _ease(value):
    value=max(0,min(1,value))
    return value*value*(3-2*value)


def paint(name, rgb, roughness=.45, metal=0):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*rgb, 1)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metal
    from cinematic_finish import surface
    surface(material,name,roughness,metal)
    return material


def box(name, loc, size, material, bevel=.04):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    rounded = obj.modifiers.new("Soft edges", "BEVEL")
    rounded.width = bevel
    rounded.segments = 3
    if hasattr(obj.data,"use_auto_smooth"):
        obj.data.use_auto_smooth=True
    obj.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")
    return obj


def cylinder(name, loc, radius, depth, material, rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius, depth=depth,
                                      location=loc, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(material)
    for face in obj.data.polygons:
        face.use_smooth = len(face.vertices)==4
    return obj


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def _action_geometry(actions):
    from scene_environment import action_anchor
    scene_objects=[o for o in bpy.context.scene.objects if o.type=="MESH"]
    palette = {
        "cyan": paint("Action cyan",(.035,.78,.96),.19,.25),
        "amber": paint("Action amber",(.98,.48,.055),.22,.15),
        "green": paint("Action green",(.035,.91,.31),.2,.1),
        "red": paint("Action red",(.98,.045,.025),.2,.1),
        "white": paint("Action white",(.88,.96,1),.22,.05),
    }

    def tag(obj, index, cue, role):
        obj["action_visual"] = True
        obj["action_id"] = index
        obj["action_role"] = role
        obj["action_time"] = cue["at"]
        obj["action_kind"] = cue["kind"]
        obj["target_id"] = cue["object_id"]
        obj["action_state"] = cue.get("state") or ""
        anchor=action_anchor(cue["target"],scene_objects)
        if anchor is not None:
            obj["target_offset"]=(max(-.7,min(.7,anchor.x)),
                                  min(0,anchor.y+.25),
                                  max(-.5,min(.5,anchor.z-1.45)))
        return obj

    for index,cue in enumerate(actions):
        kind=cue["kind"]
        tint=palette["red"] if cue.get("state") in {"red","failed"} or kind in {"fail","block","remove"} else (
            palette["green"] if cue.get("state") in {"green","confirmed","verified","saved"} or
            kind in {"confirm","restore"} else
            palette["amber"] if kind=="tap" else palette["cyan"])
        if kind=="tap":
            bpy.ops.mesh.primitive_uv_sphere_add(segments=16,ring_count=8,radius=.09,
                                                   location=(-.95,-.55,2.24))
            bpy.context.object.data.materials.append(palette["white"])
            tag(bpy.context.object,index,cue,"finger")
            cylinder("Action finger shaft",(-.95,-.55,2.49),.07,.42,palette["white"])
            tag(bpy.context.object,index,cue,"finger_shaft")
        elif kind in {"scan","verify","compare"}:
            obj=box("Action scan beam",(0,-.55,2.6),(1.85,.035,.045),tint,.018)
            tag(obj,index,cue,"scan")
        elif kind in {"send","confirm"}:
            for packet in range(3):
                bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=.075,
                    location=(-1.5,-.62,1.35+packet*.16))
                bpy.context.object.data.materials.append(tint)
                tag(bpy.context.object,index,cue,"packet")
                bpy.context.object["packet_index"]=packet
        elif kind=="record":
            obj=box("Action record card",(1.05,-.54,.6),(.62,.045,.72),palette["green"],.035)
            tag(obj,index,cue,"record")
            for row in range(3):
                obj=box("Action record line",(.99,-.58,.44+row*.16),(.38,.018,.025),palette["white"],.008)
                tag(obj,index,cue,"record_line")
                obj["line_index"]=row
        elif kind=="block":
            obj=box("Action barrier",(0,-.72,1.48),(1.46,.06,.16),palette["red"],.035)
            tag(obj,index,cue,"barrier")
        elif kind=="remove":
            obj=box("Action deleted card",(0,-.68,1.45),(.54,.055,.68),palette["red"],.04)
            tag(obj,index,cue,"removed")
        elif kind=="process":
            for j in range(3):
                obj=box("Action process step",(-.55+j*.55,-.67,1.47),(.35,.06,.18),tint,.025)
                tag(obj,index,cue,"process")
                obj["step"]=j
        elif kind=="open":
            obj=box("Action open panel",(0,-.54,.72),(.72,.04,.52),palette["white"],.045)
            tag(obj,index,cue,"open")
        else:
            bpy.ops.mesh.primitive_torus_add(major_radius=.38,minor_radius=.035,
                major_segments=32,minor_segments=8,location=(0,-.6,1.45),
                rotation=(math.pi/2,0,0))
            tag(bpy.context.object,index,cue,"state")
            bpy.context.object.data.materials.append(tint)


def _animate_action(obj,base,t):
    kind=obj["action_kind"]
    role=obj["action_role"]
    dt=t-obj["action_time"]
    obj.location=base
    obj.scale=(1,1,1)
    if dt<0:
        obj.location.y=5
        return
    if role in {"finger","finger_shaft"}:
        if dt>.66:
            obj.location.y=5
            return
        travel=_ease(dt/.24)
        obj.location.x=-.95+.58*travel
        obj.location.z=(2.24 if role=="finger" else 2.49)-.65*travel
        obj.scale=(1-.12*_ease((dt-.24)/.16),)*3
    elif role=="scan":
        if dt>.9:
            obj.location.y=5
            return
        obj.location.z=2.6-1.8*_ease(dt/.9)
        obj.scale.x=.35+1.15*math.sin(math.pi*min(1,dt/.9))
    elif role=="packet":
        if dt>.95:
            obj.location.y=5
            return
        packet=obj["packet_index"]
        progress=_ease(max(0,min(1,(dt-packet*.07)/.78)))
        direction=-1 if kind=="confirm" else 1
        obj.location.x=direction*(-1.5+3*progress)
        obj.location.y=-.62
        obj.location.z=1.5+.55*math.sin(math.pi*progress)+packet*.045
        obj.scale=(max(.025,math.sin(math.pi*progress)),)*3
    elif role in {"record","record_line"}:
        rise=_ease(dt/.32)
        obj.location.z=base.z+.72*rise
        obj.scale=(rise,)*3
    elif role=="barrier":
        obj.scale.x=.02+.98*_ease(dt/.25)
    elif role=="removed":
        obj.scale=(max(.0001,1-_ease(dt/.45)),)*3
    elif role=="process":
        obj.scale=(max(.0001,_ease((dt-obj["step"]*.1)/.25)),)*3
    elif role=="open":
        lift=_ease(dt/.42)
        obj.location.z=base.z+.58*lift
        obj.rotation_euler.y=-.6*lift
    elif role=="state":
        pulse=math.sin(math.pi*min(1,dt/.42))
        obj.scale=(.12+.88*min(1,dt/.18)+.18*pulse,)*3
        obj.rotation_euler.z=.4*math.sin(dt*1.7)


def bridge_set(asphalt, concrete, warm, white, blue, glass, black, green):
    river = paint("River", (.014,.31,.42))
    box("River", (0,0,-.25), (23,18,.52), river)
    for k in range(65):
        box("Current", ((k*2.71)%10-5,(k*.71)%3.8-1.9,.018), (.15+.04*(k%6),.018,.01),
            white if k%4==0 else blue,.004)
    for s in (-1,1):
        box("Bank",(0,s*13,.13),(48,22,.46),green)
        box("Approach",(0,s*12.38,.78),(1.8,22,.86),asphalt)
        for x in (-.71,.71):
            box("Pier",(x,s*1.47,.56),(.27,.42,1.14),concrete)
            box("Brace",(x,s*.99,.54),(.22,.26,1.07),warm)
        for i in range(5):
            box("Stripe",(0,s*(1.7+i*.62),1.22),(.045,.3,.014),white)
        for i in range(14):
            x=(-1)**i*(1.55+i*.35)
            y=s*(2.55+.48*(i%3)+i//6*2.15)
            cylinder("Pine",(x,y,.94),.058,1.2,concrete)
            bpy.ops.mesh.primitive_cone_add(vertices=10,radius1=.37,depth=1.15,location=(x,y,1.41))
            bpy.context.object.data.materials.append(green)
    box("Span",(0,0,1.1),(1.8,2.76,.22),asphalt)
    for i in range(-2,3):
        box("Span stripe",(0,i*.56,1.22),(.04,.24,.01),white)
    for x in (-.86,.86):
        box("Span rail",(x,0,1.42),(.055,2.75,.055),warm)
        for i in range(-4,5):
            box("Span post",(x,i*.32,1.31),(.05,.05,.22),white)
        box("Span girder",(x,0,.953),(.1,2.74,.16),warm)
    for i in range(18):
        box("Spray",(0,0,0),(.05,.045,.14),white,.015)
    for j in range(4):
        s=(-1)**j
        x,y=.42*s,s*(2.03+j//2*1.25)
        name=f"Auto{j}"
        box(name,(x,y,1.43),(.54,.96,.25),[warm,blue,white,warm][j],.075)
        box(name,(x,y,1.6),(.44,.54,.2),glass,.08)
        for side in (-1,1):
            box(name,(x+side*.17,y-.48*s,1.45),(.12,.025,.054),white)
            for dy in (-.29,.29):
                cylinder(name,(x+side*.25,y+dy,1.32),.104,.068,black,(0,math.pi/2,0))


def molecule():
    """Illustrative DNA ladder with paired bases and continuous sugar rails."""
    cyan = paint("Cyan backbone",(.018,.65,.73),.23)
    gold = paint("Gold backbone",(.91,.35,.064),.22)
    core = paint("Bases",(.48,.78,.93),.28)
    wall = paint("Backdrop",(.002,.011,.031),.96)
    box("Background",(0,3,0),(20,.15,22),wall)
    for i in range(-14,15):
        a=i*math.tau/10.5
        z=i*.27
        rung=cylinder("Pair",(0,0,z),.044,1.50,core,(0,math.pi/2,a))
        for side,mat in ((1,cyan),(-1,gold)):
            p=Vector((side*.75*math.cos(a),side*.75*math.sin(a),z))
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=.128,location=p)
            atom=bpy.context.object
            atom.name="Atom"
            atom.data.materials.append(mat)
            if i<14:
                b=a+math.tau/10.5
                q=Vector((side*.75*math.cos(b),side*.75*math.sin(b),z+.27))
                rail=cylinder("Rail",(p+q)/2,.071,(q-p).length,mat)
                rail.rotation_euler=(q-p).to_track_quat("Z","Y").to_euler()


def assemble(recipe,track=None):
    colors=dict(ivory=(.86,.88,.83),steel=(.32,.4,.51),charcoal=(.024,.035,.048),
        amber=(.95,.43,.04),blue=(.02,.15,.55),teal=(.01,.56,.51),red=(.82,.045,.02),
        green=(.055,.38,.08),wood=(.48,.22,.075))
    made=[]
    for part in recipe["parts"]:
        loc=part["center"]
        size=part["size"]
        mat=paint(part["color"],colors[part["color"]],.29,.32)
        kind=part["shape"]
        if kind=="box":
            obj=box("Panel",loc,size,mat,min(size)*.14)
        else:
            if kind=="sphere":
                bpy.ops.mesh.primitive_uv_sphere_add(location=loc)
            elif kind=="ring":
                bpy.ops.mesh.primitive_torus_add(location=loc,minor_radius=.13)
            elif kind=="cone":
                bpy.ops.mesh.primitive_cone_add(location=loc,radius2=.47)
            else:
                bpy.ops.mesh.primitive_cylinder_add(location=loc)
            obj=bpy.context.object
            obj.dimensions=size
            bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
            obj.data.materials.append(mat)
        obj.rotation_euler=[math.radians(v) for v in part["angles"]]
        obj["mobile"]=part["moving"]
        obj["assembly_component"]=True
        made.append(obj)
    # Select a stationary panel only when one exists; never remove a moving mechanism.
    panels=[obj for obj in made if obj.name.startswith("Panel") and not obj.get("mobile")]
    if panels and len(made)>1:
        panel=max(panels,key=lambda obj:obj.dimensions.x*obj.dimensions.y*obj.dimensions.z)
        panel["cutaway_panel"]=True
        if any(w in {"transparent","translucent","see-through"} for shot in (track or {}).get("shots",[]) for w,_ in shot["words"]):
            clear=paint("Transparent cutaway housing",(.53,.80,.89),.15)
            clear.node_tree.nodes.get("Principled BSDF").inputs["Transmission Weight"].default_value=.94
            panel.data.materials.clear();panel.data.materials.append(clear)
    bpy.context.view_layer.update()
    corners=[obj.matrix_world@Vector(c) for obj in made for c in obj.bound_box]
    low,high=[Vector([f(c[i] for c in corners) for i in range(3)]) for f in (min,max)]
    # Discard isolated components before animation. A small gap allows for joints.
    gap=.045*max(high-low)
    bounds=[]
    for obj in made:
        points=[obj.matrix_world@Vector(v) for v in obj.bound_box]
        bounds.append([(min(p[i] for p in points),max(p[i] for p in points)) for i in range(3)])
    connected={0}
    while len(connected)<len(bounds):
        neighbors={j for i in connected for j,b in enumerate(bounds)
                   if all(max(a,c)<=min(b1,d)+gap for (a,b1),(c,d) in zip(bounds[i],b))}
        if not neighbors-connected:
            raise ValueError("Detached model components")
        connected.update(neighbors)
    scale=2.65/max(high-low)
    center=Vector(((low.x+high.x)/2,(low.y+high.y)/2,low.z))
    for obj in made:
        obj.location=(obj.location-center)*scale
        obj.scale*=scale
    recipe["pivot"]=(Vector(recipe["pivot"])-center)*scale
    recipe["target"]=(high.z-low.z)*scale*.5
    box("Plinth",(0,0,-.16),(22,22,.3),paint("Slate",(.025,.05,.084)))
    cylinder("Display",(0,0,-.085),1.83,.16,paint("Base",(.07,.12,.16)))
    cylinder("Light strip",(0,0,-.04),1.835,.022,paint("Trim",(.05,.84,.72)))
    bpy.context.view_layer.update()


def bake(scene, camera, prop, track, output):
    rig=track.get("recipe")
    world=track.get("entity_world")
    if world:
        import entity_scene
    trace=[]
    shots, fps = track["shots"], track["fps"]
    choreography=track.get("actions",[])
    from cinematic_profiles import action_envelope
    from cinematic_assets import assembly_separation, separation_offset, suspension_displacement
    theme=track.get("theme") or "midnight teal"
    actions = [(w,t) for shot in track["plan"] if shot["subject"]==prop for w,t in shot["words"]]
    def cue(*keys):
        return next((t for w,t in actions if w in keys),1e6)
    fall = cue("collapse","collapsed","collapses","broke")
    rise = cue("rise","rising","rose","flooded","overflow")
    brace = cue("reinforced","reinforcing","reinforce","built","rebuild")
    restore = cue("restored","rebuilt","repaired","fixed","repairing","reinforcing")
    if restore < fall:
        restore = 1e6
    reopen = cue("reopened","reopens","reopen","resumed")
    bump_at = cue("bump","bumps","pothole","potholes")
    def ease(x):
        x=max(0,min(1,x))
        return x*x*(3-2*x)
    def matrix(obj):
        return [c for col in obj.matrix_world.col for c in col[:3]]
    objects = [o for o in scene.objects if o.type=="MESH"]
    base = [(o,o.location.copy()) for o in objects]
    graph=bpy.context.evaluated_depsgraph_get()
    rotations = [o.rotation_euler.to_matrix() for o in objects]
    schedule=track.get("preview_schedule")
    if schedule is not None and (not world or not track.get("native_preview") or track.get("native_render") or len(schedule)!=len(shots)):
        raise ValueError("Sparse evaluation is only valid for entity previews")
    native_schedule=track.get("native_pose_schedule")
    if native_schedule is not None:
        native=track.get("native_render")
        from frame_partition import native_pose_schedule
        if (schedule is not None or not native or not world or not world.get("adaptive")
                or native_schedule!=native_pose_schedule(shots,world,native["sample_indices"],
                                                         include_trace=bool(track.get("entity_trace")))):
            raise ValueError("Invalid sparse native partition pose schedule")
    pose_schedule=native_schedule if native_schedule is not None else schedule
    with open(output,"wb") as stream:
        def floats(values):
            array("f",values).tofile(stream)
        stream.write(struct.pack("ii",len(objects),sum(map(len,pose_schedule)) if pose_schedule is not None else sum(s["stop"]-s["first"] for s in shots)))
        for obj in objects:
            shader=obj.data.materials[0].node_tree.nodes.get("Principled BSDF")
            floats([255*c**.46 for c in shader.inputs["Base Color"].default_value[:3]])
            floats([1-shader.inputs["Roughness"].default_value])
            mesh=obj.evaluated_get(graph).data
            mesh.calc_loop_triangles()
            stream.write(struct.pack("i",len(mesh.loop_triangles)))
            floats(c for tri in mesh.loop_triangles for v in tri.vertices for c in mesh.vertices[v].co)
        camera_ends={}
        for segment in reversed(shots):
            camera_ends.setdefault(segment.get("camera_start",segment["first"]),segment["stop"])
        shot_offsets=[]
        offset=0
        for shot in shots:
            shot_offsets.append(offset)
            offset+=shot["stop"]-shot["first"]
        sample_durations=[]
        sample_indices=(track.get("native_render") or {}).get("sample_indices")
        sample_indices=set(sample_indices) if sample_indices is not None else None
        checkpoint=None
        reused_native=set()
        if (track.get("native_render") or {}).get("checkpoint"):
            from native_checkpoint import FrameCheckpoint
            checkpoint=FrameCheckpoint(track)
            reused_native=checkpoint.start()
        for index,shot in enumerate(shots):
            text={w for w,t in shot["words"]}
            reverse=bool(text & {"drop","drops","lost","down","empty","drain","fall","decrease","spent","paid"})
            at=next((t for w,t in shot["words"] if w in {
                "tap","taps","pay","paid","stop","stops","rises","rise","fall","drops","opens",
                "floods","charges","lost","drain","turn","grows","drive","moves"}),shot["at"])
            preview=track.get("native_preview")
            preview_frames=set()
            if preview:
                from rendered_semantics import preview_samples
                midpoint=(shot["first"]+shot["stop"]-1)//2
                preview_frames={midpoint} if preview=="midpoint" else {f for f,_,_ in preview_samples(shot,fps)}
            frames=range(shot["first"],shot["stop"])
            if schedule is not None:
                frames=schedule[index]
                if not preview_frames.issubset(frames) or frames!=sorted(set(frames)) or frames[0]!=shot["first"] or frames[-1]!=shot["stop"]-1:
                    raise ValueError("Incomplete preview frame schedule")
            if native_schedule is not None:
                frames=native_schedule[index]
            for frame in frames:
                t=frame/fps
                u=(frame-shot["first"])/(shot["stop"]-shot["first"])
                progress=ease((t-at)/max(.45,shot["stop"]/fps-at))
                level=1-progress if reverse else progress
                broken=ease((t-fall)/.85)*(1-ease((t-min(restore,reopen))/1.15))
                water=.52*ease((t-rise)/1.5)*(1-ease((t-brace)/2))
                if rig:
                    separation=assembly_separation(actions,t)
                    from mathutils import Matrix
                    axis=rig["axis"]
                    phase=(t-shot["at"])
                    rot={"spin":phase*2.6,"swing":.46*math.sin(phase*3)}.get(rig["action"],0)
                    spin=Matrix.Rotation(rot,3,axis)
                    shift=Vector((0,0,0))
                    if rig["action"]=="lift":
                        shift.z=.45*(1-ease(u))
                    elif rig["action"]=="slide":
                        shift["XYZ".index(axis)]=.28*math.sin(phase*3)
                if prop=="reaction":
                    pose=reaction.state(shot,t,fps)
                elif prop in tech_scenes.GROUPS:
                    action,direction=tech_scenes.persistent_clock(track["plan"],shot,t,fps)
                for i,(o,p) in enumerate(base):
                    n=o.name
                    o.location=p
                    # Procedural scenery is static, never a narrative actor.
                    if n.startswith("Environment "):
                        continue
                    if o.get("action_visual"):
                        _animate_action(o,p,t)
                        role=o.get("action_role")
                        if role in {"state","barrier","removed","open","record","record_line","process"}:
                            current=choreography[o["action_id"]]
                            later=any(c["object_id"]==current["object_id"] and c["at"]<=t
                                      and c["at"]>current["at"] and c["kind"] in
                                      {"change","restore","fail","remove","block","open","record","confirm"}
                                      for c in choreography)
                            if later: o.location.y=5
                        if o.get("target_offset") and o.location.y<4:
                            o.location+=Vector(o["target_offset"])
                        continue
                    if rig:
                        if o.get("mobile"):
                            o.location=rig["pivot"]+spin@(p-rig["pivot"])+shift
                            o.rotation_euler=(spin@rotations[i]).to_euler()
                        if o.get("assembly_component") and separation:
                            o.location+=Vector(separation_offset(p,rig["pivot"],separation))
                        if o.get("cutaway_panel"):
                            # A narrated cutaway opens a physical panel, exposing the interior.
                            # The mesh remains in the shared native and exported geometry.
                            from cinematic_assets import panel_reveal
                            o.location.x+=1.8*panel_reveal(actions,t)
                    elif prop=="reaction":
                        reaction.animate(o,p,shot,t,pose)
                    elif prop in tech_scenes.GROUPS:
                        tech_scenes.animate(o,p,i,u,t,text,action,direction)
                    elif prop=="helix" and not n.startswith("Background"):
                        from mathutils import Matrix
                        spin=Matrix.Rotation(t*1.45,3,"Z")
                        o.location=spin@p
                        o.rotation_euler=(spin@rotations[i]).to_euler()
                    elif prop=="bridge":
                        if n.startswith("Span"):
                            angle=broken*.56
                            o.rotation_euler.x=angle
                            o.location.y=p.y*math.cos(angle)-(p.z-1.1)*math.sin(angle)
                            o.location.z=1.1-.96*broken+p.y*math.sin(angle)+(p.z-1.1)*math.cos(angle)
                        elif n.startswith("Spray"):
                            flight=(t-fall-.55-(i%4)*.05)/.85
                            o.location=(math.sin(i*2)*(.65+flight*.64),-.8+math.cos(i)*flight,
                                        4*flight*(1-flight)*(1+i%5*.22) if 0<flight<1 else -2)
                        elif n.startswith("Brace"):
                            stage=(p.x>0)*2+(p.y>0)
                            o.location.z-=1.3*(1-ease((t-brace-stage*.65)/1.15))
                        elif n.startswith("Auto"):
                            travel=min(5,max(0,fall+.55-t)) if fall<100 else 0
                            if fall>100 and reopen>100:
                                travel=3-(t*1.6)%9
                            o.location.y+=(-1)**int(n[4])*(travel-2.45*max(0,t-reopen-.9))
                            if o.location.y*(-1)**int(n[4]) < -6:
                                o.location.y=(-1)**int(n[4])*(6-(6-o.location.y*(-1)**int(n[4]))%12)
                        elif n.startswith(("River","Current")):
                            o.location.z+=water
                            if n.startswith("Current"):
                                o.location.x=(p.x+t*(1.3+i%4*.23))%10-5
                    elif n.startswith(("Car body","Cabin","Tyre","Hub","Headlight","Wheel detail lug","Side mirror","Rear bumper")):
                        travel=(3.4-5.8*ease((progress-.21)/.79) if not reverse else 3.4-1.25*progress) if prop=="road" else 2.5-(2.5 if text & {"stop","stops","stopped"} else 5)*progress
                        o.location.y+=travel
                        if not n.startswith(("Tyre","Hub","Wheel detail lug")):
                            o.location.z+=suspension_displacement(t-bump_at)
                        radius=.27 if prop=="road" else .28
                        angle=travel/radius
                        if n.startswith(("Tyre","Hub","Wheel detail lug")):
                            from mathutils import Matrix
                            spin=Matrix.Rotation(angle,3,"X")
                            o.rotation_euler=(spin@rotations[i]).to_euler()
                            if n.startswith("Wheel detail lug"):
                                axle=.68 if prop=="road" else .78
                                center=Vector((p.x,axle if p.y>0 else -axle,.28 if prop=="road" else .32))
                                o.location=center+spin@(p-center)+Vector((0,travel,0))
                    elif n.startswith("Rain"):
                        o.location.z=(i*.74-4.7*t)%3 if text & {"rain","rainfall","raining","storm"} else -1
                    elif n.startswith("Standing water"):
                        o.scale.x=o.scale.y=.36+1.8*level+.045*math.sin(t*6+i)
                    elif n.startswith("Coin"):
                        height=0 if p.z < .30 else max(0,1-(level*1.55-int(n.split(".")[-1] if "." in n else 0)*.058)*2)
                        o.location.z+=height*2.2
                    elif n.startswith("Screen content"):
                        o.location.y+=.26*(level-.5)
                        o.scale.x=.24+.76*ease(progress*2-p.y)
                    elif n.startswith("Charge"):
                        o.scale.z=.02+.98*ease(level*6-(p.x+.25)*10)
                    elif n.startswith("Entrance"):
                        o.location.x+=.55*level
                    elif n.startswith("Icosphere"):
                        o.location.x+=.12*math.sin(t*3+i)
                        o.scale=(.6+.55*level,)*3
                    elif n.startswith(("Road barrier","Reflective stripe")):
                        o.location.x=p.x*(.26+.74*ease(progress*3))
                if world:
                    entity_scene.animate(world,shot,frame,base)
                indoor=prop in {"phone","money","power"}
                angle=(.36,.89,-.54,.21)[index%4]+.36*(u-.5)
                distance=(2.9 if indoor else 5.6)*(1-.14*ease(u))
                height=3.45 if indoor else 3.25
                target=.57 if indoor else .78
                if prop=="helix":
                    angle=.28*math.sin(.88*t)
                    height,target,distance=.6*math.cos(t),.45*math.cos(t),5.25+.50*math.sin(t)
                if prop=="building":
                    distance,height,target=7.6-.85*u,3.4,1.3
                if prop=="bridge":
                    distance=(7.5,6,5.7,7.4)[index%4]*(1-.13*u)
                    height=(6.5,4.3,3.3,8)[index%4]
                    target=.93-.44*broken
                if rig:
                    angle=.54-.72*ease(u)+.12*math.sin(t)
                    target=rig["target"]
                    height=target+1.6-.65*u
                    distance=8.25-.86*ease(u)
                if prop in tech_scenes.GROUPS:
                    first=shot.get("camera_start",shot["first"])
                    u=(frame-first)/max(1,camera_ends[first]-first-1)
                    angle=.42-.72*ease(u)
                    distance=(6.75 if prop=="wearable" else 5.85)-.61*ease(u)
                    height,target=2.62-.68*u,1.34
                    if prop=="silicon":
                        angle=-.55+.93*ease(u)
                        distance,height,target=5.7-1.45*ease(u),4.35+1.54*u,1.2
                    elif prop in {"handset","tablet","notebook","update"}:
                        distance=(7.3 if prop=="notebook" else 5.98)-.84*ease(u)
                        target=1.19 if prop=="notebook" else 1.68
                        height=target+1.41-.98*ease(u)
                    elif prop in {"storage","network"}:
                        angle=-.64+1.18*ease(u)
                        distance,height,target=6.74-.65*u,3.57-1.2*u,1.36
                if prop in tech_scenes.GROUPS:
                    composition=shot.get("composition")
                    if composition=="detail":
                        distance*=.85
                        height-=.15
                    elif composition=="tracking":
                        angle+=.25*math.sin(math.pi*u)
                        distance*=.96
                if prop=="reaction":
                    angle,distance,height,target=reaction.camera(shot,t,pose)
                cue=next((event for event in reversed(choreography) if event["at"]<=t),None)
                if cue:
                    elapsed=t-cue["at"]
                    focus=action_envelope(elapsed,theme,cue["kind"],prop)
                    distance*=1-.095*focus
                    angle+=.08*focus
                    if cue["kind"] in {"scan","verify","compare"}:
                        height+=.12*focus
                camera.location=(distance*math.sin(angle),-distance*math.cos(angle),height)
                focus_target=Vector((0,0,target))
                if prop in tech_scenes.GROUPS and shot.get("composition")=="detail":
                    from scene_environment import action_anchor
                    for named in shot.get("objects",[]):
                        anchor=action_anchor(named,objects)
                        if anchor is not None:
                            focus_target.x=max(-.45,min(.45,anchor.x*.5))
                            focus_target.z=max(.65,min(1.95,anchor.z))
                            break
                if world:
                    from cinematic_finish import world_camera
                    design=world_camera(world,shot,frame,theme)
                    focus_target=Vector(design["target"])
                    camera.location=design["location"]
                    if world.get("adaptive"):
                        from cinematic_stage import light_pose,visibility
                        light_pose(scene,design,aim)
                        visibility(base,set(design["entities"]),design["location"])
                        # An explicit hero/inspection repair suppresses incidental
                        # geometry beyond the audited spoken subject. State is
                        # still evaluated on the original absolute world clock.
                        if shot.get("native_variant") in {"hero","inspection"}:
                            focus_ids=set(design["entities"])
                            for obj,_ in base:
                                if obj.get("entity_id") and obj["entity_id"] not in focus_ids:
                                    obj.hide_render=True
                    if track.get("native_render") or track.get("native_preview"):
                        camera.data.lens=design["lens"]
                        camera.data.dof.aperture_fstop=design["aperture"]
                aim(camera,focus_target)
                if track.get("native_render") or track.get("native_preview"):
                    camera.data.dof.focus_distance=(camera.location-focus_target).length
                    if not world:
                        camera.data.dof.aperture_fstop={"detail":5.6,"tracking":7.1,"establish":9.5}.get(shot.get("composition"),7.1)
                bpy.context.view_layer.update()
                if world and track.get("entity_trace"):
                    # Record actual evaluated mesh transforms at meaningful boundaries.
                    for action in world["actions"]:
                        from frame_partition import action_checkpoints
                        checkpoints=action_checkpoints(action)
                        if frame in checkpoints:
                            entities={action["actor"],action["target"]}
                            humans=[]
                            for actor in scene.objects:
                                if actor.get("human_entity") not in entities:continue
                                if actor.type!="ARMATURE":continue
                                joints={name:list(actor.matrix_world@actor.pose.bones[name].head)
                                        for name in ("l-upper","r-upper","l-fore","r-fore","l-hand","r-hand","l-foot","r-foot")}
                                tips={name:list(actor.matrix_world@actor.pose.bones[name].tail)
                                      for name in ("l-hand","r-hand","l-foot","r-foot")}
                                humans.append(dict(entity=actor["human_entity"],joints=joints,tips=tips))
                            trace.append(dict(frame=frame,action_id=action["id"],human_joints=humans,
                                transforms=[dict(entity=o["entity_id"],role=o["entity_role"],
                                    name=o.name,world_translation=list(o.matrix_world.translation),
                                    world_matrix=matrix(o),visible=not o.hide_render)
                                    for o in objects if o.get("entity_id") in entities]))
                # Optional bounded native preview of the actual animated scene.
                native=track.get("native_render")
                if native:
                    native_index=shot_offsets[index]+frame-shot["first"]
                    if (sample_indices is None or native_index in sample_indices) and native_index not in reused_native:
                        scene.render.filepath=str(Path(native["directory"])/("frame-%06d.png"%native_index))
                        import time
                        started=time.monotonic()
                        result=bpy.ops.render.render(write_still=True)
                        if "FINISHED" not in result:
                            raise RuntimeError("Native Blender frame did not finish")
                        if checkpoint:checkpoint.commit(native_index)
                        sample_durations.append(time.monotonic()-started)
                        if native.get("deadline") and native.get("quality_contract")=="native-hd-v1":
                            from hosted_render import check_projection
                            left=native["deadline"]-time.monotonic()
                            if left<=0:raise RuntimeError("Native render worker deadline reached")
                            total=len(sample_indices) if sample_indices is not None else sum(s["stop"]-s["first"] for s in shots)
                            remaining=total-len(reused_native)-len(sample_durations)
                            projected=check_projection(sample_durations,remaining,left)
                            if projected is not None and len(sample_durations)%30==4:
                                print(f"HD native progress {len(reused_native)+len(sample_durations)}/{total}; projected remaining {projected/60:.1f}min",flush=True)
                # Always evaluate poses and trace joints. Only skip the pixel
                # render for an identical in-process preview, never the master.
                if frame in preview_frames and not (schedule is not None and frame in track.get("reused_previews",())):
                    scene.render.filepath=str(Path(output).parent / ("preview-%06d.png"%frame))
                    try:
                        bpy.ops.render.render(write_still=True)
                    except RuntimeError as error:
                        # Some distro Blender builds omit OpenImageDenoise.
                        # This is only the low-cost preview; never silently
                        # change an explicitly configured native master.
                        if scene.render.engine!="CYCLES" or not scene.cycles.use_denoising or "denoise" not in str(error).lower():raise
                        print("Preview denoiser unavailable; rerendering at 12 samples",flush=True)
                        scene.cycles.use_denoising=False
                        scene.cycles.samples=max(12,scene.cycles.samples)
                        bpy.ops.render.render(write_still=True)
                floats(matrix(camera)+[1920*camera.data.lens/36])
                for obj in objects:
                    floats(matrix(obj))
    if world and track.get("entity_trace"):
        Path(track["entity_trace"]).write_text(json.dumps(trace,indent=2))
    if checkpoint:checkpoint.complete()


def render(prop, track, output):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    asphalt = paint("Asphalt", (.035,.043,.046), .73)
    concrete = paint("Concrete", (.27,.29,.31), .82)
    black = paint("Charcoal", (.018,.024,.038), .42)
    silver = paint("Brushed metal", (.36,.39,.46), .28, .7)
    glass = paint("Reflective glass", (.025,.12,.20), .16, .35)
    blue = paint("Enamel paint", (.025,.20,.32), .27, .38)
    warm = paint("Warm accent", (.93,.50,.12), .37)
    green = paint("Leaves", (.08,.23,.069), .8)
    white = paint("Painted lines", (.82,.86,.81), .51)
    indoor = prop in {"phone","money","power"}
    data=json.loads(Path(track).read_text())
    if prop=="entity_world":
        import entity_scene
        entity_scene.build(data["entity_world"],box,cylinder,paint)
    elif prop=="reaction":
        reaction.build(box,cylinder,paint)
    elif prop in tech_scenes.GROUPS:
        tech_scenes.build(prop,box,cylinder,paint)
    elif prop not in {"bridge","helix","assembly"}:
        box("Surface", (0,0,-.16), (26,26,.3), concrete if indoor else asphalt)

    if prop in tech_scenes.GROUPS or prop=="entity_world":
        pass
    elif prop=="assembly":
        assemble(data["recipe"],data)
    elif prop == "helix":
        molecule()
    elif prop == "bridge":
        bridge_set(asphalt, concrete, warm, white, blue, glass, black, green)
    elif indoor:
        box("Worktop", (0,0,.12), (7,6,.24), black)
        for x in (-3.5, 3.5):
            box("Studio wall", (x,3,1.1), (3,.2,2.8), concrete)
    else:
        for side in (-1,1):
            box("Pavement", (side*2.5,0,.06), (1.35,20,.15), concrete)
            for n in range(5):
                x,y = side*(3.7+n%2*.6), 2.2+n*1.65
                h = 2.3+(n%3)*.65
                box("Street frontage", (x,y,h/2), (1.35,1.3,h), concrete)
                for floor in range(2):
                    box("Window", (x,y-.662,.8+floor*.58), (.85,.035,.32), glass)
        for y in range(-6,8,2):
            box("Lane marking", (0,y,.005), (.055,.85,.012), white, .005)

    if prop == "vehicle":
        box("Car body", (0,0,.49), (1.35,2.5,.51), blue, .13)
        box("Cabin glass", (0,.13,.92), (1.07,1.24,.42), glass, .14)
        for x in (-.64,.64):
            for y in (-.78,.78):
                cylinder("Tyre", (x,y,.32), .28,.16,black,(0,math.pi/2,0))
                cylinder("Hub", (x*1.13,y,.32), .15,.04,silver,(0,math.pi/2,0))
            box("Headlight", (x*.78,-1.25,.57), (.30,.035,.15), white)
    elif prop == "building":
        box("Facade", (0,0,1.36), (2.1,1.45,2.7), concrete)
        box("Entrance", (0,-.746,.52), (.57,.05,1.04), glass)
        for x in (-.72,0,.72):
            for z in (1.32,1.91,2.48):
                box("Window panel", (x,-.75,z), (.45,.06,.37), glass)
    elif prop == "water":
        for j in range(38):
            box("Rain",((j*.57)%3-1.5,(j*.74)%3-1.5,1),(.012,.012,.12),silver,.003)
        reflection = paint("Wet surface", (.045,.12,.16), .10, .45)
        for x,y,r in ((0,0,.8),(.5,.35,.59),(-.5,.3,.41)):
            cylinder("Standing water", (x,y,.023), r,.02,reflection)
        box("Drain frame", (1,.65,.015), (.55,.63,.06), silver)
        for n in range(5):
            box("Drain slots", (1,.42+n*.11,.049), (.45,.047,.017), black)
    elif prop == "road":
        box("Car body", (0,0,.49), (1.12,2.15,.48),blue,.11)
        box("Cabin glass", (0,.12,.87), (.98,1.2,.41),glass,.12)
        for x in (-.52,.52):
            for y in (-.68,.68):
                cylinder("Tyre",(x,y,.28),.27,.14,black,(0,math.pi/2,0))
        for x in (-1.55,1.55):
            for y in (-.8,.8):
                box("Road barrier", (x,y,.30), (.63,.16,.58), white)
                box("Reflective stripe", (x,y-.089,.33), (.55,.026,.14), warm)
    elif prop == "nature":
        for x,y,height in ((0,0,1.05),(.8,1.15,1.25),(-.8,.7,.86)):
            cylinder("Tree trunk",(x,y,height*.46),.09,height*.92,warm)
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=.54, location=(x,y,height))
            bpy.context.object.data.materials.append(green)
    elif prop == "phone":
        box("Phone chassis", (0,0,.38), (1.03,1.92,.21), silver,.095)
        box("Screen glass", (0,0,.49), (.95,1.83,.055), glass,.079)
        for y in (-.48,-.16,.16,.48):
            box("Screen content", (0,y,.522), (.68,.16,.012), blue,.021)
    elif prop == "money":
        for x,y,count in ((-.48,-.15,4),(.12,.22,7),(.55,-.32,2)):
            for n in range(count):
                cylinder("Coin", (x,y,.26+n*.055), .31,.048,warm)
                cylinder("Coin relief", (x,y,.286+n*.055), .23,.009,silver)
    elif prop == "power":
        box("Power unit", (0,0,.61), (1.28,.91,.73), blue,.085)
        box("Control panel", (0,-.47,.70), (.76,.04,.30), glass)
        for x in (-.31,0,.31):
            cylinder("Terminal", (x,0,1.06), .095,.19,silver)
        for i in range(6):
            box("Charge",(-.25+i*.1,-.5,.70),(.074,.02,.22),warm,.005)
    elif prop not in tech_scenes.GROUPS and prop not in {"bridge","helix","assembly","entity_world"}:
        raise ValueError("Unsupported real-world scene")

    if prop in {"vehicle","road"}:
        from cinematic_assets import vehicle_details
        vehicle_details(box,cylinder,silver,black,glass,white,road=prop=="road")
    if prop!="entity_world":
        _action_geometry(data.get("actions",[]))

    from visual_theme import choose, recolor, PALETTES
    theme=data.get("theme") or choose(data.get("plan") or data.get("shots") or [])
    from procedural_environment import build as build_environment
    environment=(data.get("entity_world") or {}).get("layout")
    adaptive=(data.get("entity_world") or {}).get("adaptive")
    if not adaptive:build_environment(prop,theme,box,concrete,environment)
    if prop!="assembly":
        for material in bpy.data.materials:
            if material.use_nodes:
                shader=material.node_tree.nodes.get("Principled BSDF")
                if shader:
                    color=shader.inputs["Base Color"]
                    color.default_value=(*recolor(theme,material.name,tuple(color.default_value[:3])),1)
        print("Episode visual theme:",theme)
    if data.get("native_preview") or data.get("native_render"):
        from environment_finish import refine_materials
        refine_materials()
        from photographic_materials import refine as refine_photo_materials
        refine_photo_materials()
    camera_data = bpy.data.cameras.new("Portrait lens")
    camera_data.lens = 43
    camera = bpy.data.objects.new("Camera", camera_data)
    scene.collection.objects.link(camera)
    native=data.get("native_render")
    if data.get("native_preview") or native:
        scene.camera=camera
        camera_data.sensor_fit="VERTICAL"
        camera_data.sensor_height=36
        camera_data.dof.use_dof=True
        camera_data.dof.aperture_fstop=5.6
        settings=native or data.get("preview_render") or dict(width=180,height=320,samples=8,engine="CYCLES")
        if settings["engine"]=="EEVEE":
            scene.render.engine="BLENDER_EEVEE_NEXT" if bpy.app.version>=(4,2,0) else "BLENDER_EEVEE"
            if hasattr(scene,"eevee") and hasattr(scene.eevee,"taa_render_samples"):
                scene.eevee.taa_render_samples=settings["samples"]
            # On software rasterizers, re-rendering every lamp shadow map for
            # each AA sample dominates. Keep key shadows and static filtering.
            if native and settings.get("quality_contract") and hasattr(scene,"eevee"):
                if hasattr(scene.eevee,"use_soft_shadows"):
                    scene.eevee.use_soft_shadows=False
                if hasattr(scene.eevee,"shadow_cube_size"):
                    scene.eevee.shadow_cube_size="512"
        else:
            scene.render.engine="CYCLES"
            scene.cycles.device=settings.get("device","CPU")
            if scene.cycles.device=="GPU":
                prefs=bpy.context.preferences.addons["cycles"].preferences
                backend=settings.get("gpu_backend","CUDA")
                prefs.compute_device_type=backend
                prefs.get_devices()
                available=[d for d in prefs.devices if d.type==backend]
                if not available:
                    raise RuntimeError("Requested Cycles GPU unavailable: "+backend)
                for d in prefs.devices:
                    d.use=d.type==backend
            if not native and data.get("native_preview") and settings.get("denoise"):
                import _cycles
                if getattr(_cycles,"with_openimagedenoise",None) is False:
                    print("Preview: OpenImageDenoise unavailable, using 12+ samples",flush=True)
                    settings=dict(settings,denoise=False,samples=max(12,settings["samples"]))
            scene.cycles.samples=settings["samples"]
            scene.cycles.use_adaptive_sampling=True
            scene.cycles.adaptive_threshold=.035 if settings["samples"]>=12 else .06
            scene.cycles.use_denoising=settings.get("denoise",False)
            scene.cycles.max_bounces=5
            scene.cycles.diffuse_bounces=2
            scene.cycles.glossy_bounces=3
            scene.cycles.transmission_bounces=3
            scene.cycles.filter_width=1.0
            scene.render.use_persistent_data=True
            if settings.get("denoise",False) and hasattr(scene.cycles,"denoiser"):
                # Some Blender builds omit OIDN. The master must fail closed;
                # previews can use the existing explicit fallback.
                try:scene.cycles.denoiser="OPENIMAGEDENOISE"
                except TypeError:
                    if native:raise RuntimeError("Native Cycles profile requires OpenImageDenoise; use the EEVEE CPU profile")
            if hasattr(scene.cycles,"denoising_input_passes"):
                scene.cycles.denoising_input_passes="RGB_ALBEDO_NORMAL"
        scene.render.resolution_x=settings["width"]
        scene.render.resolution_y=settings["height"]
        scene.render.resolution_percentage=100
        scene.render.image_settings.file_format="PNG"
        scene.render.image_settings.color_mode="RGB"
        scene.render.image_settings.compression=55 if settings.get("quality_contract") else 15
        if adaptive:
            from cinematic_stage import lights
            lights(scene,theme,aim,data.get("entity_world"))
        else:
            from cinematic_finish import lighting
            lighting(scene,theme,prop,data.get("entity_world"),aim)
    if data.get("native_render") and adaptive and settings["engine"]=="EEVEE" and settings.get("quality_contract"):
        for lamp in scene.objects:
            if lamp.type=="LIGHT" and lamp.name in {"Adaptive top","Adaptive fill"}:
                lamp.data.use_shadow=False
    bake(scene,camera,prop,data,output)


if __name__ == "__main__":
    render(*sys.argv[sys.argv.index("--")+1:])

"""Native Blender scene graph: reusable detailed assets, a complete studio,
spatially persistent entities and physically animated state/transfer cues."""
import math
from mathutils import Vector
from entity_world import snapshot


def build(world, box, cylinder, paint):
    import bpy
    graphite=paint("Graphite body",(.025,.035,.05),.29,.65)
    titanium=paint("Satin titanium",(.33,.4,.48),.25,.85)
    glass=paint("Deep display glass",(.018,.10,.15),.16,.3)
    teal=paint("Cyan indicator",(.02,.62,.68),.25,.2)
    amber=paint("Amber indicator",(.95,.34,.035),.3,.1)
    red=paint("Blocked indicator",(.8,.025,.07),.32)
    paper=paint("Ivory paper",(.88,.9,.82),.7)
    rubber=paint("Soft matte polymer",(.06,.09,.12),.55)
    for material,color in ((teal,(.015,.38,.42,1)),(amber,(.5,.12,.01,1)),(red,(.55,.01,.025,1))):
        shader=material.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Emission Color"].default_value=color
        shader.inputs["Emission Strength"].default_value=.6
    floor=paint("Dark concrete floor",(.018,.032,.051),.62,.05)
    table=paint("Brushed workstation",(.045,.10,.145),.29,.57)
    wall=paint("Midnight architectural panels",(.018,.038,.075),.71,.05)
    # Open technical exhibition studio; each bay is a fixed spatial anchor.
    rows=max(1,math.ceil(len(world["entities"])/3))
    box("Continuous studio floor",(0,(rows-1)*1.125,-.11),(18,rows*2.25+10,.22),floor,.02)
    rear=(rows-1)*2.25+2.2
    box("Continuous architectural back wall",(0,rear,2.5),(9,.16,5),wall,.035)
    for i in range(9):
        x=i-4
        box("Recessed vertical wall panel",(x,rear-.105,2.5),(.89,.12,4.75),wall,.025)
        if i%2==0:
            box("Wall light inlay",(x+.42,rear-.18,2.5),(.045,.03,4.48),teal,.008)
    for j in range(rows+2):
        box("Floor light rail",(0,j*2.25-1.25,.022),(7.6,.035,.018),teal,.004)
    for x in (-7.5,7.5):
        box("Studio side wall",(x,(rows-1)*1.125+1.7,1.8),(.12,rows*2.25+2,3.6),wall)
        for j in range(rows+2):
            box("Recessed architectural strip",(x*.985,j*2.25+.35,1.8),(.04,.055,3.2),titanium)
    layout=world.get("layout","workbench")
    # Architectural context uses a distinct fixed set, not a blank background.
    if layout in {"network lab","operations center"}:
        for j in range(rows):
            for x in (-3.65,3.65):
                box("Equipment cabinet",(x,j*2.25,1.28),(.75,1.18,2.55),graphite,.055)
                for k in range(5):
                    box("Cabinet rack face",(x,j*2.25-.604,.42+k*.43),(.63,.035,.34),titanium,.025)
                    box("Cabinet link light",(x+.20,j*2.25-.629,.42+k*.43),(.09,.012,.035),teal,.004)
    elif layout=="studio":
        for x in (-3.8,3.8):
            box("Acoustic studio panel",(x,(rows-1)*1.125,1.75),(.15,rows*2.25+2,2.7),rubber,.04)
    else:
        for j in range(rows):
            box("Workbench utility shelf",(3.4,j*2.25,1.0),(.7,1.7,.12),titanium)
            for k in range(3):
                box("Workbench storage case",(3.4,j*2.25-.55+k*.55,1.24),(.56,.47,.38),rubber)
    from cinematic_finish import architecture_details
    architecture_details(world,box,cylinder,paint)
    from environment_finish import set_dressing
    set_dressing(world,box,cylinder,paint)
    materials={"metal":titanium,"glass":glass,"polymer":rubber,"paper":paper,"fabric":rubber}
    for e in world["entities"]:
        eid=e["id"]; kind=e["kind"]; origin=Vector(e["position"])
        body=materials.get(e["material"],titanium)
        def b(name,loc,size,mat=body,bevel=.035,role="body"):
            o=box(eid+" "+name,origin+Vector(loc),size,mat,bevel)
            o["entity_id"]=eid; o["entity_role"]=role
            return o
        def label(name,loc,value,size,material):
            bpy.ops.object.text_add(location=origin+Vector(loc),rotation=(math.pi/2,0,0))
            o=bpy.context.object
            o.name=eid+" "+name
            o.data.body=value
            o.data.size=size
            o.data.align_x="CENTER"
            o.data.align_y="CENTER"
            o.data.extrude=.001
            o.data.materials.append(material)
            bpy.ops.object.convert(target="MESH")
            o["entity_id"]=eid; o["entity_role"]="body"
        def c(name,loc,r,d,mat=body,rot=(0,0,0),role="body"):
            o=cylinder(eid+" "+name,origin+Vector(loc),r,d,mat,rot)
            o["entity_id"]=eid; o["entity_role"]=role
            return o
        # Fixed supports are separate from removable equipment.
        if kind in {"server","resolver","cache","queue"}:
            box(eid+" floor equipment base",(origin.x,origin.y,.03),(1.25,1.02,.06),graphite,.025)
            label("equipment identification",(0,-.535,.13),kind.upper().replace("_"," "),.085,paper)
        elif kind!="person":
            # Real work surface and legs rather than an identical solid exhibition pedestal.
            box(eid+" work surface",(origin.x,origin.y,.79),(1.60,1.42,.12),table,.05)
            for sx in (-1,1):
                for sy in (-1,1):
                    box(eid+" workstation leg",(origin.x+sx*.68,origin.y+sy*.59,.37),(.095,.095,.74),graphite,.018)
            box(eid+" worktop edge",(origin.x,origin.y-.716,.79),(1.45,.025,.045),titanium,.008)
            label("equipment identification",(0,-.734,-.055),kind.upper().replace("_"," "),.095,paper)
        if kind in {"phone","tablet"}:
            w,h=(.72,1.22) if kind=="phone" else (1.18,1.37)
            b("machined chassis",(0,0,h/2),(w,.15,h),body,.075)
            b("bezel",(0,-.081,h/2),(w*.94,.025,h*.95),graphite,.04)
            b("display",(0,-.10,h/2),(w*.84,.018,h*.85),glass,.03)
            c("front camera",(0,-.117,h*.94),.035,.015,graphite,(math.pi/2,0,0))
            c("front lens reflection",(0,-.127,h*.94),.014,.008,titanium,(math.pi/2,0,0))
            for j in range(4):
                b("speaker perforation",(-.073+j*.05,-.115,h*.975),(.020,.010,.011),graphite,.003)
            b("side volume rocker",(-w/2-.007,0,h*.68),(.026,.075,.21),titanium,.01)
            b("side power button",(w/2+.007,0,h*.67),(.026,.075,.12),titanium,.01)
            for j in range(4):
                b("interface row",(0,-.114,h*(.22+j*.15)),(w*.65,.013,.09),teal if j==0 else titanium,.01)
        elif kind=="laptop":
            b("keyboard deck",(0,0,.095),(1.42,.95,.15),body,.055)
            b("open screen lid",(0,.44,.65),(1.42,.10,1.02),body,.05)
            b("screen bezel",(0,.38,.65),(1.33,.025,.91),graphite,.035)
            b("screen image",(0,.36,.65),(1.22,.015,.81),glass,.02)
            for x in range(8):
                for y in range(3):
                    b("key",(-.55+x*.155,-.26+y*.15,.176),(.12,.11,.022),graphite,.008)
            b("touchpad",(0,-.38,.178),(.42,.12,.014),titanium,.015)
            for j in range(4):
                b("interface line",(-.25,.349,.37+j*.13),(.64,.013,.044),teal,.004)
        elif kind in {"server","cache","queue","resolver"}:
            b("equipment enclosure",(0,0,.74),(1.15,.90,1.48),graphite,.045)
            for j in range(5):
                z=.19+j*.26
                b("rack module",(0,-.465,z),(1.02,.1,.22),titanium,.018)
                for k in range(5):
                    b("vent",(-.39+k*.105,-.526,z),(.065,.015,.12),graphite,.004)
                b("status LED",(.38,-.53,z),(.065,.018,.045),teal,.006)
                # Recessed rack handles and a second activity indicator create
                # readable real equipment details in close-up shots.
                b("rack handle",(.47,-.56,z),(.055,.13,.15),graphite,.018)
                b("activity pin",(.25,-.53,z),(.035,.018,.035),amber,.004)
        elif kind in {"database","replica"}:
            for j in range(4):
                z=.16+j*.25
                c("data platter",(0,0,z),.54,.21,body)
                c("separator",(0,0,z+.12),.54,.035,graphite)
                b("activity light",(0,-.543,z),(.25,.022,.045),teal,.008)
        elif kind in {"address","hostname"}:
            b(kind+" record board",(0,0,.74),(1.40,.12,1.22),graphite,.05)
            for j,(name,value) in enumerate((("TYPE","ADDRESS"),("KEY","IP"),("VALUE","IP ADDRESS")) if kind=="address" else (("TYPE","NAME"),("KEY","HOST"),("VALUE","HOSTNAME"))):
                z=1.12-j*.34
                b("record field",(0,-.08,z),(1.23,.032,.27),glass,.014)
                label("record "+name,(-.34,-.102,z),name,.095,paper)
                label("value "+name,(.32,-.102,z),value,.105,teal)
        elif kind=="router":
            b("network appliance",(0,0,.19),(1.30,.73,.34),body,.075)
            for j in range(2):
                c("antenna",(-.52+j*1.04,.28,.66),.045,.83,graphite)
            for j in range(6):
                b("port",(-.49+j*.195,-.375,.19),(.12,.026,.11),graphite,.008)
                b("link LED",(-.49+j*.195,-.393,.28),(.06,.015,.022),teal,.004)
        elif kind in {"chip","model"}:
            b("printed circuit substrate",(0,0,.11),(1.40,1.35,.16),rubber)
            for j in range(3):
                for k in range(3):
                    b("silicon package",(-.41+j*.41,-.40+k*.40,.25),(.30,.30,.15),body,.018)
                    for q in range(3):
                        b("contact",(-.50+j*.41+q*.09,-.57+k*.40,.215),(.045,.09,.035),amber,.004)
                        b("circuit trace",(-.50+j*.41+q*.09,-.63+k*.40,.201),(.022,.14,.012),amber,.003)
            for x in (-.59,.59):
                for y in (-.58,.58):
                    c("mounting screw",(x,y,.207),.055,.018,titanium)
        elif kind=="camera":
            b("camera housing",(0,0,.55),(1.15,.62,.72),body,.08)
            c("lens barrel",(0,-.43,.55),.32,.35,graphite,(math.pi/2,0,0))
            c("optical glass",(0,-.62,.55),.25,.03,glass,(math.pi/2,0,0))
            b("mount",(0,0,.13),(.58,.46,.20),titanium)
        elif kind=="glasses":
            for x in (-.36,.36):
                b("lens frame",(x,0,.42),(.64,.10,.46),graphite,.12)
                b("lens",(x,-.058,.42),(.54,.03,.36),glass,.09)
                b("temple arm",(x*1.65,.39,.43),(.085,.78,.075),body,.025)
            b("nose bridge",(0,0,.44),(.18,.10,.10),body,.025)
            c("micro camera",(.59,-.063,.52),.055,.04,titanium,(math.pi/2,0,0))
        elif kind=="person":
            from human_actor import build as build_human
            build_human(eid,origin,paint)
        elif kind=="lock":
            b("lock housing",(0,0,.39),(.76,.35,.65),body,.08)
            for x in (-.22,.22):
                c("shackle side",(x,0,.88),.075,.48,titanium,role="shackle")
            b("shackle top",(0,0,1.08),(.55,.15,.15),titanium,.06,"shackle")
            c("keyway",(0,-.19,.42),.09,.035,graphite,(math.pi/2,0,0))
        else:
            b("document stack" if kind=="document" else "package",(0,0,.24),(1.1,.85,.42),body,.045)
            for j in range(3):
                b("surface detail",(0,-.23+j*.22,.46),(.78,.045,.012),graphite,.004)
        # Real mesh indicators for persistent states. Position off-screen before activation.
        for role,mat in (("active",teal),("blocked",red),("record",amber)):
            b(role+" state indicator",(0,-.72,.27),(1.03,.065,.11),mat,.02,role)
        for j in range(3):
            b("stored data layer "+str(j),(0,-.50,.15+j*.12),(.43,.15,.065),teal,.014,"data_"+str(j))
        b("relationship light",(0,0,.80),(1,.055,.055),teal,.008,"association")
        b("transfer packet",(0,0,.84),(.23,.21,.15),teal,.035,"packet")
        # Actual trajectory markers, not a floating static diagram. The
        # renderer activates these only after the exact narrated send onset.
        for j in range(4):
            c("packet trail "+str(j),(0,0,.84),.052*(1-.13*j),.045,teal,role="trail_"+str(j))
        b("scan beam",(0,-.63,.48),(1.12,.035,.045),teal,.006,"scan")
        b("access shutter",(0,-.67,.65),(1.10,.09,.85),red,.035,"barrier")
    # Retain actual material appearances rather than recoloring the whole graph per cut.


def animate(world, shot, frame, base):
    states=snapshot(world,frame)
    entities={e["id"]:e for e in world["entities"]}
    active=[a for a in world["actions"] if a["frame"]<=frame<=a["end"]]
    for o,p in base:
        eid=o.get("entity_id")
        if not eid: continue
        role=o["entity_role"]; state=states[eid]
        o.location=p
        if role=="rigged":
            o.hide_render=not state["visible"]
            continue
        # Keep articulated segments attached to the same body displacement.
        body_lift=0.0
        for action in active:
            if action["target"]==eid and action["kind"] in {"move","install","remove","restore"}:
                q=(frame-action["frame"])/max(1,action["end"]-action["frame"])
                body_lift+=.10*math.sin(math.pi*q)
                if action["kind"]=="remove": body_lift-=q*.7
        status=state["status"]
        if role=="body":
            if not state["visible"]: o.location.z-=15
            else:
                for a in active:
                    if a["target"]==eid and a["kind"] in {"move","install","remove","restore"}:
                        q=(frame-a["frame"])/max(1,a["end"]-a["frame"])
                        # Settle onto the same persistent position; no fake camera-only action.
                        o.location.z+=.10*math.sin(math.pi*q)
                        if a["kind"]=="remove": o.location.z-=q*.7
        elif role.startswith(("arm_","leg_")):
            # Hierarchical FK: lower segments inherit the upstream joint's
            # transform, then bend at their own joint. Native meshes remain
            # attached; absolute cue timing also works across frame shards.
            from cinematic_assets import joint_angles
            from mathutils import Matrix
            limb,side,segment=role.split("_")
            a=next((a for a in reversed(active) if eid in (a["actor"],a["target"]) and
                    a["kind"] in {"send","confirm","scan","open","verify","move","install"}),None)
            upstream,downstream=joint_angles(frame,a,side,limb) if a and (limb=="arm" or a["kind"]=="move") else (0.,0.)
            origin=Vector(entities[eid]["position"])
            x=(-1 if side=="left" else 1)*(.265 if limb=="arm" else .105)
            pivot=origin+Vector((x,0,1.305 if limb=="arm" else .82))
            joint=origin+Vector((x,0,1.045 if limb=="arm" else .43))
            first=Matrix.Rotation(upstream,3,"X")
            if segment=="lower":
                second=Matrix.Rotation(downstream,3,"X")
                o.location=pivot+first@(joint-pivot+second@(p-joint))
                angle=upstream+downstream
            else:
                o.location=pivot+first@(p-pivot)
                angle=upstream
            # Retain each component's construction orientation.
            if "joint_rest_rotation" not in o:
                o["joint_rest_rotation"]=list(o.rotation_euler)
            rest=o["joint_rest_rotation"]
            o.rotation_euler=(rest[0]+angle,rest[1],rest[2])
            o.location.z+=body_lift if state["visible"] else -15
        elif role=="shackle":
            if not state["visible"]: o.location.z-=15
            elif status in {"open","unlocked","restored"}: o.location.z+=.22
        elif role=="scan":
            a=next((a for a in reversed(active) if a["target"]==eid and a["kind"] in {"scan","verify","compare"}),None)
            if a:
                q=(frame-a["frame"])/max(1,a["end"]-a["frame"])
                o.location.z+=.78*q
            else: o.location.z-=15
        elif role=="barrier":
            if status not in {"blocked","failed","closed"} or not state["visible"]:
                o.location.z-=15
            else:
                a=next((a for a in reversed(active) if a["target"]==eid and a["kind"] in {"block","fail"}),None)
                if a:
                    q=(frame-a["frame"])/max(1,a["end"]-a["frame"])
                    o.location.z-=.8*(1-q)
        elif role.startswith("data_"):
            if not state["visible"] or state["records"]<=int(role[-1]): o.location.z-=15
        elif role=="association":
            a=next((a for a in reversed(active) if a["actor"]==eid and a["kind"]=="compare" and a["target"]!=eid),None)
            if a:
                start=Vector(entities[eid]["position"])+Vector((0,-.76,.66))
                finish=Vector(entities[a["target"]]["position"])+Vector((0,-.76,.66))
                delta=finish-start
                q=(frame-a["frame"])/max(1,a["end"]-a["frame"])
                length=max(.02,delta.length*min(1,q*3))
                o.location=start.lerp(finish,.5)
                o.rotation_euler=delta.to_track_quat("X","Z").to_euler()
                o.scale.x=length
            else:o.location.z-=15
        elif role=="packet" or role.startswith("trail_"):
            a=next((a for a in reversed(active) if a["actor"]==eid and a["kind"] in {"send","confirm"}),None)
            if a:
                q=(frame-a["frame"])/max(1,a["end"]-a["frame"])
                if role.startswith("trail_"):
                    q-=.10*(1+int(role[-1]))
                    if q<0:
                        o.location.z-=15
                        continue
                start=Vector(entities[eid]["position"]); end=Vector(entities[a["target"]]["position"])
                o.location=start.lerp(end,q)+Vector((0,-.32,1.24+.35*math.sin(math.pi*q)))
            else: o.location.z-=15
        else:
            blocked=status in {"blocked","failed","removed","red","closed","off"}
            visible=state["visible"] and ((role=="blocked" and blocked) or
                (role=="record" and state["records"]>0) or
                (role=="active" and status!="idle" and not blocked))
            if not visible: o.location.z-=15
    from human_actor import animate as animate_humans
    animate_humans(world,frame,states)


def focus(world,shot,frame):
    positions={e["id"]:Vector(e["position"]) for e in world["entities"]}
    ids=set(shot.get("entity_ids",[]))
    for a in world["actions"]:
        if a["frame"]<=frame<=a["end"]:
            ids.update((a["actor"],a["target"]))
    chosen=[positions[k] for k in sorted(ids) if k in positions]
    if not chosen: return Vector((0,0,1.3)),6.5
    center=sum(chosen,Vector((0,0,0)))/len(chosen)
    span=max((p-center).length for p in chosen)
    center.z=1.27
    distance=max(4.2,4.9+span*2.9)
    if shot.get("editorial"):
        # Track the receiver of a real narrated interaction without cropping
        # out the initiating object. Absolute action time survives frame shards.
        active=next((a for a in reversed(world["actions"]) if a["frame"]<=frame<=a["end"]+8 and a["target"] in ids),None)
        if active:
            q=max(0,min(1,(frame-active["frame"])/max(1,active["end"]-active["frame"])))
            strength=.15*math.sin(math.pi*q*.75)
            target=positions[active["target"]]
            center.x+=(target.x-center.x)*strength
            center.y+=(target.y-center.y)*strength
            distance*=1+.04*strength
        else:
            cue=next((a for a in reversed(shot.get("entity_focus",[])) if a["frame"]<=frame and a["entity"] in positions),None)
            if cue:
                age=(frame-cue["frame"])/24
                ease=min(1,max(0,age/.28))
                target=positions[cue["entity"]]
                center.x+=(target.x-center.x)*.12*ease
                center.y+=(target.y-center.y)*.12*ease
    return center,distance

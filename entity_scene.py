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
    if world.get("adaptive"):
        from cinematic_stage import build_base
        build_base(world,box,paint)
    else:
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
        elif layout in {"domestic interior","clinical lab","mechanical workshop","commerce studio"}:
            neutral=paint("Environment neutral surface",(.32,.36,.38),.65)
            timber=paint("Environment timber",(.24,.13,.075),.54)
            for j in range(rows):
                y=j*2.25
                if layout=="domestic interior":
                    box("Interior window frame",(3.55,y,1.75),(.10,1.72,1.65),timber,.035)
                    for k in (-.42,.42):box("Window pane",(3.48,y+k,1.75),(.045,.78,1.45),glass,.01)
                    box("Interior console",(3.48,y,.48),(.60,1.68,.92),timber,.055)
                elif layout=="mechanical workshop":
                    box("Workshop steel bench",(3.42,y,.85),(.90,1.64,.16),titanium)
                    for k in range(5):box("Workshop tool drawer",(3.55,y,.17+k*.135),(.58,1.45,.11),graphite,.01)
                elif layout=="clinical lab":
                    box("Clinical examination counter",(3.42,y,.82),(.82,1.65,.16),neutral,.05)
                    box("Clinical cabinet",(3.50,y,.40),(.82,1.51,.66),paper,.055)
                else:
                    for z in (.35,.85,1.35):
                        box("Retail display shelf",(3.45,y,z),(.74,1.66,.09),titanium)
                        for k in range(3):box("Retail carton",(3.45,y-.51+k*.51,z+.22),(.55,.40,.34),neutral,.025)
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
            return o
        def c(name,loc,r,d,mat=body,rot=(0,0,0),role="body"):
            o=cylinder(eid+" "+name,origin+Vector(loc),r,d,mat,rot)
            o["entity_id"]=eid; o["entity_role"]=role
            return o
        # Fixed supports are separate from removable equipment.
        if world.get("adaptive") and kind not in {"doorbell","thermostat"}:
            from cinematic_stage import build_zone
            build_zone(e,box,cylinder,paint,world)
        elif kind in {"server","resolver","cache","queue"}:
            box(eid+" floor equipment base",(origin.x,origin.y,.03),(1.25,1.02,.06),graphite,.025)
            label("equipment identification",(0,-.535,.13),kind.upper().replace("_"," "),.085,paper)
        elif kind in {"doorbell","thermostat"}:
            # Wall-mounted domestic devices in a tangible interior, not a
            # generic floating technical box. Keep wall and door static.
            plaster=paint("Warm plaster",(.44,.38,.30),.82)
            walnut=paint("Walnut door trim",(.22,.10,.046),.56)
            box(eid+" mounting plaster",(origin.x,origin.y+.19,origin.z+.58),(1.62,.10,2.35),plaster,.015)
            if kind=="doorbell":
                box(eid+" door jamb",(origin.x+.76,origin.y+.15,origin.z+.59),(.15,.17,2.35),walnut,.018)
                box(eid+" door panel",(origin.x+1.03,origin.y+.19,origin.z+.59),(.45,.13,2.28),walnut,.035)
        elif kind not in {"person","semantic_vehicle"}:
            # Real work surface and legs rather than an identical solid exhibition pedestal.
            box(eid+" work surface",(origin.x,origin.y,.79),(1.60,1.42,.12),table,.05)
            for sx in (-1,1):
                for sy in (-1,1):
                    box(eid+" workstation leg",(origin.x+sx*.68,origin.y+sy*.59,.37),(.095,.095,.74),graphite,.018)
            box(eid+" worktop edge",(origin.x,origin.y-.716,.79),(1.45,.025,.045),titanium,.008)
            label("equipment identification",(0,-.734,-.055),(e.get("name") or kind).upper().replace("_"," ")[:24],.095,paper)
        if e.get("transfer_views"):
            from transfer_story import build as build_transfer
            for view in e["transfer_views"]:
                build_transfer(view,b,label,paint)
        if e.get("player") and kind not in {"phone","server"}:
            from story_beats import player_mesh
            player_mesh(e,b,c,label,paint)
        elif e.get("operation"):
            from story_beats import build as build_operation
            build_operation(e,b,c,label,paint)
        elif kind.startswith("semantic_") or kind=="custom":
            from adaptive_geometry import build as build_adaptive
            build_adaptive(e,b,c,label,paint)
        elif kind=="doorbell":
            # Original smart video doorbell: machined bezel, recessed lens,
            # actual pushbutton and separate connected/offline emissive rings.
            b("mount plate",(0,.04,.61),(.52,.11,1.28),titanium,.10)
            b("weatherproof housing",(0,-.045,.61),(.48,.19,1.22),rubber,.095)
            b("upper optical face",(0,-.154,.91),(.43,.047,.55),graphite,.077)
            for j,(radius,mat) in enumerate(((.159,titanium),(.138,graphite),(.113,glass),(.077,graphite),(.055,glass))):
                c("concentric camera lens",(0,-.181-j*.013,1.015),radius,.035,mat,(math.pi/2,0,0))
            c("lens reflection",(-.026,-.251,1.045),.016,.009,paper,(math.pi/2,0,0))
            for x in (-.126,.126):
                c("infrared emitter",(x,-.189,.81),.018,.011,graphite,(math.pi/2,0,0))
            # Ring geometry is not a solid disc blocking the physical button.
            for status,mat in (("connected",teal),("offline",red)):
                bpy.ops.mesh.primitive_torus_add(major_radius=.133,minor_radius=.012,
                        major_segments=48,minor_segments=10,location=origin+Vector((0,-.162,.40)),rotation=(math.pi/2,0,0))
                ring=bpy.context.object;ring.name=eid+" "+status+" button ring";ring.data.materials.append(mat)
                ring["entity_id"]=eid;ring["entity_role"]="doorbell_"+status
            c("physical push button",(0,-.158,.40),.115,.047,titanium,(math.pi/2,0,0),role="doorbell_button")
            for j in range(7):
                c("speaker perforation",(-.135+j*.045,-.151,.20),.012,.007,graphite,(math.pi/2,0,0))
            c("microphone port",(0,-.173,.70),.016,.008,graphite,(math.pi/2,0,0))
        elif kind=="thermostat":
            c("wall mount",(0,.02,.45),.43,.12,titanium,(math.pi/2,0,0))
            c("rounded control housing",(0,-.05,.45),.42,.18,rubber,(math.pi/2,0,0))
            c("touch glass",(0,-.154,.45),.37,.036,glass,(math.pi/2,0,0))
            label("temperature illustrative display",(0,-.179,.46),"21°",.23,paper)
            for k in range(16):
                a=k*math.pi/8
                c("control dial marking",(.342*math.sin(a),-.176,.45+.342*math.cos(a)),.009,.006,teal,(math.pi/2,0,0))
        elif kind=="watch":
            # Strap and clasp are modeled in 3D; the body is not another handset.
            b("upper flexible strap",(0,.055,.67),(.30,.105,.46),rubber,.065)
            b("lower flexible strap",(0,.055,.16),(.30,.105,.32),rubber,.065)
            for j in range(4):
                c("strap perforation",(0,-.008,.055+j*.045),.018,.018,graphite,(math.pi/2,0,0))
            b("rounded watch case",(0,0,.42),(.50,.17,.45),titanium,.088)
            b("curved bezel",(0,-.09,.42),(.45,.045,.41),graphite,.075)
            b("watch glass",(0,-.12,.42),(.39,.032,.36),glass,.069)
            label("illustrative time",(0,-.141,.445),"10:08",.095,paper)
            b("activity display",(0,-.142,.335),(.19,.01,.025),teal,.008)
            c("rotary crown",(.266,0,.42),.05,.076,titanium,(0,math.pi/2,0))
        elif kind in {"phone","tablet"}:
            w,h=(.72,1.22) if kind=="phone" else (1.18,1.37)
            rim=paint("Handset aluminum",(.18,.22,.27),.24,.8)
            dark=paint("Handset black ceramic",(.004,.006,.009),.35,.1)
            b("machined chassis",(0,0,h/2),(w,.15,h),rim,.075)
            b("bezel",(0,-.081,h/2),(w*.94,.025,h*.95),dark,.04)
            b("display",(0,-.10,h/2),(w*.84,.018,h*.85),dark,.03)
            c("front camera",(0,-.117,h*.94),.035,.015,graphite,(math.pi/2,0,0))
            c("front lens reflection",(0,-.127,h*.94),.014,.008,titanium,(math.pi/2,0,0))
            for j in range(4):
                b("speaker perforation",(-.073+j*.05,-.115,h*.975),(.020,.010,.011),graphite,.003)
            b("side volume rocker",(-w/2-.007,0,h*.68),(.026,.075,.21),titanium,.01)
            b("side power button",(w/2+.007,0,h*.67),(.026,.075,.12),titanium,.01)
            if e.get("player")=="phone":
                from story_beats import player_mesh
                player_mesh(e,b,c,label,paint)
            elif not e.get("display_track"):
                def pixel(name,rgb):
                    mat=bpy.data.materials.new("OLED "+name)
                    mat.use_nodes=True
                    nodes=mat.node_tree.nodes
                    nodes["Principled BSDF"].inputs["Base Color"].default_value=(*rgb,1)
                    emitter=nodes.new("ShaderNodeEmission")
                    emitter.inputs["Color"].default_value=(*rgb,1)
                    mat.node_tree.links.new(emitter.outputs[0],nodes["Material Output"].inputs["Surface"])
                    return mat
                bg=pixel("midnight",(.009,.021,.060))
                white=pixel("text",(.95,1.,1.))
                dim=pixel("secondary",(.13,.22,.35))
                colors=[pixel(str(i),rgb) for i,rgb in enumerate([
                    (.035,.6,1.),(.95,.17,.09),(.01,.84,.48),(.58,.24,1.)])]
                b("OLED panel",(0,-.112,h*.5),(w*.83,.005,h*.84),bg,.002)
                b("home indicator",(0,-.12,h*.113),(w*.27,.004,.012),white,.002)
                views={"Apps"}|{v for _,v in e.get("dashboard",[])}
                for view in sorted(views):
                    title=label("screen section",(0,-.128,h*.83),view,.058,white)
                    title["dashboard_view"]=view
                for view in ("Sending","Received"):
                    if view not in views:continue
                    # Preserve the application dock beneath a live transfer sheet.
                    for i,material in enumerate(colors):
                        x=(i-1.5)*w*.176
                        tile=b("dock icon",(x,-.134,h*.205),(.104,.014,.104),material,.009)
                        tile["dashboard_view"]=view
                        glyph=label("dock glyph",(x,-.15,h*.205),("M","@","+","S")[i],.067,white)
                        glyph["dashboard_view"]=view
                    for radius,depth,material in ((.189,-.13,colors[0]),(.165,-.144,dim)):
                        disk=c("transfer badge",(0,depth,h*.59),radius,.009,material,(math.pi/2,0,0))
                        disk["dashboard_view"]=view
                    direction=1 if view=="Sending" else -1
                    for x,z,width,height,angle in ((0,-.01,.034,.16,0),(-.036,.047,.11,.034,-.78),(.036,.047,.11,.034,.78)):
                        arrow=b("transfer arrow",(x,-.16,h*.59+direction*z),(width,.01,height),white,.004)
                        arrow.rotation_euler.y=angle*direction
                        arrow["dashboard_view"]=view
                        arrow["transfer_arrow"]=direction
                    for depth,material in ((-.13,dim),(-.15,colors[2])):
                        bar=b("transfer progress",(0,depth,h*.36),(w*.62,.009,.038),material,.004)
                        bar["dashboard_view"]=view
                        if depth<-.14:bar["progress_width"]=w*.62
                for j in range(4):
                    z=h*(.71-.15*j)
                    for k in range(3):
                        x=(k-1)*w*.252
                        tile=b("launcher icon",(x,-.13,z),(.13,.021,.13),colors[(3*j+k)%4],.01)
                        tile["dashboard_view"]="Apps"
                        symbol=c("launcher glyph",(x,-.145,z),.027+.005*((j+k)%3),.007,white,(math.pi/2,0,0))
                        symbol["dashboard_view"]="Apps"
                    if len(views)==1:continue
                    b("app tile",(-w*.27,-.125,z),(.11,.018,.11),colors[j],.009)["dashboard_list"]=True
                    b("app symbol",(-w*.27,-.137,z),(.025+.012*j,.006,.045),white,.003)["dashboard_list"]=True
                    b("app name",(0,-.12,z+.026),(w*.26,.008,.016),white,.004)["dashboard_list"]=True
                    b("app meter",(.09*w,-.12,z-.021),(w*.44,.008,.025),dim,.004)["dashboard_list"]=True
                    bar=b("active meter",(.09*w,-.13,z-.021),(w*.44,.006,.025),colors[j],.003)
                    bar["dashboard_row"]=j
                    bar["meter_width"]=w*.44
        elif kind=="laptop":
            b("keyboard deck",(0,0,.095),(1.42,.95,.15),body,.055)
            b("open screen lid",(0,.44,.65),(1.42,.10,1.02),body,.05)
            b("screen bezel",(0,.38,.65),(1.33,.025,.91),graphite,.035)
            b("screen image",(0,.36,.65),(1.22,.015,.81),glass,.02)
            for x in range(8):
                for y in range(3):
                    b("key",(-.55+x*.155,-.26+y*.15,.176),(.12,.11,.022),graphite,.008)
            b("touchpad",(0,-.38,.178),(.42,.12,.014),titanium,.015)
            for j in range(0 if e.get("display_track") else 4):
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
            if e.get("player")=="rack":
                from story_beats import player_mesh
                player_mesh(e,b,c,label,paint)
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
        elif kind=="camera" and any(term in e.get("name","").lower() for term in ("security","surveillance","cctv")):
            # Pan/tilt camera with a recessed IR array and a recording tally
            # driven by the existing persistent record state.
            front=(math.pi/2,0,0)
            c("weighted base",(0,0,.075),.42,.15,paper)
            c("pan bearing",(0,0,.17),.34,.055,rubber)
            c("pan turret",(0,0,.22),.35,.07,paper)
            for side in (-1,1):
                b("tilt fork",(.34*side,0,.46),(.09,.25,.57),paper,.04)
                c("tilt pivot",(.34*side,0,.65),.09,.15,titanium,(0,math.pi/2,0))
            c("weather shell",(0,0,.65),.31,.73,paper,front)
            c("front seal",(0,-.37,.65),.285,.035,graphite,front)
            c("lens bezel",(0,-.395,.65),.165,.045,titanium,front)
            c("lens",(0,-.424,.65),.14,.035,glass,front)
            c("aperture",(0,-.445,.65),.078,.01,graphite,front)
            c("lens glint",(-.045,-.454,.70),.018,.01,paper,front)
            for j in range(12):
                angle=j*math.tau/12
                c("infrared emitter",(.22*math.sin(angle),-.396,.65+.22*math.cos(angle)),.022,.022,titanium,front)
            c("recording tally",(0,-.419,.87),.025,.024,red,front,"record_tally")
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
        if e.get("display_track"):
            from native_screen import install
            install(e,box,cylinder,paint)
        # Real mesh indicators for persistent states. Position off-screen before activation.
        for role,mat in (() if kind=="doorbell" or world.get("adaptive") else (("active",teal),("blocked",red),("record",amber))):
            b(role+" state indicator",(0,-.72,.27),(1.03,.065,.11),mat,.02,role)
        for j in range(0 if world.get("adaptive") else 3):
            b("stored data layer "+str(j),(0,-.50,.15+j*.12),(.43,.15,.065),teal,.014,"data_"+str(j))
        b("relationship light",(0,0,.80),(1,.055,.055),teal,.008,"association")
        b("transfer packet",(0,0,.84),(.23,.21,.15),teal,.035,"packet")
        # Actual trajectory markers, not a floating static diagram. The
        # renderer activates these only after the exact narrated send onset.
        for j in range(4):
            c("packet trail "+str(j),(0,0,.84),.052*(1-.13*j),.045,teal,role="trail_"+str(j))
        b("scan beam",(0,-.63,.48),(1.12,.035,.045),teal,.006,"scan")
        if kind!="doorbell" and not world.get("adaptive"):
            b("access shutter",(0,-.67,.65),(1.10,.09,.85),red,.035,"barrier")
    # Retain actual material appearances rather than recoloring the whole graph per cut.


def animate(world, shot, frame, base):
    from native_screen import evaluate,place
    states=snapshot(world,frame)
    screens={e["id"]:evaluate(e,frame) for e in world["entities"] if e.get("display_track")}
    entities={e["id"]:e for e in world["entities"]}
    from story_beats import state as operation_state,pose as operation_pose
    operations={k:operation_state(e["operation"],frame) for k,e in entities.items() if e.get("operation")}
    active=[a for a in world["actions"] if a["frame"]<=frame<=a["end"]]
    visible_ids=set(shot.get("entity_ids",[]))
    for a in active:
        if a["actor"] in visible_ids or a["target"] in visible_ids:
            visible_ids.update((a["actor"],a["target"]))
    if world.get("adaptive"):
        from character_motion import grasp
        for e in entities.values():
            if e.get("grasp_track") and grasp(world,e,frame)["engagement"]>0:
                # Held physical assets and their owner remain in the same world.
                pair={e["id"],e["handled_by"]}
                if visible_ids&pair:visible_ids.update(pair)
        from cinematic_stage import visibility
        visibility(base,visible_ids)
    for o,p in base:
        eid=o.get("entity_id")
        if not eid: continue
        role=o["entity_role"]; state=states[eid]
        o.location=p
        if world.get("adaptive") and entities[eid].get("physical_scale"):
            if "story_rest_scale" not in o:
                o["story_rest_scale"]=list(o.scale);o["story_rest_rotation"]=list(o.rotation_euler)
            o.scale=o["story_rest_scale"];o.rotation_euler=o["story_rest_rotation"]
        if world.get("adaptive"):
            if eid not in visible_ids:
                o.hide_render=True
                continue
            o.hide_render=False
            if entities[eid].get("transfer_views"):
                view=shot.get("transfer_view") if eid==shot.get("native_primary") else None
                if "transfer_layout" in o:
                    from transfer_story import pose
                    pose(o,view,frame,shot["first"],shot["stop"])
                    continue
                if view:
                    o.hide_render=True
                    continue
            if eid in operations and role=="body":
                operation_pose(o,operations[eid])
                continue
            if role=="screen_art":
                place(o,entities[eid],screens[eid])
                continue
            if role.startswith("adaptive_"):
                from adaptive_geometry import animate as animate_adaptive
                if animate_adaptive(o,p,entities[eid],world,states,active,frame):
                    continue
        if "dashboard_view" in o or "dashboard_row" in o or "dashboard_list" in o:
            from native_screen import dashboard_state
            view,progress=dashboard_state(entities[eid].get("dashboard",[]),frame)
            if "dashboard_view" in o:
                o.hide_render=o["dashboard_view"]!=view or not state["visible"]
                if "transfer_arrow" in o:
                    o.location.z+=o["transfer_arrow"]*.042*math.sin(2*math.pi*progress)
                if "progress_width" in o:
                    o.scale.x=max(.001,progress)
                    o.location.x-=o["progress_width"]*(1-progress)/2
            else:
                o.hide_render=view in {"Apps","Sending","Received"} or not state["visible"]
                if "dashboard_row" in o:
                    fraction=(.92,.57,.73,.32)[o["dashboard_row"]]*progress
                    o.scale.x=max(.001,fraction)
                    o.location.x-=o["meter_width"]*(1-fraction)/2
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
        if role.startswith("doorbell_"):
            blocked=status in {"blocked","failed","removed","red","closed","off"}
            visible=state["visible"]
            if role=="doorbell_button":
                a=next((a for a in active if a["target"]==eid and a["kind"]=="tap"),None)
                if a:o.location.y+=.035*math.sin(math.pi*(frame-a["frame"])/max(1,a["end"]-a["frame"]))
            elif (role=="doorbell_offline")!=blocked:
                visible=False
            if not visible:o.location.z-=15
        elif role=="record_tally":
            # The camera acts on the recorded medium, so its own record count
            # may still be zero. Absolute timing keeps shard playback consistent.
            if not any(a["kind"]=="record" and a["actor"]==eid and
                       a["frame"]<=frame<=a["end"] for a in world["actions"]):
                o.location.z-=15
        elif role=="body":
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
                e=entities[eid]
                if e["kind"] in {"chip","model"}:
                    o.location=Vector(e["position"])+Vector((0,-.56+1.12*q,.343))
                    o.scale=(1.13,1,.42)
                else:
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
    if world.get("adaptive"):
        from narrative_world import displacement
        for obj,rest in base:
            eid=obj.get("entity_id")
            if not eid:continue
            e=entities[eid];state=states[eid];role=obj["entity_role"]
            if not state["visible"] or eid not in visible_ids:
                obj.hide_render=True;continue
            if role=="rigged":
                obj.rotation_euler.z=e.get("yaw",0.)
                obj.location=rest+Vector(displacement(world,e,frame))
                continue
            # Absolute world-space packet routes are already transformed
            # by the interaction code, not device-local geometry.
            if role in {"packet","association"} or role.startswith("transfer_"):continue
            scale=e.get("physical_scale",1.)
            if obj.location.z>-8:
                origin=Vector(e["position"])
                obj.location=origin+(obj.location-origin)*scale+Vector(displacement(world,e,frame))
                obj.scale*=scale
    from human_actor import animate as animate_humans
    animate_humans(world,frame,states)
    if world.get("adaptive"):
        for o,_ in base:
            if o.get("entity_id") and o["entity_id"] not in visible_ids:o.hide_render=True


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

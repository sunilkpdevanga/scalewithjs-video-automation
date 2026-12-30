"""Native illustrative geometry for broad mechanisms + bounded original designs.

All surfaces, shadows and motions are rendered by Blender. Geometry is
deliberately illustrative, not asserted to be a product's actual internals.
"""
import math

# Independent descriptions for the rendered-frame evaluator.
DESCRIPTORS={
 "semantic_interface":"interactive display with distinct controls and content",
 "semantic_media":"audio equipment with speaker cones and a waveform",
 "semantic_state":"connected three dimensional checkpoints with a highlighted state",
 "semantic_queue":"conveyor and ordered moving packages",
 "semantic_clock":"analog timing dial with moving hands",
 "semantic_signal":"antenna equipment and concentric radio waves",
 "semantic_record":"layered document with separate data fields",
 "semantic_energy":"cutaway battery cells and circuit connections",
 "semantic_mechanical":"interlocking toothed gears",
 "semantic_health":"clinical monitor and sensor waveform",
 "semantic_payment":"payment terminal and card",
 "semantic_neural":"connected neural layers and illuminated nodes",
 "semantic_vehicle":"three dimensional vehicle with wheels and chassis",
 "semantic_commerce":"inventory shelf and labeled packages",
 "semantic_graph":"connected spatial network of nodes and illuminated traversal edges",
 "semantic_layer":"stack of separate translucent architectural layers",
 "semantic_filter":"physical filter mesh separating input and output particles",
 "semantic_wave":"three dimensional oscillating signal waveform",
 "semantic_optics":"optical bench with real glass lenses and light beam",
 "semantic_transform":"distinct input and output solid geometry connected through a transformation",
}

SERVICE_QUEUE_NAMES={"request","requests","response","responses","queue","queues","request queue","processing queue","response queue"}
CHAT_NAMES={"chatbot","chatbots","ai chatbot","ai chatbots","response streaming"}

def service_descriptor(e):
    if e["kind"]=="semantic_queue" and e["name"] in SERVICE_QUEUE_NAMES:
        return "computer display with a vertical queue of pending request cards and status indicators"
    if e["kind"]=="semantic_interface" and e["name"] in CHAT_NAMES:
        return "computer chat interface with alternating message bubbles and a streaming response"
    return None

def build(e,b,c,label,paint):
    import bpy
    from mathutils import Vector
    origin=Vector(e["position"]); eid=e["id"]; kind=e["kind"]
    palette={
        "graphite":((.035,.045,.065),.32,.55),"steel":((.43,.50,.55),.28,.78),
        "ivory":((.87,.87,.80),.55,.06),"glass":((.016,.12,.18),.15,.28),
        "rubber":((.045,.055,.065),.68,.04),"teal":((.025,.58,.52),.26,.32),
        "amber":((.96,.39,.035),.26,.28),"copper":((.60,.22,.075),.28,.8),
        "red":((.69,.04,.08),.37,.22),"wood":((.34,.16,.065),.63,.04)}
    mats={k:paint("Adaptive "+k,*v) for k,v in palette.items()}
    dark,metal,white,glass,teal,amber,copper,red=[mats[k] for k in ("graphite","steel","ivory","glass","teal","amber","copper","red")]
    def mesh(name,shape,loc,size,mat,rot=(0,0,0),role="body"):
        if shape=="sphere":
            bpy.ops.mesh.primitive_uv_sphere_add(segments=20,ring_count=12,location=origin+Vector(loc))
            scale=[v/2 for v in size]
        elif shape=="ring":
            bpy.ops.mesh.primitive_torus_add(major_radius=.42,minor_radius=.08,major_segments=32,minor_segments=10,location=origin+Vector(loc))
            scale=list(size)
        elif shape=="cone":
            bpy.ops.mesh.primitive_cone_add(vertices=32,radius1=.5,depth=1,location=origin+Vector(loc))
            scale=list(size)
        elif shape=="cylinder":
            bpy.ops.mesh.primitive_cylinder_add(vertices=48,radius=.5,depth=1,location=origin+Vector(loc))
            scale=list(size)
        elif shape in {"capsule","tube","dish"}:
            # Surfaces of revolution with real thickness, curved ends and
            # crisp material reflections rather than overlapping cubes.
            if shape=="capsule":profile=[(.0,-.5),(.22,-.49),(.40,-.41),(.49,-.26),(.5,-.12),(.5,.12),(.49,.26),(.40,.41),(.22,.49),(.0,.5)]
            elif shape=="tube":profile=[(.5,-.5),(.5,.5),(.38,.5),(.38,-.5),(.5,-.5)]
            else:profile=[(.02,-.18),(.20,-.14),(.36,-.02),(.50,.18),(.50,.22),(.35,.08),(.19,-.05),(.02,-.10)]
            verts=[(r*math.cos(j*math.tau/48),r*math.sin(j*math.tau/48),z) for r,z in profile for j in range(48)]
            faces=[(i*48+j,i*48+(j+1)%48,(i+1)*48+(j+1)%48,(i+1)*48+j) for i in range(len(profile)-1) for j in range(48)]
            data=bpy.data.meshes.new(eid+" revolved surface");data.from_pydata(verts,[],faces);data.update()
            o=bpy.data.objects.new(eid+" "+name,data);bpy.context.collection.objects.link(o);bpy.context.view_layer.objects.active=o
            o.location=origin+Vector(loc);o.scale=size;o.rotation_euler=rot;o.data.materials.append(mat)
            o["entity_id"]=eid;o["entity_role"]=role
            for poly in data.polygons:poly.use_smooth=True
            return o
        elif shape=="wedge":
            verts=[(-.5,-.5,-.5),(.5,-.5,-.5),(.5,.5,-.5),(-.5,.5,-.5),(-.5,.5,.5),(.5,.5,.5)]
            faces=[(0,3,2,1),(0,1,5,4),(3,4,5,2),(0,4,3),(1,2,5)]
            data=bpy.data.meshes.new(eid+" wedge");data.from_pydata(verts,[],faces);data.update()
            o=bpy.data.objects.new(eid+" "+name,data);bpy.context.collection.objects.link(o)
            o.location=origin+Vector(loc);o.scale=size;o.rotation_euler=rot;o.data.materials.append(mat)
            o["entity_id"]=eid;o["entity_role"]=role
            return o
        else:
            o=b(name,loc,size,mat,.018,role);o.rotation_euler=rot;return o
        o=bpy.context.object;o.name=eid+" "+name
        o.scale=scale;o.rotation_euler=rot;o.data.materials.append(mat)
        o["entity_id"]=eid;o["entity_role"]=role
        for poly in o.data.polygons:poly.use_smooth=True
        return o
    def ball(name,loc,r,mat,role="body"):return mesh(name,"sphere",loc,(2*r,)*3,mat,role=role)
    def ring(name,loc,r,mat,role="body",vertical=True):
        return mesh(name,"ring",loc,(2*r,2*r,2*r),mat,(math.pi/2,0,0) if vertical else (0,0,0),role)
    def rod(name,a,z,r,mat):
        a,z=Vector(a),Vector(z);d=z-a
        o=c(name,(a+z)/2,r,d.length,mat)
        o.rotation_euler=d.to_track_quat("Z","Y").to_euler();return o
    if kind=="custom":
        components=[]
        for i,p in enumerate(e["recipe"]):
            obj=mesh("designed component "+str(i),p["shape"],p["center"],p["size"],mats[p["material"]],
                tuple(math.radians(a) for a in p["angles"]),"adaptive_custom")
            components.append(obj)
            if "hinge" in p or p.get("motions"):
                obj["component_index"]=i
        # Measured support plane, including component rotations and nonuniform scales.
        bottom=min((obj.matrix_basis@v.co).z for obj in components for v in obj.data.vertices)
        correction=origin.z-bottom
        for obj in components:
            obj.location.z+=correction
            obj["support_shift"]=correction
        return
    if e.get("packet_view"):
        # Two routed zones with switches, lit status ports and an access boundary.
        for side in (-1,1):
            x=.56*side
            b("network rack",(x,0,.56),(.34,.38,1.02),dark,.032)
            for j in range(5):
                z=.20+j*.18
                b("switch",(x,-.202,z),(.30,.04,.143),metal,.012)
                b("port bank",(x,-.23,z),(.26,.018,.088),glass,.005)
                for k in range(3):
                    b("link light",(x-.085+k*.06,-.244,z),(.035,.012,.025),teal,.004)
        for j in range(3):
            z=.31+.25*j
            rod("packet rail",(-.41,0,z),(.41,0,z),.016,metal)
            for mode,mat in (("flow",teal),("error",red)):
                b("datagram",(-.38,-.065,z),(.122,.128,.088),mat,.014,"adaptive_datagram_"+mode+"_"+str(j))
        if e["packet_view"]=="isolation":
            for j in range(7):
                b("firewall",(0,-.13,.16+j*.127),(.118,.14,.10),amber if j%2 else copper,.014,
                  "adaptive_boundary")
        label("route name",(0,-.27,1.18),"NETWORK ISOLATION" if e["packet_view"]=="isolation" else "DATA PACKETS",.09,white)
        return
    if kind=="semantic_queue" and e["name"] in SERVICE_QUEUE_NAMES:
        b("queue console",(0,.04,.64),(1.42,.22,1.10),dark,.045)
        b("queue screen",(0,-.085,.64),(1.30,.035,.98),glass,.025)
        for j in range(5):
            z=1.0-j*.175
            b("pending request card",(-.07,-.12,z),(1.02,.035,.14),metal,.018,"adaptive_service_card_"+str(j))
            b("request status",(-.48,-.15,z),(.075,.024,.075),amber if j<3 else teal,.01,"adaptive_service_card_"+str(j))
            b("request text",(-.04,-.15,z),(.61,.016,.031),white,.004,"adaptive_service_card_"+str(j))
        b("queue console base",(0,.10,.065),(.72,.57,.10),metal,.02)
        return
    if kind=="semantic_interface" and e["name"] in CHAT_NAMES:
        b("chat display",(0,.03,.65),(1.42,.22,1.10),dark,.045)
        b("chat screen",(0,-.09,.65),(1.32,.035,1.0),glass,.018)
        for j in range(4):
            x=.19 if j%2==0 else -.19
            z=1.01-j*.205
            b("conversation bubble",(x,-.13,z),(.83,.036,.15),teal if j%2==0 else metal,.035)
            for k in range(2):
                b("message text",(x,-.16,z+.025-k*.052),(.65-k*.17,.016,.025),white,.004)
        for j in range(3):
            ball("streaming indicator",(-.18+j*.13,-.15,.19),.037,amber,"adaptive_stream_dot_"+str(j))
        b("chat display base",(0,.10,.065),(.72,.57,.10),metal,.02)
        return
    if e.get("edit_track"):
        b("editor monitor",(0,.05,.66),(1.43,.19,1.03),dark,.05)
        b("stand",(0,.12,.1),(.54,.48,.17),metal)
        b("neck",(0,.14,.31),(.15,.14,.35),metal)
        b("page",(0,-.065,.66),(1.30,.024,.91),white,.012)
        for j,width in enumerate((.91,.68,.99,.78,.87,.57)):
            b("draft line",(-.52+width/2,-.091,.87-.092*j),(width,.012,.027),dark,.004)
        for phase in sorted({"Draft"}|{s for _,s in e["edit_track"]}):
            ink={"Grammar":red,"Review":red,"Edited":teal,"Source":glass}.get(phase,dark)
            title=label("document state",(0,-.11,1.015),phase,.105,ink)
            title["entity_role"]="adaptive_edit_text"
            title["editor_phase"]=phase
            if phase=="Draft":continue
            j={"Grammar":0,"Review":3,"Edited":3,"Source":2}[phase]
            line=b("underline",(-.20,-.118,.838-.092*j),(.53,.012,.024),ink,.003,"adaptive_edit_line")
            line["editor_phase"]=phase
        return
    if kind=="semantic_interface":
        b("display cabinet",(0,.05,.66),(1.43,.19,1.03),dark,.055)
        b("panel",(0,-.057,.66),(1.33,.02,.92),glass,.02)
        b("navigation rail",(-.50,-.072,.65),(.25,.026,.82),metal,.016)
        for j in range(4):
            b("navigation control",(-.50,-.091,.94-j*.18),(.16,.018,.085),teal if j==0 else dark,.012)
        for j in range(3):
            b("content panel",(.17,-.078,.93-j*.27),(.91,.026,.21),dark,.018)
            for k in range(3):
                b("content detail",(.23,-.102,.99-j*.27-k*.055),(.62-k*.13,.015,.023),white,.003)
        b("selected control",(-.13,-.111,.39),(.20,.018,.09),teal,.014,"adaptive_select")
        b("stand",(0,.12,.1),(.54,.48,.17),metal)
        b("stand upright",(0,.14,.31),(.15,.14,.35),metal)
    elif kind=="semantic_media":
        b("speaker enclosure",(-.40,0,.53),(.51,.48,1.02),dark,.05)
        for z,r in ((.33,.20),(.79,.115)):
            c("speaker surround",(-.40,-.25,z),r,.055,metal,(math.pi/2,0,0))
            mesh("speaker cone","cone",(-.40,-.29,z),(r*1.65,r*1.65,.075),dark,(math.pi/2,0,0),"adaptive_speaker")
            ball("dust cap",(-.40,-.323,z),r*.34,glass)
        b("waveform deck",(.26,0,.10),(.70,.66,.17),dark,.05)
        for j in range(9):
            b("waveform bar",(-.045+j*.076,-.20,.25),(.048,.11,.22),teal if j%2 else amber,.009,"adaptive_wave_"+str(j))
    elif kind=="semantic_state":
        b("process plinth",(0,0,.09),(1.47,.93,.17),dark,.05)
        for j in range(4):
            x=-.54+j*.36
            c("checkpoint socket",(x,0,.20),.15,.12,metal)
            ring("checkpoint halo",(x,0,.30),.14,teal,vertical=False)
            ball("checkpoint marker",(x,0,.34),.08,glass)
            if j<3:rod("checkpoint connection",(x+.13,0,.29),(x+.23,0,.29),.027,metal)
        ball("active state token",(-.54,0,.53),.11,amber,"adaptive_token")
    elif kind=="semantic_queue":
        b("conveyor frame",(0,0,.14),(1.48,.84,.25),dark,.035)
        for y in (-.36,.36):b("rail",(0,y,.38),(1.47,.055,.11),metal)
        for j in range(9):c("conveyor roller",(-.64+j*.16,0,.29),.066,.66,metal,(math.pi/2,0,0))
        for j in range(3):
            x=-.47+j*.47
            b("ordered package",(x,0,.53),(.34,.48,.29),[amber,teal,white][j],.035,"adaptive_queue_"+str(j))
            b("package band",(x,0,.684),(.12,.47,.015),dark,.003,"adaptive_queue_"+str(j))
    elif kind=="semantic_clock":
        c("timing enclosure",(0,0,.63),.57,.21,metal,(math.pi/2,0,0))
        c("dial face",(0,-.117,.63),.52,.034,dark,(math.pi/2,0,0))
        ring("polished dial rim",(0,-.14,.63),.52,metal)
        for j in range(12):
            a=j*math.tau/12
            o=b("dial division",(.434*math.sin(a),-.165,.63+.434*math.cos(a)),(.025,.027,.09),white,.003)
            o.rotation_euler.y=a
        for idx,(length,mat) in enumerate(((.33,white),(.43,amber))):
            b("dial hand",(0,-.19-idx*.018,.63+length/2),(.034,.028,length),mat,.006,"adaptive_hand_"+str(idx))
        ball("dial pivot",(0,-.24,.63),.045,teal)
    elif kind=="semantic_signal":
        b("radio base",(0,0,.13),(1.37,.58,.24),dark,.045)
        for x in (-.48,.48):
            c("antenna mast",(x,0,.60),.034,.86,metal)
            ball("antenna tip",(x,0,1.04),.065,teal)
        for j in range(3):
            ring("radio field",(0,0,.67),.17+j*.15,teal if j%2 else metal,"adaptive_radio_"+str(j))
        for j in range(4):b("link diode",(-.26+j*.17,-.31,.18),(.085,.018,.04),amber,.007)
    elif kind=="semantic_record":
        for j in range(4):b("distinct document page",(j*.035,j*.025,.06+j*.045),(1.14,.80,.038),white,.008)
        b("document face",(0,0,.27),(1.18,.85,.055),glass,.018)
        for j in range(5):
            b("field header",(-.38,-.32+j*.15,.304),(.31,.085,.02),teal,.005)
            b("field value",(.21,-.32+j*.15,.304),(.69,.045,.02),white,.005,"adaptive_field_"+str(j))
    elif kind=="semantic_energy":
        b("battery cutaway base",(0,0,.095),(1.43,.89,.16),dark,.055)
        for x in (-.70,.70):b("cutaway side frame",(x,0,.38),(.06,.9,.61),metal,.012)
        for j in range(4):
            x=-.48+j*.32
            c("cylindrical cell",(x,0,.45),.135,.59,metal)
            c("electrical terminal",(x,0,.77),.066,.06,copper)
            b("cell energy level",(x,-.143,.44),(.17,.035,.49),teal,.014,"adaptive_charge_"+str(j))
        rod("positive bus",(-.56,0,.84),(.56,0,.84),.037,copper)
        for j in range(4):rod("bus contact",(-.48+j*.32,0,.77),(-.48+j*.32,0,.84),.021,copper)
    elif kind=="semantic_mechanical" and set(e["name"].split()) & {"motor","motors","generator","generators"}:
        b("motor foot",(0,0,.08),(1.22,.80,.14),metal)
        c("motor stator",(0,0,.49),.36,.84,metal,(0,math.pi/2,0))
        for j in range(10):
            a=j*math.tau/10
            b("stator cooling fin",(0,.37*math.cos(a),.49+.37*math.sin(a)),(.73,.042,.09),dark,.007).rotation_euler.x=a
        c("motor output shaft",(.54,0,.49),.078,.36,copper,(0,math.pi/2,0),"adaptive_motor_rotor")
        b("visible shaft keyway",(.60,-.073,.49),(.24,.045,.042),dark,.005,"adaptive_motor_rotor")
        b("shaft rotation marker",(.715,0,.54),(.025,.035,.065),copper,.004,"adaptive_motor_rotor")
        c("motor faceplate",(.43,0,.49),.30,.075,metal,(0,math.pi/2,0))
        for j in range(4):
            a=j*math.tau/4;c("mounting screw",(.48,.23*math.cos(a),.49+.23*math.sin(a)),.035,.022,dark,(0,math.pi/2,0))
        b("motor terminal box",(0,0,.87),(.43,.42,.20),dark,.024)
    elif kind=="semantic_mechanical":
        b("machine bed",(0,0,.10),(1.46,.72,.18),dark,.045)
        for idx,(x,r,z) in enumerate(((-.37,.34,.56),(.36,.29,.56))):
            role="adaptive_gear_"+str(idx)
            c("gear hub",(x,0,z),r,.21,metal,(math.pi/2,0,0),role)
            c("bearing",(x,-.13,z),.105,.075,copper,(math.pi/2,0,0))
            for j in range(12):
                a=j*math.tau/12
                o=b("machined tooth",(x+(r+.035)*math.sin(a),0,z+(r+.035)*math.cos(a)),(.105,.22,.125),metal,.011,role)
                o.rotation_euler.y=a
    elif kind=="semantic_health":
        b("clinical monitor",(0,.08,.70),(1.36,.21,.90),white,.08)
        b("monitor display",(0,-.045,.70),(1.24,.035,.77),glass,.025)
        points=[(-.54,.58),(-.40,.58),(-.33,.72),(-.26,.43),(-.18,.94),(-.08,.58),(.06,.58),(.15,.72),(.23,.58),(.52,.58)]
        for j,(a,z) in enumerate(zip(points,points[1:])):rod("electrocardiogram trace",(a[0],-.082,a[1]),(z[0],-.082,z[1]),.018,teal)
        ball("waveform pulse",(-.54,-.095,.58),.038,amber,"adaptive_pulse")
        b("monitor footing",(0,0,.13),(.67,.44,.14),metal)
        b("sensor housing",(.46,-.27,.23),(.37,.25,.13),white,.04)
    elif kind=="semantic_payment" and set(e["name"].split()) & {"card","cards"} and "terminal" not in e["name"]:
        b("full sized payment card",(0,0,.47),(1.34,.075,.82),teal,.065,"adaptive_card")
        b("contact chip",(-.32,-.05,.53),(.27,.018,.24),copper,.02,"adaptive_card")
        for j in range(3):
            b("contact partition",(-.32,-.064,.45+j*.08),(.245,.006,.012),dark,.001,"adaptive_card")
        for j in range(4):
            b("illustrative embossed number",(-.46+j*.29,-.05,.25),(.22,.02,.04),white,.006,"adaptive_card")
        b("card band",(0,-.05,.76),(1.18,.018,.075),dark,.005,"adaptive_card")
    elif kind=="semantic_payment":
        b("terminal enclosure",(-.25,.04,.44),(.75,.52,.80),dark,.075)
        b("terminal screen",(-.25,-.235,.67),(.60,.032,.27),glass,.025)
        b("terminal verification bar",(-.25,-.26,.67),(.15,.018,.045),teal,.007,"adaptive_verified")
        for j in range(3):
            for k in range(3):b("key",(-.46+k*.21,-.256,.36-j*.105),(.14,.043,.075),white if j<2 else teal,.014)
        b("reader slot",(-.25,-.247,.13),(.60,.02,.05),metal,.008)
        b("payment card",(.42,-.25,.22),(.44,.045,.29),teal,.025,"adaptive_card")
        b("card chip",(.31,-.280,.24),(.105,.018,.095),copper,.008,"adaptive_card")
        b("card stripe",(.47,-.278,.30),(.26,.01,.025),white,.004,"adaptive_card")
    elif kind=="semantic_neural":
        layers=[[(-.56,0,.27+j*.36) for j in range(3)],[(0,0,.16+j*.28) for j in range(4)],[(.56,0,.40+j*.40) for j in range(2)]]
        for i,layer in enumerate(layers):
            for j,p in enumerate(layer):
                ball("neural node",p,.115,teal if i==1 else metal,"adaptive_node_"+str(i))
                if i:
                    for q in layers[i-1]:rod("weighted edge",q,p,.015,dark)
        b("model base",(0,0,.06),(1.45,.61,.1),dark,.03)
    elif kind=="semantic_vehicle":
        # Original hatchback-shaped vehicle, with an actual body silhouette,
        # separate glass, lamp housings, wheels and visible moving drivetrain.
        # Not a branded vehicle, not a copy of the reference's bed/car.
        enamel=paint("Automotive painted teal enamel",(.045,.21,.24),.24,.58)
        window=paint("Automotive smoked glass",(.038,.09,.12),.16,.30)
        tire=paint("Automotive tyre rubber",(.022,.025,.026),.74)
        lamp=paint("Automotive headlight enamel",(.86,.87,.77),.19,.15)
        def loft(name,sections,mat,role="adaptive_vehicle"):
            # Beveled cross section (x, half width, bottom, top). Real
            # curved-looking silhouette at an inexpensive mesh count.
            vs=[];fs=[]
            for x,w,lo,hi in sections:
                vs.extend([(x,-w*.82,lo),(x,-w,lo+.045),(x,-w,hi-.055),(x,-w*.80,hi),
                           (x,w*.80,hi),(x,w,hi-.055),(x,w,lo+.045),(x,w*.82,lo)])
            for i in range(len(sections)-1):
                for j in range(8):fs.append((i*8+j,i*8+(j+1)%8,(i+1)*8+(j+1)%8,(i+1)*8+j))
            fs.extend([tuple(reversed(range(8))),tuple(range((len(sections)-1)*8,len(sections)*8))])
            data=bpy.data.meshes.new(eid+" "+name);data.from_pydata(vs,[],fs);data.update()
            o=bpy.data.objects.new(eid+" "+name,data);bpy.context.collection.objects.link(o)
            o.location=origin;o.data.materials.append(mat);o["entity_id"]=eid;o["entity_role"]=role
            bevel=o.modifiers.new("Stamped panel edge","BEVEL");bevel.width=.018;bevel.segments=3
            o.modifiers.new("Panel normals","WEIGHTED_NORMAL")
            return o
        loft("stamped vehicle shell",[(-.76,.28,.21,.47),(-.65,.35,.20,.50),(-.34,.365,.21,.52),
             (.28,.36,.21,.51),(.61,.35,.22,.45),(.76,.285,.23,.41)],enamel)
        loft("glazed passenger cabin",[(-.49,.29,.49,.59),(-.32,.30,.50,.77),(.14,.29,.50,.77),(.43,.27,.49,.55)],window)
        loft("roof shell",[(-.35,.29,.75,.785),(-.26,.29,.775,.812),(.10,.28,.775,.812),(.17,.27,.755,.785)],enamel)
        for y in (-.31,.31):
            b("door centre pillar",(-.10,y,.65),(.045,.025,.23),enamel,.007,"adaptive_vehicle")
            b("body side door seam",(-.10,y*1.16,.37),(.013,.009,.21),dark,.003,"adaptive_vehicle")
            b("recessed door handle",(-.25,y*1.165,.465),(.10,.025,.028),metal,.007,"adaptive_vehicle")
            b("wing mirror",(.36,y*1.28,.59),(.13,.12,.07),enamel,.018,"adaptive_vehicle")
            b("outer headlamp",(.718,y*.76,.395),(.045,.19,.080),lamp,.018,"adaptive_vehicle")
            b("outer tail lamp",(-.725,y*.79,.410),(.036,.152,.078),red,.012,"adaptive_vehicle")
        b("front grille",(.764,0,.32),(.025,.42,.11),dark,.016,"adaptive_vehicle")
        for j in range(6):b("grille slat",(.778,-.17+j*.068,.32),(.019,.020,.085),metal,.003,"adaptive_vehicle")
        b("lower bumper",(.75,0,.245),(.09,.57,.055),dark,.018,"adaptive_vehicle")
        for i,x in enumerate((-.49,.49)):
            for j,y in enumerate((-.377,.377)):
                role=f"adaptive_vehicle_wheel_{i}_{j}"
                c("rubber tyre",(x,y,.205),.205,.133,tire,(math.pi/2,0,0),role)
                c("machined wheel rim",(x,y*1.16,.205),.137,.040,metal,(math.pi/2,0,0),role)
                c("wheel hub",(x,y*1.20,.205),.052,.043,dark,(math.pi/2,0,0),role)
                # Spokes rotate around the axle with the visible wheel.
                for k in range(5):
                    ang=k*math.tau/5
                    o=b("wheel spoke",(x+.078*math.sin(ang),y*1.205,.205+.078*math.cos(ang)),(.035,.019,.106),metal,.006,role)
                    o.rotation_euler.y=ang
                for k in range(16):
                    ang=k*math.tau/16
                    o=b("tyre tread",(x+.198*math.sin(ang),y,.205+.198*math.cos(ang)),(.025,.118,.014),tire,.002,role)
                    o.rotation_euler.y=ang
    elif kind=="semantic_commerce" and e.get("receipt_cues"):
        b("chat display",(0,0,.68),(1.32,.18,1.32),dark,.08)
        b("glass",(0,-.098,.68),(1.22,.02,1.22),glass,.035)
        label("conversation",(0,-.14,1.15),"WORK CHAT",.13,white)
        for i,(x,z) in enumerate(((-.11,.90),(.11,.59))):
            b("message bubble",(x,-.134,z),(.87,.04,.25),teal if i else white,.05)
            for j in range(2):
                b("message line",(x-.06*j,-.16,z+.045-.09*j),(.64-.12*j,.012,.035),dark,.005)
        label("receipt",(0,-.14,.19),"DELIVERY",.10,white)
        for i,x in enumerate((.15,.31)):
            for a,h,length,angle in ((x,.34,.118,.72),(x+.10,.368,.20,-.84)):
                o=b("delivery tick",(a,-.16,h),(length,.036,.046),teal,.009,"adaptive_receipt_"+str(i))
                o.rotation_euler.y=angle
    elif kind=="semantic_commerce":
        for x in (-.67,.67):b("shelf upright",(x,0,.61),(.07,.72,1.18),metal)
        for z in (.08,.49,.93):b("inventory shelf",(0,0,z),(1.43,.72,.07),metal,.012)
        for i in range(6):
            x=-.43+(i%3)*.43;z=.27+(i//3)*.43
            b("stock carton",(x,0,z),(.34,.49,.32),[white,amber,teal][i%3],.025,"adaptive_stock_"+str(i))
            b("barcode label",(x,-.252,z),(.19,.018,.12),white,.006,"adaptive_stock_"+str(i))
            for j in range(5):b("barcode",(x-.074+j*.030,-.264,z),(.012,.006,.078),dark,.001,"adaptive_stock_"+str(i))
    elif kind=="semantic_graph":
        pts=[(-.53,0,.2),(0,0,.22),(.53,0,.2),(-.33,0,.68),(.33,0,.68),(0,0,1.08)]
        edges=[(0,1),(1,2),(0,3),(1,3),(1,4),(2,4),(3,5),(4,5)]
        for i,j in edges:rod("graph edge",pts[i],pts[j],.023,metal)
        for i,pt in enumerate(pts):
            ball("graph node",pt,.09,teal if i in (0,5) else metal,"adaptive_graph_"+str(i))
        ball("traversal marker",pts[0],.05,amber,"adaptive_graph_motion")
    elif kind=="semantic_layer":
        for j in range(4):
            z=.15+.29*j
            b("stacked substrate",(0,0,z),(1.34,.78,.095),[metal,glass,teal,white][j],.032,"adaptive_layer_"+str(j))
            for k in range(4):b("layer trace",(-.45+k*.30,0,z+.061),(.185,.59,.013),dark,.005,"adaptive_layer_"+str(j))
    elif kind=="semantic_filter":
        b("filter frame",(0,0,.08),(1.48,.82,.14),dark,.035)
        for z in (.18,.87):b("filter rail",(0,0,z),(.075,.80,.09),metal)
        for i in range(7):
            c("filter mesh wire",(0,-.33+i*.11,.52),.014,.68,metal)
            c("filter mesh crossbar",(0,0,.25+i*.088),.014,.70,metal,(math.pi/2,0,0))
        for j in range(8):ball("input particle",(-.56,-.25+(j%4)*.16,.26+(j//4)*.32),.054 if j%2 else .078,amber if j%2 else teal,"adaptive_filter_"+str(j))
    elif kind=="semantic_wave":
        b("wave reference base",(0,.25,.08),(1.50,.75,.14),dark,.03)
        for j in range(21):
            x=-.67+j*.067
            ball("sampled signal point",(x,0,.50+.32*math.sin(j*.48)),.043,teal,"adaptive_wavepoint_"+str(j))
            if j:
                rod("wave trace",(x-.067,0,.50+.32*math.sin((j-1)*.48)),(x,0,.50+.32*math.sin(j*.48)),.015,metal)
    elif kind=="semantic_optics":
        b("optical bench rail",(0,0,.075),(1.46,.57,.13),dark,.024)
        for x,r in ((-.40,.26),(.17,.22),(.54,.18)):
            b("lens mount",(x,0,.18),(.12,.37,.11),metal,.018)
            o=mesh("optical glass lens","sphere",(x,0,.52),(.115,r*2,r*2),glass)
            ring("machined lens rim",(x,0,.52),r,metal,vertical=False).rotation_euler=(0,math.pi/2,0)
        rod("optical axis",(-.68,0,.52),(.68,0,.52),.018,teal)
        ball("optical light pulse",(-.68,0,.52),.052,amber,"adaptive_optic_motion")
    elif kind=="semantic_transform":
        b("transformation base",(0,0,.08),(1.45,.90,.14),dark,.035)
        for j in range(4):
            b("input solid",(-.50+(j%2)*.17,-.16+(j//2)*.32,.35),(.145,.145,.32),metal,.012,"adaptive_transform_input")
            mesh("output rounded form","sphere",(.39+(j%2)*.15,-.15+(j//2)*.30,.35),(.14,.14,.30),teal,role="adaptive_transform_output")
        ring("transform ring",(0,0,.52),.21,copper,"adaptive_transform_ring")
    else:raise ValueError("No distinct adaptive geometry for "+kind)
    # Small semantic name label is supplementary to the actual shape.
    label("subject identifier",(0,-.42,.035),e["name"].upper()[:24],.065,white)

def packet_pose(e,frame,lane):
    start,word=next(((t,w) for t,w in reversed(e["packet_cues"]) if t<=frame),(frame,"flow"))
    elapsed=frame-start
    blocked=e["packet_view"]=="isolation" or word in {"blocked","stuck","delayed"}
    phase=(frame+lane*10)%32/32
    if blocked:
        phase=min(.32,elapsed/32+lane*.08)
    lost=word=="lost" and elapsed>=3
    return -.38+.76*phase,blocked and phase>=.32 or word in {"corruption","corrupted"},lost

def animate(o,p,e,world,states,active,frame):
    from mathutils import Vector,Matrix
    role=o["entity_role"]
    if not role.startswith("adaptive_"):return False
    eid=e["id"];state=states[eid];origin=Vector(e["position"])
    if "adaptive_rest_rotation" not in o:
        o["adaptive_rest_rotation"]=list(o.rotation_euler)
        o["adaptive_rest_scale"]=list(o.scale)
    o.rotation_euler=o["adaptive_rest_rotation"];o.scale=o["adaptive_rest_scale"]
    if role.startswith("adaptive_receipt_"):
        onset=next((t for first,t in reversed(e["receipt_cues"]) if first<=frame),None)
        o.hide_render=onset is None or frame<onset+int(role[-1])*2
        return True
    if role.startswith("adaptive_play_"):
        from story_beats import player_pose
        player_pose(o,e,frame)
        return True
    if role.startswith("adaptive_edit_"):
        start,phase=next(((t,k) for t,k in reversed(e["edit_track"]) if t<=frame),(0,"Draft"))
        o.hide_render=phase!=o["editor_phase"] or not state["visible"]
        if role=="adaptive_edit_line":
            q=min(1.,max(.01,(frame-start+1)/(.32*e["edit_fps"])))
            o.scale.x*=q
            o.location.x-=.265*(1-q)
        return True
    related=[a for a in world["actions"] if a["frame"]<=frame and eid in (a["actor"],a["target"])]
    a=related[-1] if related else None
    q=min(1,max(0,(frame-a["frame"])/max(1,a["end"]-a["frame"]))) if a else 0
    effect=math.sin(math.pi*q);kind=a["kind"] if a else ""
    count=sum(1 for x in related if x["kind"] in {"change","sync","retry","record","process","confirm","reorder"})
    if role.startswith("adaptive_datagram_"):
        x,error,lost=packet_pose(e,frame,int(role[-1]))
        o.location.x=origin.x+x
        o.hide_render=lost or (error!=("_error_" in role))
    elif role=="adaptive_boundary":
        onset=next((t for t,w in reversed(e["packet_cues"]) if t<=frame and w in {"isolation","segmentation"}),None)
        if onset is not None:o.location.z+=.21*max(0,1-(frame-onset)/8)
    elif role=="adaptive_graph_motion" and kind in {"move","process","send","compare"}:
        pts=[(-.53,0,.2),(0,0,.22),(.33,0,.68),(0,0,1.08)]
        pos=q*3;j=min(2,int(pos));o.location=origin+Vector(pts[j]).lerp(Vector(pts[j+1]),pos-j)
    elif role.startswith("adaptive_graph_") and role!="adaptive_graph_motion" and kind in {"move","process","send","compare"}:
        o.scale*=1+.25*effect
    elif role.startswith("adaptive_layer_") and kind in {"open","change","process","compare","sync"}:
        j=int(role[-1]);o.location.z+=.10*j*effect
    elif role.startswith("adaptive_filter_") and kind in {"process","send","move","scan"}:
        j=int(role[-1]);o.location.x+=(.95 if j%2 else .45)*q
    elif role.startswith("adaptive_wavepoint_") and kind in {"process","rotate","change","send"}:
        j=int(role.rsplit("_",1)[1]);o.location.z=origin.z+.50+.32*math.sin(j*.48+q*math.tau)
    elif role=="adaptive_optic_motion" and kind in {"change","process","send","move"}:o.location.x+=1.36*q
    elif role.startswith("adaptive_transform_") and kind in {"process","change","move","sync"}:
        if role.endswith("ring"):o.rotation_euler.y+=q*math.tau
        elif role.endswith("input"):o.location.x+=.20*q
        else:o.scale*=.6+.4*q
    elif role=="adaptive_motor_rotor" and kind in {"rotate","move","process"}:
        center=origin+Vector((p.x-origin.x,0,.49))
        angle=q*math.tau*2;o.location=center+Matrix.Rotation(angle,3,"X")@(p-center)
        o.rotation_euler.x+=angle
    elif role.startswith("adaptive_gear_") and kind in {"rotate","move","process"}:
        j=int(role[-1]);center=origin+Vector((-.37 if j==0 else .36,0,.56))
        angle=q*math.tau*(1 if j==0 else -1);o.location=center+Matrix.Rotation(angle,3,"Y")@(p-center);o.rotation_euler.y+=angle
    elif role.startswith("adaptive_hand_") and kind in {"expire","retry","process","change","compare"}:
        center=origin+Vector((0,p.y-origin.y,.63));angle=(.8 if role[-1]=="0" else 3.8)*q
        o.location=center+Matrix.Rotation(angle,3,"Y")@(p-center);o.rotation_euler.y+=angle
    elif role.startswith("adaptive_wave_") and kind in {"play","process","send","record"}:
        o.scale.z*=.6+1.8*abs(math.sin((frame-a["frame"])*.35+int(role.rsplit("_",1)[1])*.7));o.location.z+=.13*(o.scale.z/o["adaptive_rest_scale"][2]-1)
    elif role=="adaptive_speaker" and kind in {"play","process","send"}:o.location.y-=.025*math.sin((frame-a["frame"])*1.2)
    elif role=="adaptive_token" and count:
        o.location.x+=(min(3,count-1)+q)*.27;o.location.z+=.12*effect
    elif role.startswith("adaptive_service_card_") and kind in {"reorder","move","record","process","send","confirm","change","fail","restore"}:
        j=int(role[-1])
        if kind=="reorder":
            o.location.z+=(-.35 if j==0 else .175 if j in (1,2) else 0)*q
        elif kind in {"send","record","process","confirm","restore"}:
            o.location.z+=.12*effect if j==0 else 0
        else:
            o.location.x+=.08*effect if j<3 else 0
    elif role.startswith("adaptive_stream_dot_"):
        j=int(role[-1])
        o.scale*=.75+.35*(1+math.sin(frame*.28-j*1.5))
    elif role.startswith("adaptive_queue_") and kind in {"reorder","move","record","process","send"}:
        j=int(role[-1]);o.location.x+=(-.42 if j==2 else .21)*q;o.location.z+=(.09 if j==2 else 0)*effect
    elif role.startswith("adaptive_radio_") and kind in {"send","sync","confirm","retry","restore"}:
        o.scale*=1+.18*math.sin(math.pi*q+int(role[-1])*.65)
    elif role.startswith("adaptive_charge_") and kind in {"charge","discharge"}:
        fill=(.3+.65*q) if kind=="charge" else (1-.7*q)
        o.scale.z*=fill;o.location.z-=.245*(1-fill)
    elif role.startswith("adaptive_field_") and kind in {"record","process","verify","compare"}:o.location.z+=.12*effect*(1 if int(role[-1])==count%5 else .1)
    elif role.startswith("adaptive_node_") and kind in {"process","send","record","compare"}:o.scale*=1+.35*max(0,math.sin(math.pi*q*2-int(role[-1])*.8))
    elif role=="adaptive_card" and kind in {"send","verify","confirm","move","tap","process"}:o.location.x-=.30*q;o.location.z+=.16*effect
    elif role=="adaptive_verified" and kind in {"verify","confirm","process"}:o.scale.x*=1+2*q
    elif role=="adaptive_select" and kind in {"tap","change","open","process"}:o.location.z+=.27*(count%3)*q
    elif role=="adaptive_pulse" and kind in {"scan","process","record","compare"}:o.location.x+=1.04*q;o.location.z+=.12*math.sin(q*math.tau*2)
    elif role.startswith("adaptive_vehicle"):
        if world.get("story_set",{}).get("kind")=="road" and role.startswith("adaptive_vehicle_wheel_"):
            from narrative_world import displacement
            _,_,_,i,j=role.split("_")
            center=origin+Vector((-.49 if i=="0" else .49,-.377 if j=="0" else .377,.205))
            distance=displacement(world,e,frame)[0]
            angle=distance/(.205*e.get("physical_scale",1.))
            rotation=Matrix.Rotation(angle,3,"Y")
            o.location=center+rotation@(p-center)
            o.rotation_euler=(rotation@o.rotation_euler.to_matrix()).to_euler()
        elif world.get("story_set",{}).get("kind")!="road" and kind in {"move","rotate","restore"}:
            o.location.y+=.40*q
    elif role.startswith("adaptive_stock_") and kind in {"record","reorder","move","remove","send"} and int(role[-1])==count%6:o.location.y-=.35*q
    elif role=="adaptive_custom":
        # Compose settled actions from the original pose even when workers seek backwards.
        opening=0.
        angle=0.;shift=Vector((0,0,0));recipe=e["recipe"]
        has_spin=any(c["mode"]=="spin" for part in recipe for c in part.get("motions",[]))
        for event in related:
            if event["target"]!=eid:continue
            u=min(1,(frame-event["frame"])/max(1,event["end"]-event["frame"]))
            ease=u*u*(3-2*u)
            if event["kind"] in {"open","close","restore"}:
                opening+=((1 if event["kind"]=="open" else 0)-opening)*ease
            if event["kind"]=="rotate" and not has_spin:angle+=math.pi*.5*ease
            elif event["kind"]=="move":shift.x+=.18*ease;shift.z+=.065*math.sin(math.pi*u)
            elif event["kind"]=="restore":angle*=1-ease;shift*=1-ease
        rotation=Matrix.Rotation(angle,3,"Z")
        local=p-origin
        if "component_index" in o:
            part=recipe[o["component_index"]]
            if "hinge" in part:
                h=part["hinge"];pivot=Vector(h["pivot"])
                pivot.z+=o.get("support_shift",0.)
                swing=Matrix.Rotation(math.radians(h["angle"])*opening,3,h["axis"])
                local=pivot+swing@(local-pivot)
                o.rotation_euler=(swing@o.rotation_euler.to_matrix()).to_euler()
            from custom_motion import amount_at
            for channel in part.get("motions",[]):
                magnitude=amount_at(channel,[a for a in related if a["target"]==eid],frame)
                if channel["mode"]=="spin":
                    pivot=Vector(channel["pivot"]);pivot.z+=o.get("support_shift",0.)
                    spin=Matrix.Rotation(math.radians(magnitude),3,channel["axis"])
                    local=pivot+spin@(local-pivot);o.rotation_euler=(spin@o.rotation_euler.to_matrix()).to_euler()
                else:
                    shift_axis=Vector((0,0,0));shift_axis["XYZ".index(channel["axis"])]=magnitude
                    local+=shift_axis
        o.location=origin+shift+rotation@local
        o.rotation_euler=(rotation@o.rotation_euler.to_matrix()).to_euler()
    if not state["visible"]:o.location.z-=15
    return True


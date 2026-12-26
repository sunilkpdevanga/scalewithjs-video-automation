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
}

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
            bpy.ops.mesh.primitive_cylinder_add(vertices=32,radius=.5,depth=1,location=origin+Vector(loc))
            scale=list(size)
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
        for i,p in enumerate(e["recipe"]):
            mesh("designed component "+str(i),p["shape"],p["center"],p["size"],mats[p["material"]],
                tuple(math.radians(a) for a in p["angles"]),"adaptive_custom")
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
        c("motor output shaft",(.54,0,.49),.078,.36,copper,(0,math.pi/2,0))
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
        b("vehicle chassis",(0,0,.32),(1.38,.71,.26),metal,.075,"adaptive_vehicle")
        b("vehicle cabin",(.04,0,.59),(.66,.63,.36),glass,.09,"adaptive_vehicle")
        for x in (-.48,.48):
            for y in (-.355,.355):
                c("rubber tire",(x,y,.22),.21,.14,dark,(math.pi/2,0,0),"adaptive_vehicle")
                c("wheel hub",(x,y*1.21,.22),.105,.043,metal,(math.pi/2,0,0),"adaptive_vehicle")
    elif kind=="semantic_commerce":
        for x in (-.67,.67):b("shelf upright",(x,0,.61),(.07,.72,1.18),metal)
        for z in (.08,.49,.93):b("inventory shelf",(0,0,z),(1.43,.72,.07),metal,.012)
        for i in range(6):
            x=-.43+(i%3)*.43;z=.27+(i//3)*.43
            b("stock carton",(x,0,z),(.34,.49,.32),[white,amber,teal][i%3],.025,"adaptive_stock_"+str(i))
            b("barcode label",(x,-.252,z),(.19,.018,.12),white,.006,"adaptive_stock_"+str(i))
            for j in range(5):b("barcode",(x-.074+j*.030,-.264,z),(.012,.006,.078),dark,.001,"adaptive_stock_"+str(i))
    else:raise ValueError("No distinct adaptive geometry for "+kind)
    # Small semantic name label is supplementary to the actual shape.
    label("subject identifier",(0,-.42,.035),e["name"].upper()[:24],.065,white)

def animate(o,p,e,world,states,active,frame):
    from mathutils import Vector,Matrix
    role=o["entity_role"]
    if not role.startswith("adaptive_"):return False
    eid=e["id"];state=states[eid];origin=Vector(e["position"])
    if "adaptive_rest_rotation" not in o:
        o["adaptive_rest_rotation"]=list(o.rotation_euler)
        o["adaptive_rest_scale"]=list(o.scale)
    o.rotation_euler=o["adaptive_rest_rotation"];o.scale=o["adaptive_rest_scale"]
    related=[a for a in world["actions"] if a["frame"]<=frame and eid in (a["actor"],a["target"])]
    a=related[-1] if related else None
    q=min(1,max(0,(frame-a["frame"])/max(1,a["end"]-a["frame"]))) if a else 0
    effect=math.sin(math.pi*q);kind=a["kind"] if a else ""
    count=sum(1 for x in related if x["kind"] in {"change","sync","retry","record","process","confirm","reorder"})
    if role.startswith("adaptive_gear_") and kind in {"rotate","move","process"}:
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
    elif role=="adaptive_vehicle" and kind in {"move","rotate","restore"}:o.location.y+=.40*q
    elif role.startswith("adaptive_stock_") and kind in {"record","reorder","move","remove","send"} and int(role[-1])==count%6:o.location.y-=.35*q
    elif role=="adaptive_custom" and kind in {"rotate","move","open","restore"}:
        # Rotate actual geometry around its shared origin; never invent internals.
        angle=q*.45 if kind=="rotate" else 0
        o.location=origin+Matrix.Rotation(angle,3,"Z")@(p-origin)
        o.rotation_euler.z+=angle;o.location.z+=.09*effect
    if not state["visible"]:o.location.z-=15
    return True

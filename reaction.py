"""Action-led direction for a photo reaction, keyed to spoken words."""
import math
import device_actions


def storyboard(events):
    result = {}
    active = False
    device = "phone"
    for i, event in enumerate(events):
        pairs = event.get("spoken", [])
        words = {w for w, _ in pairs}
        if event["shot"] != "real_world":
            active = False
            continue
        following = set()
        if i+1 < len(events):
            following = {w for w,_ in events[i+1].get("spoken",[])}
        media = {"photo","photos","picture","image","post","selfie"}
        verbs = {"like","likes","liked","liking","tap","taps","double"}
        if words & media and words & verbs and not words & {"not","don","never","avoid","looks","look","feels","seems","would","similar"} and (words | following) & {"heart","smartphone","phone","screen","app"}:
            active = True
            device = "phone"
            action = "tap"
            triggers = verbs
        elif not active:
            continue
        elif words & {"disappearing","disappears","undo","rollback","returning"}:
            action, triggers = "restore", {"disappearing","disappears","returning","undo","rollback"}
        elif words & {"fails","failed","rejected","failure"}:
            action, triggers = "fail", {"fails","failed","rejected","failure"}
        elif "network" in words:
            action, triggers = "disconnect", {"drops","disconnects","offline"}
        elif words & {"drops","removes"} and "temporary" in words:
            action, triggers = "undo", {"drops","removes"}
        elif words & {"success","confirmed","succeeds"}:
            action, triggers = "confirm", {"confirmed","success","succeeds"}
        elif "laptop" in words:
            device = "laptop"
            action, triggers = "open", {"opening","opens","laptop"}
        elif "heart" in words or "like" in words:
            action, triggers = "light", {"lights","red","glows","like","heart"}
        elif words & {"processing","request","pending"}:
            action, triggers = "send", {"processing","request","pending"}
        elif words & {"optimistic","react"}:
            action, triggers = "preview", {"optimistic","react"}
        else:
            active = False
            continue
        times = dict(pairs)
        priority = ("lights","glows","red","confirmed","optimistic")
        at = next((times[w] for w in priority if w in times and w in triggers),
                  next((t for w,t in pairs if w in triggers), event["at"]))
        result[i] = dict(action=action, device=device, at=at,
                         carry=action=="light" and result.get(i-1,{}).get("action")=="preview", delayed=action=="tap" and "heart" in following,
                         light_at=times.get("lights",times.get("red",at)))
    # A single sentence can describe several successive visible actions.
    # Retain the original tap/light timing, then schedule later state changes.
    transitions = {
        "send": {"sends","sending","transmits","transmitting"},
        "confirm": {"confirms","confirmed","succeeds","saved"},
        "fail": {"fails","failed","rejected"},
        "undo": {"reverts","undoes","rollback"},
        "disconnect": {"disconnects","offline"},
        "restore": {"restores","restored"},
    }
    for i,shot in result.items():
        if shot["action"] not in {"tap","light","send","preview"}:
            continue
        beats=[]
        for word,when in events[i]["spoken"]:
            if when <= max(shot["at"],shot["light_at"]):
                continue
            action=next((name for name,terms in transitions.items() if word in terms),None)
            if action and action != (beats[-1][0] if beats else shot["action"]):
                beats.append((action,when))
        if beats:
            shot["reaction_beats"]=beats
    result.update(device_actions.device_story(events,result))
    return result


def smooth(x):
    x = min(1,max(0,x))
    return x*x*(3-2*x)


def state(shot,t,fps):
    if "family" in shot:
        return device_actions.pose(shot,t)
    action = shot["action"]
    trigger = shot["at"]
    for next_action,when in shot.get("reaction_beats",[]):
        if t >= when:
            action,trigger=next_action,when
    start = shot["first"]/fps
    u = (t-start)/max(.01,shot["stop"]/fps-start)
    dt = t-trigger
    touch = max(start+.12,shot["at"])
    press = smooth((t-touch+.28)/.28)*(1-smooth((t-touch-.06)/.42))
    if action=="tap":
        dt = t-max(touch,shot["light_at"])
    lit = action in ("send","disconnect","preview","fail") or (
        action in ("tap","light") and dt>=0 and not shot["delayed"]) or (
        action=="undo" and dt<0)
    lit |= shot.get("carry",False)
    saved = action=="confirm" and dt>=0
    lit |= action=="confirm"
    status = {
        "tap":"PHOTO", "light":"LIKED", "send":"SENDING", "disconnect":"OFFLINE",
        "preview":"OPTIMISTIC", "open":"GALLERY", "confirm":"SAVED",
        "fail":"FAILED", "undo":"REVERTED", "restore":"RESTORED"}[action]
    if dt<0 and not shot.get("carry"):
        status = {"light":"PHOTO","confirm":"SENDING","fail":"SENDING",
                  "disconnect":"SENDING","undo":"FAILED"}.get(action,status)
    pulse = 0
    if action in ("tap","light") and lit:
        pulse = math.sin(math.pi*min(1,dt/.46))
    return action,u,dt,press,lit,saved,status,pulse


def build(box,cylinder,paint):
    import bpy
    from mathutils import Vector
    def mesh(name,verts,faces,mat,loc=(0,0,0)):
        data=bpy.data.meshes.new(name)
        data.from_pydata(verts,[],faces)
        obj=bpy.data.objects.new(name,data)
        bpy.context.collection.objects.link(obj)
        obj.location=loc
        data.materials.append(mat)
        return obj
    def shape(name,points,x,y,z,mat):
        from mathutils.geometry import tessellate_polygon
        verts=[Vector((a,0,b)) for a,b in points]
        faces=[]
        for tri in tessellate_polygon([verts]):
            ids=list(tri) if isinstance(tri[0],int) else [verts.index(a) for a in tri]
            a,b,c=[verts[i] for i in ids]
            faces.append(ids if (b-a).cross(c-a).y<0 else ids[::-1])
        return mesh(name,verts,faces,mat,(x,y,z))
    def dot(name,x,y,z,r,mat):
        return cylinder(name,(x,y,z),r,.012,mat,(math.pi/2,0,0))
    def label(name,text,x,z,size,mat):
        bpy.ops.object.text_add(location=(x,-.225,z),rotation=(math.pi/2,0,0))
        obj=bpy.context.object
        obj.data.body=text
        obj.data.align_x='CENTER'
        obj.data.align_y='CENTER'
        obj.data.size=size
        obj.data.extrude=.002
        obj.data.materials.append(mat)
        bpy.ops.object.convert(target="MESH")
        obj.name=name
    ink=paint("Obsidian",(.006,.012,.028))
    blue=paint("Indigo",(.026,.053,.135))
    metal=paint("Brushed alloy",(.29,.38,.51),.23,.7)
    white=paint("Snow",(.96,.98,1))
    red=paint("Vermilion",(1,.004,.024),.66)
    mint=paint("Sea glass",(.045,1,.66))
    gold=paint("Sunlight",(1,.74,.24))
    coral=paint("Sky",(1,.24,.11))
    dusk=paint("Ridge",(.36,.077,.14))
    lake=paint("Lagoon",(.018,.32,.46))
    skin=paint("Warm skin",(.69,.31,.16),.73)
    nail=paint("Nail",(.94,.52,.34),.6)
    box("Backdrop",(0,1.9,1.6),(14,.15,14),blue)
    for i in range(10):
        rail=box("Studio",(-4+i*.9,1.75,2),(.42,.2,12),ink)
        rail.rotation_euler.y=.46
    box("Phone frame",(0,0,1.7),(1.51,.19,2.88),metal,.09)
    box("Phone glass",(0,-.093,1.7),(1.465,.081,2.83),ink,.04)
    box("Phone speaker",(0,-.15,2.96),(.34,.04,.048),metal)
    box("Phone home",(0,-.15,.46),(.45,.04,.032),white)
    box("Laptop frame",(0,0,1.7),(2.85,.16,1.97),metal,.07)
    box("Laptop glass",(0,-.09,1.7),(2.77,.08,1.90),ink)
    box("Laptop deck",(0,-.59,.72),(2.88,1.35,.10),metal)
    for row in range(3):
        for col in range(13):
            box("Laptop key",((col-6)*.20,-.32-row*.18,.79),(.175,.15,.028),ink,.009)
    box("Laptop touchpad",(0,-1.02,.773),(.93,.37,.015),blue)
    # A composed sunset photograph, with depth between the ridges and lake.
    box("Print",(0,-.15,1.92),(1.29,.022,1.01),coral)
    dot("Sun",.27,-.172,2.11,.187,gold)
    shape("Mountains",[(-.64,-.25),(-.64,.04),(-.32,.36),(.05,.02),(.20,.12),(.64,-.09),(.64,-.25)],0,-.184,1.92,dusk)
    shape("Snow",[(-.51,.17),(-.32,.36),(-.13,.19),(-.29,.24),(-.35,.19),(-.39,.23)],0,-.19,1.92,white)
    box("Lake",(0,-.194,1.56),(1.28,.01,.28),lake)
    for i in range(5):
        box("Glint",(.27,-.207,1.46+.047*i),(.12+.03*i,.009,.014),gold)
    for i in range(6):
        x=-.57+i*.085
        h=.23+.09*math.sin(i*2)
        shape("Pine",[(-.069,0),(0,h),(.069,0)],x,-.218,1.44,ink)
    heart=[(.009*16*math.sin(a)**3,.009*(13*math.cos(a)-5*math.cos(2*a)-2*math.cos(3*a)-math.cos(4*a))) for a in [i*math.pi/32 for i in range(64)]]
    for name,y,m in [("Outline",-.20,white),("Inset",-.21,ink),("Liked",-.24,red)]:
        shape(name,heart,-.37,y,1.205,m)
    shape("Burst",heart,0,-.26,1.91,red)
    for i in range(10):
        ray=box("Spark",(0,-.28,1.91),(.022,.015,.09),gold)
        ray["angle"]=i*math.pi/5
        ray.rotation_euler.y=ray["angle"]
    label("Count","128",.01,1.21,.17,white)
    label("Plus","129",.01,1.21,.17,white)
    for i in range(3):
        dot("Wait",.36+.085*i,-.214,1.21,.03,mint)["index"]=i
    for word in ("PHOTO","LIKED","SENDING","OFFLINE","OPTIMISTIC","GALLERY","SAVED","FAILED","REVERTED","RESTORED"):
        label("Badge"+word,word,0,.915,.127,red if word in ("FAILED","OFFLINE") else mint)
    for i in range(3):
        box("Signal",(.35+.078*i,-.21,1.235),(.055,.02,.075+i*.054),mint)["index"]=i
    for side in (-1,1):
        bar=box("Cross",(.44,-.24,1.22),(.044,.02,.214),red)
        bar.rotation_euler.y=side*.785
    label("Hook","useOptimistic",0,2.623,.177,mint)
    for i in range(3):
        box("Server",(.74,-.33,1.91+i*.155),(.72,.22,.143),metal,.026)
        box("Server",(.74,-.45,1.91+i*.155),(.65,.025,.109),ink,.006)
        dot("Server",.50,-.48,1.91+i*.155,.024,mint)
        for j in range(4):
            box("Server",(.76+.064*j,-.48,1.91+i*.155),(.026,.016,.077),blue)
    for i in range(5):
        dot("Packet",0,-.53,1.3,.034,mint)["index"]=i
    device_actions.build(box,paint,label)
    # Loft the pointing finger through the fingertip, joints, palm and wrist.
    def loft(points):
        verts=[]
        faces=[]
        for i,(x,y,z,r,d) in enumerate(points):
            for j in range(16):
                a=j*math.pi/8
                verts.append((x+r*math.sin(a),y+d*math.cos(a),z+.68*r*math.sin(a)))
                if i:
                    k=(i-1)*16+j
                    l=(i-1)*16+(j+1)%16
                    faces.append((k,l,l+16,k+16))
        obj=mesh("Finger",verts,faces,skin)
        mod=obj.modifiers.new("Soft anatomy","SUBSURF")
        mod.levels=2
    loft([(-.41,-.33,1.31,.015,.02),(-.38,-.32,1.25,.119,.091),
          (-.32,-.33,1.13,.134,.105),(-.16,-.415,.987,.116,.103),
          (-.03,-.53,.85,.144,.124),(.19,-.66,.63,.14,.13),
          (.36,-.69,.46,.206,.18),(.61,-.74,.22,.45,.245),
          (.91,-.78,-.13,.48,.27),(1.17,-.8,-.52,.31,.22),(1.6,-.86,-1,.36,.23)])
    for i in range(3):
        x=.38+.19*i
        z=.72-.092*i
        loft([(x,-.39,z-.18,.08,.06),(x-.038,-.48,z+.04,.126,.128),
              (x,-.63,z,.152,.128),(x+.13,-.73,z-.19,.156,.134),
              (x+.33,-.73,z-.54,.168,.17),(x+.4,-.72,z-.82,.12,.15)])
    loft([(.02,-.51,.33,.046,.04),(.06,-.59,.265,.147,.146),
          (.23,-.65,.076,.15,.13),(.56,-.74,-.19,.23,.198),(.92,-.78,-.31,.16,.15)])
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20,ring_count=12,location=(-.32,-.419,1.17))
    o=bpy.context.object
    o.name="Finger nail"
    o.data.materials.append(nail)
    for v in o.data.vertices:
        v.co.x*=.081
        v.co.y*=.019
        v.co.z*=.103
    o.rotation_euler.y=-.65
    shape("Pointer",[(0,0),(.025,-.204),(.074,-.149),(.134,-.235),(.17,-.204),(.111,-.124),(.192,-.119)],-.35,-.3,1.23,white)


def animate(o,p,shot,t,pose):
    if "family" in shot:
        o.scale=(1,1,1)
        return device_actions.animate(o,p,shot,t,pose)
    action,u,dt,press,lit,saved,status,pulse=pose
    n=o.get("part",o.name)
    laptop=shot["device"]=="laptop"
    scale=1.
    if n.startswith("UI"):
        scale=0
    elif n.startswith("Phone"):
        scale=not laptop
    elif n.startswith("Laptop"):
        scale=laptop
    elif n.startswith("Finger"):
        scale=action=="tap"
        o.location.x+=.38*(1-press)+1.6*smooth(dt-.3)
        o.location.y-=.29*(1-press)
        o.location.z-=.24*(1-press)+.98*smooth(dt-.3)
    elif n.startswith("Pointer"):
        scale=laptop and action in ("open","light","fail")
        o.location.x+=.51*(1-press)+.08*math.sin(4*t)
        o.location.z-=.19*(1-press)
    elif n.startswith("Hook"):
        scale=action=="preview" and dt>=0
    elif n.startswith("Server"):
        scale=action in ("send","confirm","disconnect")
        o.location.z+=.035*math.sin(t*4)
    elif n.startswith("Packet"):
        scale=action in ("send","confirm","disconnect") and status!="OFFLINE"
        f=(t-.12*o["index"])%1
        if action=="confirm":
            f=1-f
        o.location.x=.01+.71*f
        o.location.z=1.3+.51*f
    elif n.startswith("Badge"):
        scale=n[5:]==status
    elif n.startswith("Inset"):
        scale=.77
    elif n.startswith("Liked"):
        scale=lit*(1+.32*pulse)
    elif n.startswith("Burst"):
        scale=pulse*1.72
    elif n.startswith("Spark"):
        scale=pulse
        o.location.x+=math.sin(o["angle"])*(.18+.20*pulse)
        o.location.z+=math.cos(o["angle"])*(.18+.20*pulse)
    elif n.startswith("Plus"):
        scale=saved
    elif n.startswith("Count"):
        scale=not saved
    elif n.startswith("Wait"):
        scale=(status in ("SENDING","OPTIMISTIC","LIKED"))*(.84+.5*math.sin(9*t-1.8*o["index"]))
    elif n.startswith("Signal"):
        scale=action=="disconnect" and dt<-.12*o["index"]
    elif n.startswith("Cross"):
        scale=status in ("FAILED","OFFLINE")
    elif n.startswith("Glint"):
        o.location.x+=.018*math.sin(5*t+50*p.z)
    o.scale=(max(.00001,scale),)*3
    if not scale:
        o.location.y=5


def camera(shot,t,pose):
    if "family" in shot:
        return .18*math.sin(.87*t),5.64+.38*math.cos(t),2.07,1.68
    action,u,dt,press,lit,saved,status,pulse=pose
    distance=5.25-.48*smooth(u)
    angle=.18-.27*smooth(u)
    if action=="tap":
        distance=5.72-.47*smooth(u)
        angle=.05+.13*smooth(u)
    if action=="light" and shot["device"]=="phone":
        angle=.18-.18*smooth(u)
    if shot["device"]=="laptop":
        distance=7.5-2*smooth(u) if action=="open" else 5.25-.56*smooth(u)
        angle=-.25+.32*smooth(u)
    return angle,distance,1.98+.1*math.sin(t),1.62


def caption(cut):
    """Describe the visible change instead of the draft's generic beat label."""
    if cut.get("family"):
        return {"chat":"Message status","form":"Form submission","transfer":"File transfer",
                "account":"Account access","checkout":"Checkout"}[cut["family"]]
    return {"tap":"Tap the heart","light":"Instant feedback","send":"Request in flight",
            "disconnect":"Connection lost","preview":"Optimistic UI","open":"Same gallery",
            "confirm":"Server confirms","fail":"Request failed","undo":"Undo the change",
            "restore":"Previous count"}[cut["action"]]

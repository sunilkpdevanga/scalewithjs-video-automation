"""Original miniature technology sets. No scripts, geometry or images from the network."""
import math

GROUPS = {
    "privacy": ("personal information","personal data","privacy","data protection","gdpr"),
    "legal": ("court decision","court ruling","courtroom","court","regulations","regulation"),
    "retail": ("product sales","retail store","sales","storefront","online store"),
    "reaction": (),  # selected by verbs, never by an isolated noun
    "inference": ("ai","ai models","ai model","artificial intelligence","neural network","neural networks","language models","language model","machine learning","ai agents","ai agent","chatbot","chatbots","llm","llms","chatgpt","gemini","claude"),
    "update": ("ios beta update","ios update","ios updates","ios beta","android update","software update","software updates","phone update","security update","app update","firmware update"),
    "handset": ("iphone","iphones","smartphone","smartphones","mobile phone","mobile phones","android phone","mobile app","mobile apps"),
    "notebook": ("laptop","laptops","macbook","macbooks","notebook computer"),
    "tablet": ("tablet","tablets","ipad","ipads"),
    "silicon": ("chip","chips","microchip","microprocessor","microprocessors","processor","processors","gpu","gpus","cpu","cpus","ai chip","ai chips","semiconductor","semiconductors"),
    "storage": ("database","databases","data storage","storage drive","cloud storage","database replica","read replica"),
    "network": ("router","routers","wifi","wi fi","wireless network","wireless router","wifi router","dns resolver","dns server","local dns","dns","ip address","ip addresses","host name","hostname","domain name","address resolution","network packet","network packets"),
    "workspace": ("digital tools","digital tool","software tools","software tool","developer tools","web dashboard","dashboard","dashboards"),
    "optics": ("internal camera feed","camera feed","video feed","camera","cameras","webcam","webcams","security camera","camera lens"),
    "wearable": ("smart glasses cameras","smart glasses camera","smart glasses","glasses","smartglasses","ar glasses","ai glasses"),
    "intrusion": ("software flaw","security flaw","vulnerability","vulnerabilities","attackers","attacker","hackers","hacker","threat actor","threat actors","cyberattack","cyberattacks","data breach","unauthorized access"),
    "advisor": ("advisor","advisors","adviser","advisers","financial advisors","financial advisers","financial advisor","financial adviser"),
    "rack": ("server","servers","database server","database servers","server rack","server racks","data center","data centers","data centre","cloud servers"),
}
SETS = {term:key for key,terms in GROUPS.items() for term in terms}


def build(kind, box, cylinder, paint):
    import bpy
    charcoal=paint("Graphite",(.015,.024,.043),.28,.8)
    steel=paint("Titanium",(.26,.37,.48),.22,.8)
    blue=paint("Sapphire",(.016,.10,.23),.13,.6)
    cyan=paint("Signal",(.04,.84,.97),.22)
    red=paint("Alarm",(.98,.075,.025),.24)
    ivory=paint("Ceramic",(.84,.9,.96),.32)
    dark=paint("Aperture",(.003,.005,.013),.15)
    amber=paint("Amber",(.99,.55,.075),.24)
    def disc(name,x,y,z,r,d,m):
        return cylinder(name,(x,y,z),r,d,m,(math.pi/2,0,0))
    def strip(name,x,y,z,w,h,m):
        return box(name,(x,y,z),(w,.025,h),m,min(.01,h/4))
    def hoop(name,x,y,z,r,t,m):
        bpy.ops.mesh.primitive_torus_add(major_radius=r,minor_radius=t,
            major_segments=48,minor_segments=10,location=(x,y,z),rotation=(math.pi/2,0,0))
        obj=bpy.context.object
        obj.name=name
        obj.data.materials.append(m)
        return obj
    box("Stage",(0,0,-.15),(24,24,.28),charcoal)
    box("Cyclorama",(0,3,3),(20,.2,10),dark)
    for i in range(-5,6):
        strip("Backdrop",i*.85,2.85,2,.025,6,blue)
    if kind not in {"privacy","legal","retail","rack","storage","network"}:
        cylinder("Plinth",(0,0,.12),1.48,.22,steel)
        cylinder("Inset",(0,0,.24),1.46,.04,charcoal)
    if kind in ("privacy","legal","retail"):
        # Distinct illustrative environments, not another product turntable.
        if kind=="privacy":
            for j in range(3):
                x=(j-1)*.85
                bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=16,radius=.223,location=(x,-.10,2.05))
                head=bpy.context.object
                head.name="Person head"
                head.scale=(.94,.88,1.14)
                head.data.materials.append(ivory)
                for face in head.data.polygons: face.use_smooth=True
                cylinder("Person neck",(x,0,1.83),.09,.22,ivory)
                box("Person body",(x,0,1.48),(.48,.37,.66),steel,.13)
                for side in (-1,1):
                    sleeve=box("Person arm",(x+side*.26,0,1.48),(.15,.24,.58),steel,.065)
                    sleeve.rotation_euler.y=side*.12
                block=box("Context packet",(x,-.48,2.35),(.16,.12,.12),cyan,.025)
                block["offset"]=j*.18
            box("Privacy barrier",(0,-.7,1.35),(2.65,.08,.22),blue,.04)
        elif kind=="legal":
            box("Bench",(0,.2,1.1),(2.8,.8,.85),steel,.06)
            box("Bench top",(0,.2,1.56),(2.95,.95,.12),ivory,.03)
            for j in range(3):
                box("Pillar",((j-1)*1.05,.8,2.1),(.19,.3,2.1),steel,.02)
            for j in range(3):
                page=box("Context document",(-.5+j*.5,-.42,1.72),(.42,.035,.58),ivory,.015)
                page["offset"]=j*.16
        else:
            for j in range(3):
                z=.65+j*.65
                box("Shelf",(0,.15,z),(2.65,.75,.09),steel,.02)
                for k in range(3):
                    item=box("Context item",((k-1)*.75,-.1,z+.25),(.49,.35,.4),blue,.04)
                    item["offset"]=(j*3+k)*.06
                    strip("Product display label", (k-1)*.75,-.29,z+.23,.36,.12,ivory)
                    strip("Product detail",(k-1)*.75,-.31,z+.23,.21,.03,charcoal)
    elif kind=="inference":
        from mathutils import Vector
        levels=[]
        for layer,count in enumerate((3,5,5,2)):
            nodes=[]
            for j in range(count):
                center=Vector(((layer-1.5)*.63, .19*math.cos(j*2+layer), 1.53+(j-(count-1)/2)*.47))
                nodes.append(center)
                bpy.ops.mesh.primitive_uv_sphere_add(segments=16,ring_count=10,radius=.113,location=center)
                node=bpy.context.object
                node.name="Neuron"
                node["layer"]=layer
                node.data.materials.append((ivory,cyan,cyan,amber)[layer])
            levels.append(nodes)
        for layer in range(3):
            for j,a in enumerate(levels[layer]):
                for k,b in enumerate(levels[layer+1]):
                    if abs(a.z-b.z)>1.1:
                        continue
                    edge=cylinder("Connection",(a+b)/2,.011,(b-a).length,blue)
                    edge.rotation_euler=(b-a).to_track_quat('Z','Y').to_euler()
                    if (k+j)%2==0:
                        dot=box("Activation",a,(.068,)*3,amber,.025)
                        dot["start"]=tuple(a)
                        dot["delta"]=tuple(b-a)
                        dot["layer"]=layer
    elif kind in ("handset","tablet","notebook","update"):
        laptop=kind=="notebook"
        w,h = {"update":(1.35,2.78),"handset":(1.35,2.78),"tablet":(1.86,2.54),"notebook":(2.55,1.65)}[kind]
        z=.36+h/2
        box("Aluminium shell",(0,0,z),(w,.18,h),steel,.088)
        box("Screen",(0,-.08,z),(w-.05,.09,h-.055),dark,.044)
        box("OLED",(0,-.13,z),(w-.14,.025,h-.2),blue,.012)
        if laptop:
            box("Keyboard deck",(0,-.59,.34),(w,1.36,.11),steel,.052)
            for j in range(4):
                for k in range(13):
                    box("Key",((k-6)*.176,-.28-j*.147,.408),(.154,.13,.036),charcoal,.012)
            box("Trackpad",(0,-1.02,.397),(.84,.36,.01),charcoal,.004)
        else:
            for j in range(2):
                box("Side button",(w/2,0,z+.37+.26*j),(.037,.07,.19),steel,.017)
        strip("Sensor island",0,-.154,z+h*.43,.31,.074,dark)
        disc("Selfie lens",.097,-.18,z+h*.43,.025,.014,blue)
        for j in range(3):
            strip("Reception",.36*w+j*.042,-.16,z+h*.39,.022,.022*(j+1),ivory)
        if kind=="update":
            hoop("Update ring",0,-.198,z+.13,.423,.025,steel)
            for k in range(16):
                angle=k*math.pi/8
                marker=disc("Install",.423*math.sin(angle),-.236,z+.13+.423*math.cos(angle),.052,.03,cyan)
                marker["step"]=k/16
            strip("Arrow",0,-.22,z+.15,.07,.37,ivory)
            for side in (-1,1):
                wing=strip("Arrow",side*.084,-.22,z+.046,.24,.065,ivory)
                wing.rotation_euler.y=-side*math.pi/4
        for j in range(0 if kind=="update" else 3):
            base=z+h*(.245-j*.18)
            strip("App card",0,-.17,base,w*.79,h*.146,charcoal)
            disc("Notification",-w*.28,-.208,base,.055*w,.028,(cyan,amber,ivory)[j])
            for k in range(2):
                strip("Message",.06*w,-.21,base+.035-k*.07,w*(.37-.12*k),.022,(ivory,steel)[k])
        strip("Track",0,-.18,z-.275*h,w*.74,.07,dark)
        bar=strip("Transfer",0,-.21,z-.275*h,w*.74,.06,cyan)
        bar["span"]=w*.74
        strip("Home",0,-.19,z-.385*h,.35,.025,ivory)
        for j in range(0 if kind=="update" else 4):
            packet=box("Payload",(.27*w,-.28,z),(.093,.093,.093),cyan,.019)
            packet["delay"]=j/4
            packet["range"]=h*.62
    elif kind=="silicon":
        box("PCB",(0,0,.37),(5.6,5.6,.18),blue)
        for side in (-1,1):
            for j in range(13):
                off=(j-6)*.136
                for axis in range(2):
                    pos=[off,side*1.80]
                    size=[.022,1.72]
                    if axis:
                        pos.reverse()
                        size.reverse()
                    box("Copper trace",(*pos,.477),(*size,.012),steel,.004)
                    if j%3==0:
                        pulse=box("Bus pulse",(*pos,.5),(.065,.065,.038),cyan,.01)
                        pulse["axis"]=axis
                        pulse["side"]=side
                        pulse["phase"]=j/13
        box("Socket",(0,0,.56),(1.98,1.98,.19),dark)
        for j in range(4):
            layer=box("Stack",(0,0,.72+.115*j),((1.82-j*.12),)*2+(.104,),
                      (steel,blue,amber,charcoal)[j],.04)
            layer["lift"]=j*.32
        for i in range(4):
            for j in range(4):
                tile=box("Die",((i-1.5)*.31,(j-1.5)*.31,1.135),(.284,.284,.052),cyan if i==j else blue,.012)
                tile["lift"]=.96
    elif kind=="storage":
        for j in range(4):
            z=.57+j*.49
            cylinder("Storage platter",(0,0,z),.87,.39,blue)
            cylinder("Metal edge",(0,0,z+.15),.9,.085,steel)
            cylinder("Light band",(0,0,z-.125),.882,.026,cyan)
            for k in range(5):
                disc("Link",-.21+.105*k,-.87,z,.027,.035,amber if k==4 else cyan)
        for j in range(10):
            bit=box("Data block",(0,-1,1.4),(.123,.123,.123),amber if j==0 else cyan,.025)
            bit["phase"]=j/10
    elif kind=="network":
        box("Router",(0,0,.63),(2.16,1.28,.57),ivory,.15)
        box("Front panel",(0,-.606,.64),(1.98,.115,.29),charcoal)
        for k in range(8):
            disc("Link",-.77+k*.22,-.677,.64,.043,.03,amber if k==0 else cyan)
        for side in (-1,1):
            cylinder("Antenna",(side*.93,.43,1.54),.065,1.52,charcoal,(0,side*.14,0))
            for j in range(6):
                box("Vent",(side*(.26+j*.09),0,.921),(.036,.62,.012),steel,.005)
        for j in range(3):
            wave=hoop("Wave",0,0,1.36,.74,.033,cyan)
            wave.rotation_euler.x=0
            wave["phase"]=j/3
    elif kind=="optics":
        cylinder("Pivot",(0,0,.51),.24,.58,steel)
        box("Camera housing",(0,0,1.27),(2.02,.84,1.34),ivory,.25)
        box("Faceplate",(0,-.39,1.27),(1.91,.19,1.24),charcoal,.095)
        for i,(r,m) in enumerate(((.58,steel),(.54,dark),(.46,blue),(.35,dark),(.27,blue),(.19,dark))):
            disc("Optical element",0,-.5-.05*i,1.27,r,.075,m)
        hoop("Lens trim",0,-.62,1.27,.49,.015,cyan)
        for j in range(12):
            a=j*math.pi/6
            disc("Infrared",.41*math.cos(a),-.65,1.27+.41*math.sin(a),.026,.025,red)
        disc("Highlight",-.105,-.81,1.39,.065,.02,ivory)
        disc("REC",.76,-.51,1.63,.055,.03,red)
        strip("Scanner",0,-.85,1.27,.78,.016,cyan)
    elif kind=="wearable":
        for sign in (-1,1):
            x=sign*.61
            hoop("Acetate frame",x,-.4,1.19,.53,.072,charcoal)
            disc("Polarizer",x,-.4,1.19,.51,.05,blue)
            hoop("Metal inset",x,-.44,1.19,.485,.012,steel)
            box("Temple",(1.18*sign,.45,1.41),(.12,1.79,.17),charcoal)
            box("Hinge",(1.15*sign,-.4,1.42),(.21,.19,.25),steel)
            disc("Sensor",1.15*sign,-.51,1.42,.078,.04,dark)
            disc("Status",1.15*sign,-.54,1.42,.032,.01,cyan)
            for j in range(3):
                strip("HUD",x,-.49,1.12+.1*j,.35+.08*j,.025,cyan)
        box("Bridge",(0,-.4,1.34),(.32,.12,.1),charcoal)
    elif kind=="rack":
        box("Cabinet",(0,0,1.46),(1.72,1.04,2.4),steel,.09)
        for i in range(8):
            z=.5+i*.27
            box("Blade",(0,-.54,z),(1.6,.19,.245),charcoal,.018)
            for j in range(11):
                strip("Vent",-.66+j*.078,-.65,z,.035,.135,dark)
            for j in range(3):
                disc("Link",.43+.11*j,-.65,z,.032,.03,cyan if j!=2 else amber)
    else:
        # Illustrate a role via an ID badge and a breach via a security console.
        alert=kind=="intrusion"
        accent=red if alert else cyan
        box("Chassis",(0,0,1.41),(1.96,.24,1.77),steel,.11)
        box("Display",(0,-.12,1.41),(1.84,.09,1.65),dark,.045)
        strip("Indicator",0,-.19,2.1,1.48,.038,accent)
        if kind=="workspace":
            # Three app tiles, a code editor and a job progressing through stages.
            for j,color in enumerate((cyan,amber,ivory)):
                strip("Tool tile",-.64,-.21,1.82-j*.39,.29,.29,blue)
                strip("Tool symbol",-.64,-.24,1.82-j*.39,.15,.04,color)
                strip("Tool symbol",-.64,-.24,1.82-j*.39,.04,.15,color)
            for j,width in enumerate((.58,.74,.44,.63,.33)):
                left=-.33+.1*(j%3)
                line=strip("Code line",left+width/2,-.23,1.9-j*.16,width,.055,(cyan,ivory,amber)[j%3])
                line["width"]=width
                line["row"]=j
            strip("Track",.19,-.21,.96,1.07,.11,blue)
            strip("Progress",.19,-.24,.96,1.07,.075,cyan)
        elif alert:
            hoop("Shackle",0,-.23,1.61,.29,.065,ivory)
            box("Lock",(0,-.3,1.35),(.86,.18,.57),red,.07)
            disc("Keyhole",0,-.41,1.4,.082,.03,dark)
            strip("Slot",0,-.42,1.3,.07,.15,dark)
            for j in range(5):
                strip("Incoming",-.65+.31*j,-.22,.82,.12,.063,amber)
        else:
            disc("Profile",-.42,-.22,1.63,.21,.06,ivory)
            box("Suit",(-.42,-.21,1.18),(.58,.085,.38),blue,.04)
            strip("Tie",-.42,-.27,1.21,.072,.28,cyan)
            for j in range(5):
                h=(.3,.47,.36,.65,.84)[j]
                bar=strip("Chart",.09+j*.146,-.22,1+h/2,.095,h,accent)
                bar["height"]=h
        box("Keyboard",(0,-.6,.35),(2.01,1.08,.12),steel)
        for j in range(4):
            for k in range(10):
                box("Key",(-.81+.18*k,-.91+j*.2,.44),(.154,.156,.059),charcoal,.012)

    from scene_environment import build as build_environment
    build_environment(kind,box,cylinder,paint)


def action_clock(shot,t,fps):
    """The first transfer verb determines when progress begins and where data travels."""
    start, end = shot["first"]/fps, shot["stop"]/fps
    inbound = {"download","downloads","receive","receives","write","writes","store","stores","save","saves","saved"}
    outbound = {"upload","uploads","send","sends","read","reads","retrieve","retrieves","fetch","fetches","open","opens"}
    cues=[(w,at) for w,at in shot["words"] if w in inbound|outbound]
    if not cues:
        cues=[("",start)]
    # Each transfer starts at its own spoken cue, rather than replaying
    # the first verb for the entire shot.
    index=max((i for i,(_,at) in enumerate(cues) if at<=t),default=0)
    verb,at=cues[index]
    stop=cues[index+1][1] if index+1<len(cues) else end
    at=max(start,min(end-1/fps,at))
    x=max(0,min(1,(t-at)/max(1/fps,stop-at-1/fps)))
    return x*x*(3-2*x), -1 if verb in inbound else 1


def persistent_clock(plan,shot,t,fps):
    """Replay the latest narrated transfer on the episode clock, not per-cut u."""
    scope=shot.get("continuity_id","episode")
    origin=shot.get("scene_origin",shot["first"])
    history=[(w,at) for past in plan if past["subject"]==shot["subject"]
             and past.get("continuity_id","episode")==scope and past["first"]>=origin
             for w,at in past["words"]]
    transfers={"download","downloads","receive","receives","write","writes","store","stores",
               "save","saves","saved","upload","uploads","send","sends","read","reads",
               "retrieve","retrieves","fetch","fetches","open","opens","capture","captures",
               "scan","scans","process","processes"}
    cues=[(w,at) for w,at in history if w in transfers]
    if not cues:
        return action_clock(shot,t,fps)
    latest=next(((w,at) for w,at in reversed(cues) if at<=t),None)
    if latest is None:
        return 0,1
    verb,at=latest
    incoming={"download","downloads","receive","receives","write","writes","store","stores","save","saves","saved"}
    x=max(0,min(1,(t-at)/.8))
    return x*x*(3-2*x),-1 if verb in incoming else 1


def animate(o,p,i,u,t,words,action,direction):
    n=o.name
    if n.startswith("Context packet"):
        f=max(0,min(1,(u-o["offset"])*1.7))
        o.location.z=p.z-.7*f
        o.location.x=p.x*(1-f)
    elif n.startswith("Context document"):
        f=max(0,min(1,(u-o["offset"])*2))
        o.location.z=p.z+.45*(1-f)
        o.rotation_euler.x=.35*(1-f)
    elif n.startswith("Context item"):
        f=max(0,min(1,(u-o["offset"])*2))
        o.location.y=p.y-.25*f
    elif n.startswith("Neuron"):
        o.scale=(1+.36*math.exp(-15*(3*u-o["layer"])**2),)*3
    elif n.startswith("Activation"):
        from mathutils import Vector
        progress=max(0,min(1,u*3-o["layer"]))
        o.location=Vector(o["start"])+Vector(o["delta"])*progress
        o.scale=(max(.01,math.sin(math.pi*progress)),)*3
    elif n.startswith("Install"):
        o.scale=(max(.025,min(1,16*(action-o["step"]))),)*3
    elif n.startswith("Arrow"):
        o.location.z=p.z+.065*math.cos(6.28*u)
    elif n.startswith("Transfer"):
        o.scale.x=.025+.975*action
        o.location.x=p.x-o["span"]*(1-o.scale.x)/2
    elif n.startswith("Payload"):
        f=(action+o["delay"])%1
        o.location.z=p.z+direction*(f-.5)*o["range"]
        o.rotation_euler.y=t*3
        o.scale=(math.sin(math.pi*f),)*3
    elif n.startswith("Bus pulse"):
        o.location[1-o["axis"]]=o["side"]*(2.68-1.67*((t+o["phase"])%1))
    elif n.startswith(("Stack","Die")):
        o.location.z=p.z+o["lift"]*(1-action)
    elif n.startswith("Data block"):
        phase=(o["phase"]+action*.52)%1
        angle=phase*math.pi*2
        o.location=(1.12*math.sin(angle),-1.12*math.cos(angle),1.52+direction*(phase-.5)*2.42)
        o.rotation_euler.z=angle
        o.scale=(min(1,math.sin(math.pi*phase)*4),)*3
    elif n.startswith("Wave"):
        f=(o["phase"]+u*1.25)%1
        o.location.z=1+1.48*f
        o.scale=(.18+1.27*f,.18+1.27*f,math.sin(f*math.pi))
    elif n.startswith("Code line"):
        o.scale.x=.1+.9*min(1,max(0,6*u-o["row"]))
        o.location.x=p.x-o["width"]*(1-o.scale.x)/2
    elif n.startswith("Progress"):
        o.scale.x=.02+.98*u
        o.location.x=p.x-.535*(1-o.scale.x)
    elif n.startswith("Scanner"):
        o.location.z+=.27*math.sin(2*math.pi*u)
    elif n.startswith(("Infrared","Link","Status")):
        o.scale=(.73+.26*math.sin(9*t+i),)*3
    elif n.startswith("HUD"):
        o.scale.x=.65+.35*math.sin(5*t+i)
        o.location.z+=.09*math.sin(4*t)
    elif n.startswith("Incoming"):
        o.location.x=-.74+1.48*((u+i*.2)%1)
    elif n.startswith("Shackle"):
        locked=bool(words & {"block","blocked","prevent","protect","secure","locked"})
        o.location.z+=.14*(1-u if locked else u)
    elif n.startswith("Chart"):
        o.scale.z=.15+.85*min(1,u*1.5)+.05*math.sin(t*6+i)
        o.location.z=1+o["height"]*o.scale.z/2
    elif n.startswith("Key"):
        o.location.z-=.027*max(0,math.sin(t*16+i*7))**12

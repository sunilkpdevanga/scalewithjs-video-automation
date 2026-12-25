"""Original miniature technology sets. No scripts, geometry or images from the network."""
import math

GROUPS = {
    "workspace": ("digital tools","digital tool","software tools","software tool","developer tools","web dashboard","dashboard","dashboards"),
    "optics": ("internal camera feed","camera feed","video feed","camera","cameras","webcam","webcams","security camera","camera lens"),
    "wearable": ("smart glasses","glasses","smartglasses","ar glasses","ai glasses"),
    "intrusion": ("attackers","attacker","hackers","hacker","threat actor","threat actors","cyberattack","cyberattacks","data breach","unauthorized access"),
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
    cylinder("Plinth",(0,0,.12),1.48,.22,steel)
    cylinder("Inset",(0,0,.24),1.46,.04,charcoal)
    if kind=="optics":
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


def animate(o,p,i,u,t,words):
    n=o.name
    if n.startswith("Code line"):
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

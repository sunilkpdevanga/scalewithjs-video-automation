"""Procedural physical sets and shot-specific light rigs for adaptive worlds.

A set is composed from the *type of grounded subject*, not its topic title.
No stock scene walls, logo assets or unrelated hardware are used as a visual
substitute. Materials use native PBR surfaces and actual geometry.
"""
import math

ABSTRACT={"semantic_neural","semantic_graph","semantic_signal","semantic_layer","semantic_wave","semantic_data","semantic_state","semantic_process","semantic_transform"}

FLOOR_KINDS={"person","server","resolver","cache","queue","semantic_vehicle"}
SURFACES={
 "clinical":((.38,.41,.42),.34,.12),
 "industry":((.095,.12,.14),.39,.55),
 "office":((.14,.083,.05),.48,.0),
 "retail":((.17,.17,.16),.36,.10),
 "laboratory":((.045,.058,.071),.29,.45),
 "domestic":((.24,.14,.077),.52,.0),
}
def zone(kind):
    if kind in {"semantic_health"}:return "clinical"
    if kind in {"semantic_vehicle","semantic_energy","semantic_mechanical","chip","custom"}:return "industry"
    if kind in {"semantic_payment","semantic_commerce"}:return "retail"
    if kind in {"doorbell","thermostat","watch","semantic_media","camera"}:return "domestic"
    if kind in {"server","resolver","database","queue","cache","replica","semantic_neural","semantic_signal","router"}:return "laboratory"
    return "office"

def build_base(world,box,paint):
    rows=max(1,math.ceil(len(world["entities"])/3))
    floor=paint("Physical matte concrete floor",(.042,.048,.055),.76,.02)
    wall=paint("Physical charcoal plaster",(.027,.033,.043),.86)
    # A single seamless physical stage; no repeating neon showroom panels.
    box("Adaptive continuous floor",(0,(rows-1)*1.025,-.095),(21,rows*2.05+16,.18),floor,.02)
    box("Adaptive distant backdrop",(0,(rows-1)*2.05+5.5,3.3),(20,.14,7.0),wall,.09)

def build_zone(e,box,cylinder,paint):
    from mathutils import Vector
    x,y,z=e["position"];eid=e["id"];kind=e["kind"];typ=zone(kind)
    rgb,rough,metal=SURFACES[typ]
    surface=paint("Environment "+typ+" work surface",rgb,rough,metal)
    steel=paint("Environment brushed alloy hardware",(.24,.29,.32),.33,.73)
    black=paint("Environment molded graphite polymer",(.025,.032,.038),.64)
    ivory=paint("Environment warm plaster",(.48,.44,.38),.84)
    teal=paint("Environment practical indicator",(.07,.42,.42),.28,.1)
    def B(name,loc,dim,mat=surface,bevel=.025):
        o=box("Zone "+eid+" "+name,(x+loc[0],y+loc[1],loc[2]),dim,mat,bevel)
        o["zone_owner"]=eid
        return o
    def C(name,loc,r,d,mat=steel,rot=(0,0,0)):
        o=cylinder("Zone "+eid+" "+name,(x+loc[0],y+loc[1],loc[2]),r,d,mat,rot)
        o["zone_owner"]=eid
        return o
    if kind in ABSTRACT:
        # Conceptual mechanisms float in the set; avoid a generic physical cabinet.
        return
    if kind in {"doorbell","thermostat"}:
        # Product's actual housing/mounting is built by entity_scene.
        return
    if kind=="semantic_vehicle":
        # Street section with physical lane markings and kerbs, not a table.
        B("asphalt road", (0,0,.015),(2.0,2.6,.03),black)
        for k in (-.72,.72):B("road edge",(k,0,.044),(.055,2.4,.013),ivory,.002)
        return
    if kind=="person" or e.get("set_role"):
        lab=e.get("set_role",eid) in {"scientist","researcher","technician"}
        # Recessed window bay, shelving and practical lights behind the actor.
        panel=paint("Frosted daylight",(.026,.074,.102),.52)
        node=panel.node_tree.nodes.get("Principled BSDF")
        node.inputs["Emission Color"].default_value=(.062,.21,.31,1)
        node.inputs["Emission Strength"].default_value=1.3
        oak=paint("Oak wood shelf",(.24,.10,.041),.46)
        B("wall recess",(0,.94,1.55),(1.98,.08,3.1),steel if lab else oak)
        B("daylight diffuser",(-.4,.88,1.63),(1.04,.04,1.9),panel)
        for j in range(3):
            B("window jamb",(-.92+.52*j,.84,1.63),(.035,.08,1.95),black)
        for j in range(4):
            h=.69+.54*j
            B("shelf",(.56,.72,h),(.82,.36,.043),ivory if lab else oak)
            if j==3:continue
            for i in range(4):
                xx=.3+.155*i
                height=.2+.045*((i+j)%4)
                if lab:
                    C("reagent bottle",(xx,.67,h+.022+height/2),.058,height,ivory)
                    C("bottle cap",(xx,.67,h+.043+height),.037,.042,teal)
                else:
                    B("reference volume",(xx,.67,h+.022+height/2),(.12,.21,height),[ivory,teal,black][(i+j)%3],.006)
        for i in range(9):
            slat=B("angled venetian blind",(-.4,.807,1.04+i*.17),(1.04,.07,.012),black,.004)
            slat.rotation_euler.x=.44
        if kind=="person":return
    if kind in FLOOR_KINDS:
        if kind!="person":
            B("floor mounting rails",(0,0,.035),(1.32,1.14,.07),steel)
            for xx in (-.59,.59):B("rack anchor",(xx,0,.11),(.06,.88,.12),black)
        return
    # Continuous physical counter with realistic seam, surface and fascia.
    B("worktop",(0,0,z-.065),(1.86,1.75,.13),surface,.035)
    B("front edge",(0,-.88,z-.061),(1.82,.024,.10),steel,.008)
    if typ=="industry":
        B("reinforced tool cabinet",(0,.09,z/2-.04),(1.47,1.15,z-.16),black,.04)
        for j in range(3):
            h=.18+j*.19
            B("drawer face",(0,-.50,h),(1.38,.052,.16),surface,.012)
            B("drawer handle",(0,-.535,h),(.42,.09,.035),steel,.008)
        # Grounded workshop tooling in the background, not in front of subject.
        B("rear workbench backsplash",(0,.83,z+.16),(1.80,.045,.34),steel,.012)
        for i in range(5):
            B("rear fastener",(-.64+i*.32,.792,z+.16),(.027,.014,.027),black,.003)
    elif typ=="clinical":
        B("clinical cabinet",(0,.08,.38),(1.56,1.22,.70),ivory,.045)
        B("cabinet split",(0,-.548,.38),(.018,.016,.65),black,.002)
        for sx in (-1,1):B("sanitary cabinet pull",(sx*.19,-.565,.52),(.035,.045,.17),steel,.012)
    elif typ=="laboratory":
        B("equipment chassis",(0,.08,.40),(1.54,1.23,.70),black,.04)
        for i in range(7):B("equipment ventilation",(-.60+i*.20,-.551,.50),(.11,.012,.055),steel,.005)
        for i in range(3):B("equipment indicator",(.42+i*.075,-.56,.26),(.045,.013,.025),teal,.004)
    elif typ=="retail":
        B("checkout counter",(0,.06,.38),(1.68,1.38,.71),surface,.06)
        B("counter protective edge",(0,-.65,.68),(1.67,.06,.065),black,.02)
    else:
        # Authentic open office desk with simple support legs.
        for sx in (-1,1):
            for sy in (-1,1):
                B("desk steel leg",(sx*.73,sy*.66,.38),(.085,.085,.75),black,.014)
        B("desk cable tray",(0,.52,.68),(1.36,.22,.07),black,.02)

def visibility(base,ids):
    for o,_ in base:
        if o.get("zone_owner"):o.hide_render=o["zone_owner"] not in ids

def lights(scene,theme,aim):
    """Only three motivated softbox lights per shot, targeted to the camera's
    actual focal composition. Eliminates broad washed-out lighting from
    dozens of independently lit workstations; deterministic across shards."""
    import bpy
    from visual_theme import accent,PALETTES
    bg=PALETTES[theme][0];tint=accent(theme)
    # Distinct theme palettes affect ambient colour and light temperature,
    # without tinting physical materials into unreadable neon.
    ambient=tuple(.40+.35*v for v in tint)
    warm=tuple(.82+.18*v for v in tint)
    scene.world=bpy.data.worlds.new("Adaptive low-key ambient")
    scene.world.use_nodes=True
    node=scene.world.node_tree.nodes["Background"]
    node.inputs["Color"].default_value=(*ambient,1)
    node.inputs["Strength"].default_value=.20
    for name,power,size,color in (
        ("Adaptive key",520,2.1,warm),
        ("Adaptive fill",120,2.6,(.76,.87,1)),
        ("Adaptive rim",650,1.3,tuple(.50+.50*v for v in tint)),
        ("Adaptive top",105,1.8,(.98,.98,1))):
        data=bpy.data.lights.new(name,"AREA");data.energy=power;data.shape="DISK";data.size=size;data.color=color
        light=bpy.data.objects.new(name,data);scene.collection.objects.link(light)
    scene.view_settings.view_transform="AgX"
    try:scene.view_settings.look="AgX - Medium High Contrast"
    except TypeError:pass

def light_pose(scene,design,aim):
    from mathutils import Vector
    target=Vector(design["target"]);location=Vector(design["location"])
    f=(location-target).normalized();h=Vector((f.x,f.y,0)).normalized();right=Vector((-h.y,h.x,0))
    for name,p in {
        "Adaptive key":target+h*2.3-right*1.7+Vector((0,0,2.2)),
        "Adaptive fill":target+h*2.0+right*2.2+Vector((0,0,.9)),
        "Adaptive rim":target-h*1.8+right*1.1+Vector((0,0,1.7)),
        "Adaptive top":target+Vector((0,0,2.5)),
    }.items():
        o=scene.objects.get(name)
        if o:
            # Restore each lamp explicitly when crossing from portrait to product.
            o.data.energy=({"Adaptive key":230,"Adaptive fill":35,"Adaptive rim":265,"Adaptive top":32}
                if design.get("actor_portrait") else
                {"Adaptive key":520,"Adaptive fill":120,"Adaptive rim":650,"Adaptive top":105})[name]
            o.location=p
            aim(o,target)

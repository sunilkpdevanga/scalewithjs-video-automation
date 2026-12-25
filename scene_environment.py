"""Original procedural surroundings with production-safe, bounded geometry."""
import math


def build(kind, box, cylinder, paint):
    """Create recognizable spaces without downloading or executing AI assets."""
    import bpy
    wall=paint("Room plaster",(.12,.16,.21),.8)
    wood=paint("Walnut",(.21,.09,.038),.48)
    metal=paint("Room aluminium",(.36,.42,.48),.25,.68)
    glass=paint("Window glass",(.052,.21,.29),.13,.42)
    lamp=paint("Practical light",(.9,.82,.66),.22)
    signal=paint("Information light",(.04,.7,.93),.24)
    for mat, strength in ((lamp,.85),(signal,.45)):
        shader=mat.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Emission Color"].default_value=shader.inputs["Base Color"].default_value
        shader.inputs["Emission Strength"].default_value=strength

    def panel(name,loc,size,mat=wall):
        return box(name,loc,size,mat,.025)

    def window(x,z=2.5):
        panel("Window surround",(x,2.15,z),(.92,.14,1.75),metal)
        panel("Frosted window",(x,2.055,z),(.82,.04,1.65),glass)
        panel("Window mullion",(x,2.018,z),(.035,.02,1.61),metal)
        panel("Window sill",(x,1.99,z-.87),(1.05,.2,.07),wood)

    if kind=="legal":
        # An illustrative hearing room, not a reconstruction of any specific court.
        panel("Hearing room rear wall",(0,2.45,2.1),(11,.2,4.4),wood)
        for x in (-3,-1.65,1.65,3):
            panel("Walnut pilaster",(x,2.24,2.0),(.18,.26,4.1),wood)
        panel("Central wall inset",(0,2.25,2.8),(2.6,.12,1.8),wall)
        panel("Counsel table",(0,-1.05,.43),(3.05,.66,.15),wood)
        for x in (-1.3,1.3):
            panel("Counsel table leg",(x,-1.05,.2),(.13,.52,.4),wood)
            panel("Document stack",(x*.58,-1.1,.52),(.47,.6,.025),lamp)
        cylinder("Gavel head",(.76,-.35,1.69),.104,.35,wood,(0,math.pi/2,0))
        cylinder("Gavel handle",(.76,-.12,1.68),.036,.45,wood,(math.pi/2,0,0))
        cylinder("Gavel block",(.76,-.34,1.59),.20,.05,wood)
        # Fine architectural details read as an interior, rather than a turntable.
        for j in range(8):
            panel("Bench panelling",((j-3.5)*.33,-.22,.99),(.29,.03,.52),wood)
    elif kind in {"retail","privacy"}:
        panel("Interior back wall",(0,2.45,2.1),(11,.2,4.4),wall)
        for x in (-2.8,-1.6,1.6,2.8):
            window(x)
        for x in (-2.25,2.25):
            panel("Structural column",(x,1.95,1.85),(.14,.18,3.7),metal)
        panel("Store or lobby ceiling strip",(0,1.9,3.5),(5.1,.20,.07),lamp)
        if kind=="privacy":
            # Distinct camera and terminal make the data relationship visible.
            for x in (-1.55,1.55):
                panel("Privacy terminal",(x,.25,.81),(.38,.32,1.5),metal)
                panel("Terminal screen",(x,.058,1.25),(.30,.032,.43),glass)
                panel("Terminal indicator",(x,.035,1.45),(.18,.018,.027),signal)
            panel("Privacy camera mount",(0,1.75,2.87),(.22,.2,.48),metal)
            panel("Privacy camera housing",(0,1.58,2.67),(.52,.43,.27),metal)
            cylinder("Privacy camera lens",(0,1.33,2.67),.104,.08,glass,(math.pi/2,0,0))
        else:
            for x in (-1.75,1.75):
                panel("Retail display counter",(x,-.35,.52),(.7,.95,1.04),wood)
                panel("Display countertop",(x,-.35,1.08),(.75,1,.1),metal)
                panel("Display product",(x,-.35,1.25),(.38,.43,.22),glass)
            panel("Retail terminal",(1.68,-.55,1.4),(.30,.09,.37),metal)
            panel("Retail screen",(1.68,-.61,1.4),(.26,.02,.3),glass)
            panel("Retail receipt",(1.68,-.66,1.09),(.22,.08,.018),lamp)
    elif kind in {"rack","storage","network","inference","silicon","intrusion"}:
        panel("Data facility back wall",(0,2.9,2.1),(12,.18,4.4),wall)
        for x in (-2.4,2.4):
            panel("Rack row side",(x,1.45,1.45),(.95,1.2,2.9),metal)
            panel("Rack row face",(x,.81,1.45),(.84,.10,2.72),wall)
            for z in (.42,.74,1.06,1.38,1.7,2.02,2.34):
                panel("Facility blade",(x,.73,z),(.72,.08,.23),metal)
                panel("Facility status",(x+.27,.67,z),(.08,.015,.028),signal)
        for x in (-1.8,1.8):
            panel("Cable conduit",(x,1.8,3.26),(.12,2.8,.12),metal)
        panel("Ceiling light fixture",(0,1.8,3.45),(3.8,.3,.08),lamp)
    else:
        # A workbench or office, with a desk surface and believable depth.
        panel("Workspace back wall",(0,2.8,2.25),(10,.18,4.5),wall)
        for x in (-2.3,-1.15,1.15,2.3):
            window(x,2.8)
        panel("Work surface",(0,0,.03),(5.8,2.8,.14),wood)
        for x in (-2.55,2.55):
            panel("Worktop leg",(x,.38,-.43),(.13,1.25,.95),metal)
        panel("Practical light bar",(0,1.88,3.11),(3.3,.13,.075),lamp)
        panel("Desk notebook",(-1.6,-.55,.16),(.54,.42,.06),wall)
        panel("Notebook paper",(-1.6,-.55,.20),(.48,.36,.022),lamp)


def action_anchor(target, objects):
    """Resolve action target to a concrete mesh group when present."""
    names = {
        "phone": ("Phone chassis","Chassis","Display","Screen glass"),
        "smartphone": ("Phone chassis","Chassis","Display","Screen glass"),
        "screen": ("Screen glass","Display","Terminal screen"),
        "app": ("App card","Tool tile","Display"),
        "camera": ("Camera housing","Privacy camera housing","Sensor","Optical element"),
        "face": ("Person head","Profile"), "identity": ("Person head","Profile","Terminal screen"),
        "server": ("Cabinet","Rack row face","Blade"), "database": ("Storage platter","Data block"),
        "record": ("Context document","Document stack","Storage platter"),
        "packet": ("Data block","Payload","Context packet"), "lock": ("Lock","Privacy barrier"),
        "glasses": ("Acetate frame","Sensor","HUD"),
        "smart glasses": ("Acetate frame","Sensor","HUD"),
        "document": ("Context document","Document stack"),
        "product": ("Context item","Display product"),
        "privacy": ("Privacy barrier","Privacy terminal"),
        "heart": ("Heart",), "scene": (),
    }
    target=target.casefold()
    prefixes=names.get(target,())
    if not prefixes:
        prefixes=tuple(prefix for key,prefixes in names.items() if key in target.split() for prefix in prefixes)
    for prefix in prefixes:
        found=next((obj for obj in objects if obj.name.startswith(prefix)),None)
        if found is not None:
            return found.location.copy()
    return None

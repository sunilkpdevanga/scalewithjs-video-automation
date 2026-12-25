"""Bounded deterministic background geometry, independent of render worker."""
import hashlib
import random

SUPPORTED={"phone","money","power"}
OUTDOOR={"vehicle","building","water","road","nature"}
TECH={"handset","update","notebook","tablet","silicon","storage","network","workspace","optics","wearable","rack","inference","privacy","legal","retail","intrusion","advisor"}
LAYOUTS={"workbench","network lab","operations center","studio"}

def layout(prop, theme, environment=None):
    if prop not in SUPPORTED|OUTDOOR|TECH|{"entity_world"}:
        return []
    seed=int.from_bytes(hashlib.sha256((prop+":"+theme+":"+str(environment)).encode()).digest()[:8],"big")
    rng=random.Random(seed)
    panels=[]
    if prop in OUTDOOR:
        for side in (-1,1):
            for i in range(3):
                h=rng.uniform(.45,.85)
                panels.append(("Environment roadside bollard",(side*3.15,3.5+i*1.5,h/2),(.12,.12,h)))
    elif prop=="entity_world":
        # Keep the entity grid and its camera corridor clear.
        for side in (-1,1):
            for i in range(3):
                h=rng.uniform(.7,1.6)
                panels.append(("Environment peripheral column",(side*4.8,1.5+i*2.25,h/2),(.16,.16,h)))
    else:
        style=environment if environment in LAYOUTS else ("network lab" if prop in {"storage","network","rack","inference"} else "workbench")
        for side in (-1,1):
            for i in range(4):
                height=rng.uniform(.65,2.1)
                width=rng.uniform(.10,.19)
                name={"network lab":"Equipment bay trim","operations center":"Operations wall rib","studio":"Studio acoustic rib","workbench":"Workshop acoustic panel"}[style]
                panels.append(("Environment "+name,(side*(2.65+i*.18),2.55+i*.08,height/2),(width,.22,height)))
    return panels

def build(prop,theme,box,material,environment=None):
    for name,location,dimensions in layout(prop,theme,environment):
        box(name,location,dimensions,material,.025)

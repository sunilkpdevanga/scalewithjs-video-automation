"""Deterministic background geometry, independent of render worker."""
import hashlib
import random

SUPPORTED={"phone","money","power"}

def layout(prop, theme):
    if prop not in SUPPORTED:
        return []
    seed=int.from_bytes(hashlib.sha256((prop+":"+theme).encode()).digest()[:8],"big")
    rng=random.Random(seed)
    panels=[]
    for side in (-1,1):
        for i in range(4):
            height=rng.uniform(.65,2.1)
            panels.append(("Environment acoustic panel", (side*(2.65+i*.18),2.55+i*.08,height/2),(.12,.22,height)))
    return panels

def build(prop,theme,box,material):
    for name,location,dimensions in layout(prop,theme):
        box(name,location,dimensions,material,.025)

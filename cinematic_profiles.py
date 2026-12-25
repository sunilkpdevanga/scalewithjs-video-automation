"""Procedural art direction variants, stable across distributed workers."""
import hashlib
import math

CAMERAS=tuple((a,b) for a in range(10) for b in range(10))
LIGHTS=tuple((a,b,c) for a in range(2) for b in range(10) for c in range(10))
ANIMATIONS=tuple((a,b,c) for a in range(5) for b in range(8) for c in range(5))

def pick(items,*key):
    digest=hashlib.sha256(":".join(map(str,key)).encode()).digest()
    return items[int.from_bytes(digest[:8],"big")%len(items)]

def camera_variant(design,theme,subject,index,u,multiple):
    a,b=pick(CAMERAS,theme,subject,index)
    envelope=math.sin(math.pi*max(0,min(1,u)))**2
    scale=.35 if multiple else 1
    return dict(angle=design["angle"]+(a-4.5)*.012*envelope*scale,
                distance=design["distance"]*(1+(b-4.5)*.008*envelope*scale),
                height=design["height"])

def lighting_variant(theme,prop):
    a,b,c=pick(LIGHTS,theme,prop)
    return dict(side=1 if a else -1,softness=2.8+b/9*1.2,fill=240+c/9*100)

def action_envelope(elapsed,theme,kind,subject):
    a,b,c=pick(ANIMATIONS,theme,kind,subject)
    t=max(0,elapsed)
    return (1-math.exp(-(9+a*1.5)*t))*math.exp(-(1.8+b*.12)*t)*( .8+c*.1 )

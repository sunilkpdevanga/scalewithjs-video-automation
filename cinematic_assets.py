"""Bounded native mesh detail; no external assets or paid services."""
import math

def vehicle_details(box,cylinder,metal,black,glass,white,road=False):
    width=.52 if road else .64
    axle=.68 if road else .78
    z=.28 if road else .32
    for x in (-width,width):
        side=1 if x>0 else -1
        for y in (-axle,axle):
            for i in range(5):
                a=2*math.pi*i/5
                cylinder("Wheel detail lug",(x+side*.10,y+.085*math.cos(a),z+.085*math.sin(a)),.019,.025,metal,(0,math.pi/2,0))
        box("Side mirror",(x*1.15,-.30,.86),(.20,.15,.12),black,.035)
    box("Rear bumper",(0,axle+.28,.38),(width*1.8,.10,.13),metal,.035)

def character_parts(b,c,body,graphite,skin=None):
    """Rigid, articulated shoulder/elbow/hip/knee joint meshes."""
    skin=skin or body
    for side,x in (("left",-.36),("right",.36)):
        c(side+" shoulder",(x,0,.87),.105,.16,body,(0,math.pi/2,0))
        b(side+" upper arm",(x,0,.735),(.17,.19,.27),body,.06,"arm_"+side+"_upper")
        c(side+" elbow",(x,0,.60),.078,.16,body,(0,math.pi/2,0),"arm_"+side+"_upper")
        b(side+" forearm",(x,0,.465),(.15,.17,.27),body,.05,"arm_"+side+"_lower")
        c(side+" hand",(x,0,.29),.075,.11,skin,role="arm_"+side+"_lower")
    for side,x in (("left",-.21),("right",.21)):
        b(side+" thigh",(x,0,.36),(.22,.24,.24),graphite,.045,"leg_"+side+"_upper")
        c(side+" knee",(x,0,.24),.088,.19,graphite,(0,math.pi/2,0),"leg_"+side+"_upper")
        b(side+" shin",(x,0,.15),(.19,.20,.19),graphite,.045,"leg_"+side+"_lower")
        b(side+" shoe",(x,-.07,.055),(.23,.35,.11),graphite,.045,"leg_"+side+"_lower")

def joint_angles(frame,action,side,limb):
    q=max(0,min(1,(frame-action["frame"])/max(1,action["end"]-action["frame"])))
    amount=math.sin(math.pi*q)**2
    if limb=="arm":
        return (-.50*amount,-.85*amount) if side=="right" else (-.20*amount,-.35*amount)
    return (.22*amount,-.38*amount)

def arm_offset(frame,action,side):
    # Retain public helper for existing consumers.
    q=max(0,min(1,(frame-action["frame"])/max(1,action["end"]-action["frame"])))
    amount=math.sin(math.pi*q)
    return (0,-.22*amount,.18*amount) if side=="right" else (0,-.06*amount,.04*amount)


def assembly_separation(words,t):
    """Absolute narration clock; retain exploded state until reassembly."""
    origin=target=0.0
    onset=-1.0
    def value(at):
        q=max(0,min(1,(at-onset)/.8))
        return origin+(target-origin)*q*q*(3-2*q)
    for word,at in sorted(words,key=lambda item:item[1]):
        if at>t:break
        if word in {"disassemble","disassembled","explode","exploded","detach","detached"}:
            next_target=1.0
        elif word in {"assemble","assembled","reassemble","reassembled","install","installed","attach","attached"}:
            next_target=0.0
        else:continue
        if next_target==target:continue
        origin=value(at)
        target=next_target
        onset=at
    return value(t)


def separation_offset(position,pivot,amount):
    return tuple((float(a)-float(b))*.65*amount for a,b in zip(position,pivot))

def ballistic_height(elapsed,height,gravity=9.81):
    """Analytic free fall against a fixed floor, not a rigid-body solver."""
    return max(0.0,height-.5*gravity*max(0.0,elapsed)**2)


def suspension_displacement(elapsed):
    """Bounded damped spring response to a narrated road bump."""
    if elapsed<0 or elapsed>2.0:
        return 0.0
    return .065*math.exp(-3.5*elapsed)*math.sin(13*elapsed)


def panel_reveal(words,t):
    """Persistent cutaway reveal using the same continuous assembly clock."""
    opening={"cutaway","cutaways","cross-section","crosssection"}
    closing={"reassemble","reassembled","closed","close"}
    cues=[("disassemble" if w in opening else "reassemble",at)
          for w,at in words if w in opening or w in closing]
    return assembly_separation(cues,t)

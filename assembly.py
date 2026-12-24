"""Constrained model recipes. Only vetted Blender operations can consume the data."""
import sys, json, math, hashlib, struct, subprocess
from pathlib import Path

SHAPES=["box","cylinder","cone","sphere","ring"]
PALETTE=["ivory","steel","charcoal","amber","blue","teal","red","green","wood"]
vec={"type":"array","items":{"type":"number"},"minItems":3,"maxItems":3}
# Force the model to choose named components. Avoid position-dependent codes.
component=dict(shape=dict(type="string",enum=SHAPES),color=dict(type="string",enum=PALETTE),
               center=vec,size=vec,angles=vec,moving=dict(type="boolean"))
schema=dict(type="object",required=["parts","axis","pivot","action"],additionalProperties=False,
    properties=dict(parts=dict(type="array",minItems=4,maxItems=7,items=dict(
        type="object",properties=component,required=list(component),additionalProperties=False)),
        axis={"type":"string","enum":["X","Y","Z"]},pivot=vec,
        action={"type":"string","enum":["spin","swing","slide","lift"]}))


def scaled(raw):
    parts=[dict(p,center=[v/100 for v in p["center"]],size=[v/100 for v in p["size"]]) for p in raw["parts"]]
    # A rigid assembly may illustrate how the top section fits onto its support.
    # Only separate an existing, distinct cap for a lift, never invent a hinge.
    if raw["action"]=="lift" and parts and all(p["moving"] is False for p in parts):
        top=max(parts,key=lambda p:p["center"][2])
        if top["center"][2]>0 and len({tuple(p["size"]) for p in parts})>=3:
            top["moving"]=True
    return validate(dict(parts=parts,axis=raw["axis"],pivot=[n/100 for n in raw["pivot"]],action=raw["action"]))


def decode(raw):
    parts=[]
    for row in raw["parts"]:
        shape,color,x,y,z,w,d,h,rx,ry,rz,moving=row
        if not (0<=shape<len(SHAPES) and 0<=color<len(PALETTE) and moving in (0,1)):
            raise ValueError("Bad part indices")
        parts.append(dict(shape=SHAPES[shape],color=PALETTE[color],center=[x/100,y/100,z/100],
                          size=[w/100,d/100,h/100],angles=[rx,ry,rz],moving=bool(moving)))
    # A rigid assembly may illustrate how the top section fits onto its support.
    # Only separate an existing, distinct cap for a lift, never invent a hinge.
    if raw["action"]=="lift" and parts and all(p["moving"] is False for p in parts):
        top=max(parts,key=lambda p:p["center"][2])
        if top["center"][2]>0 and len({tuple(p["size"]) for p in parts})>=3:
            top["moving"]=True
    return validate(dict(parts=parts,axis=raw["axis"],pivot=[n/100 for n in raw["pivot"]],action=raw["action"]))


def validate(recipe):
    def check(v,low,high):
        if not isinstance(v,list) or len(v)!=3 or not all(type(x) in (int,float) and low<=x<=high for x in v):
            raise ValueError("Bad vector")
    if recipe["axis"] not in ("X","Y","Z") or recipe["action"] not in ("spin","swing","slide","lift"):
        raise ValueError("Unknown rig")
    check(recipe["pivot"],-3,3)
    parts=recipe["parts"]
    if not 4<=len(parts)<=24:
        raise ValueError("Part count")
    for p in parts:
        if p["shape"] not in SHAPES or p["color"] not in PALETTE or type(p["moving"])!=bool:
            raise ValueError("Unknown component")
        check(p["center"],-4,4)
        check(p["size"],.015,5)
        check(p["angles"],-360,360)
    if len({tuple(p["center"]) for p in parts})<3 or len({p["moving"] for p in parts})!=2:
        raise ValueError("No articulated assembly")
    return recipe


def turbine():
    parts=[]
    def add(shape,color,pos,size,angles=(0,0,0),moving=False):
        parts.append(dict(shape=shape,color=color,center=list(pos),size=list(size),angles=list(angles),moving=moving))
    add("cylinder","steel",(0,0,.07),(.57,.57,.14))
    add("cylinder","amber",(0,0,.2),(.26,.26,.2))
    add("cone","ivory",(0,0,1.27),(.22,.22,2.12))
    add("box","ivory",(0,.04,2.3),(.28,.68,.26))
    add("box","teal",(0,.28,2.43),(.22,.13,.05))
    add("sphere","amber",(0,-.38,2.3),(.3,.29,.3))
    for a in (0,120,240):
        t=math.radians(a)
        for r,width,length,color in [(.29,.123,.4,"ivory"),(.74,.087,.54,"ivory"),(1.05,.073,.1,"red")]:
            add("box",color,(r*math.sin(t),-.36,2.3+r*math.cos(t)),(width,.052,length),(0,a,12),True)
    return dict(axis="Y",action="spin",pivot=[0,-.36,2.3],parts=parts)


def lamp():
    # Hinged task light. Rotate the shade, bulb and hood around the same pin.
    return decode(dict(axis="Y",pivot=[0,0,147],action="swing",parts=[
        [1,2,-22,0,4,86,78,8,0,0,0,0],
        [1,3,-22,0,9,74,68,3,0,0,0,0],
        [1,2,-22,0,12,72,66,5,0,0,0,0],
        [1,1,-42,0,55,7,7,92,0,-25,0,0],
        [1,2,-61,0,96,19,19,20,90,0,0,0],
        [1,3,-61,-11,96,10,10,4,90,0,0,0],
        [1,1,-30,0,122,7,7,82,0,50,0,0],
        [1,2,0,0,147,19,19,19,90,0,0,0],
        [1,3,0,-11,147,10,10,4,90,0,0,0],
        [1,2,8,0,139,20,20,22,0,-45,0,1],
        [2,5,25,0,122,61,61,37,0,-45,0,1],
        [4,3,38,0,109,62,62,6,0,-45,0,1],
        [3,0,38,0,109,26,26,26,0,0,0,1]]))


def aircraft():
    # Propeller, spinner and tips turn as a unit around the longitudinal axis.
    return decode(dict(axis="Y",pivot=[0,-99,52],action="spin",parts=[
        [3,3,0,0,52,51,195,46,0,0,0,0],
        [3,2,0,-8,69,36,74,33,0,0,0,0],
        [1,1,0,-83,52,43,43,24,90,0,0,0],
        [0,3,0,-14,48,257,46,9,0,0,0,0],
        [0,6,123,-14,48,12,46,10,0,0,0,0],
        [0,6,-123,-14,48,12,46,10,0,0,0,0],
        [0,6,0,77,52,91,25,7,0,0,0,0],
        [0,6,0,77,70,7,30,42,-23,0,0,0],
        [3,6,0,-104,52,20,24,20,0,0,0,1],
        [3,2,0,-99,52,11,6,93,0,0,0,1],
        [3,0,0,-99,94,6,6,10,0,0,0,1],
        [3,0,0,-99,10,6,6,10,0,0,0,1],
        [1,1,-20,-25,29,5,5,43,0,21,0,0],
        [1,1,20,-25,29,5,5,43,0,-21,0,0],
        [1,2,-27,-25,12,24,24,10,0,90,0,0],
        [1,2,27,-25,12,24,24,10,0,90,0,0]]))


def upright(term):
    # Build a vertical profile in centimeters. Each section rests on the
    # previous one. Drive the optic, shade or cap from the same joint.
    parts=[]
    def add(shape,color,z,w,h,mobile=False,y=0,d=None):
        parts.append(dict(shape=shape,color=color,center=[0,y,z],size=[w,d or w,h],
                          angles=[0,0,0],moving=mobile))
    beacon=term.endswith(("lighthouse","beacon","watchtower"))
    if beacon:
        add("cylinder","steel",5,78,10)
        add("cone","ivory",65,57,110)
        for z in (32,69,106):
            add("box","charcoal",z,6,12,False,-(28-(z-10)*.135),4)
        for z in (47,86):
            add("cylinder","red",z,60-(z-10)*.27,11)
        add("cylinder","charcoal",121,49,5)
        add("cylinder","red",125,36,3)
        add("cylinder","teal",137,27,21)
        add("box","amber",137,13,16,True,-14,7)
        add("sphere","ivory",137,11,12,True,-18,6)
        add("cone","red",153,42,12)
        add("sphere","steel",161,7,7)
        return scaled(dict(parts=parts,action="spin",axis="Z",pivot=[0,0,137]))
    height=145 if "floor" in term or "standing" in term else 52
    radius=21 if height>80 else 16
    color=next((c for c in PALETTE if c in term.split()),"teal")
    add("cylinder","charcoal",2,radius*2,4)
    add("cylinder","amber",5,radius*1.7,2)
    add("cylinder","steel",height/2+3,5,height-6)
    add("cylinder","amber",height-6,8,11)
    add("sphere","ivory",height+4,15,19)
    add("cone",color,height+8,2.2*radius,24,True)
    add("ring","amber",height-4,2.2*radius,2,True)
    add("cylinder","amber",height+20,1.07*radius,2,True)
    return scaled(dict(parts=parts,action="swing",axis="Y",pivot=[0,0,height+4]))
def launch_pad():
    # An illustrative orbital launch stand. The service gantry retracts
    # horizontally, leaving the stack stationary on the launch mount.
    return dict(gantry=True,**decode(dict(axis="X",pivot=[0,0,0],action="slide",parts=[
        [0,2,0,0,6,156,108,12,0,0,0,0],
        [0,1,0,0,14,142,96,5,0,0,0,0],
        [1,2,12,0,23,55,55,14,0,0,0,0],
        [1,3,12,0,30,47,47,4,0,0,0,0],
        [1,2,12,0,37,26,26,10,0,0,0,0],
        [1,0,12,0,95,28,28,108,0,0,0,0],
        [1,2,12,0,149,29,29,15,0,0,0,0],
        [1,0,12,0,173,28,28,34,0,0,0,0],
        [2,0,12,0,204,28,28,28,0,0,0,0],
        [3,0,12,0,218,13,13,13,0,0,0,0],
        [1,6,12,0,122,29,29,7,0,0,0,0],
        [0,1,-41,6,99,19,21,165,0,0,0,0],
        [0,2,-41,-5,96,12,3,156,0,0,0,0],
        [1,6,-41,6,192,4,4,28,0,0,0,0],
        [0,3,-41,6,181,28,26,5,0,0,0,0],
        [0,3,-41,6,59,28,26,5,0,0,0,0],
        [0,3,-41,6,93,28,26,5,0,0,0,0],
        [0,6,-20,0,168,39,10,7,0,0,0,1],
        [0,1,-20,0,161,41,6,4,0,-18,0,1],
        [0,6,-20,0,111,39,10,7,0,0,0,1],
        [0,1,-20,0,104,41,6,4,0,-18,0,1]])))


LAUNCH_TERMS={"launch pad","launch pads","launchpad","launch tower","rocket","rockets",
              "space rocket","launch vehicle","orbital rocket"}
PRESETS={**dict.fromkeys(LAUNCH_TERMS,launch_pad),"wind turbine":turbine,"wind turbines":turbine,
         "desk lamp":lamp,"task lamp":lamp,"reading lamp":lamp,
         "toy airplane":aircraft,"toy plane":aircraft,"propeller plane":aircraft,"model airplane":aircraft}


def design(term,shots):
    if term in PRESETS:
        return PRESETS[term]()
    if term.endswith(("lighthouse","beacon","watchtower","floor lamp","table lamp","standing lamp","bedside lamp")):
        return upright(term)
    from episode_generator import model_json
    context=" ".join(w for shot in shots for w,t in shot["words"])[:300]
    prompt=("Design a recognizable scale model of "+term+" in Blender. Spoken context: "+json.dumps(context)+
        ". Use five touching shapes. Overall size 150 cm, Z up, viewer at negative Y. "
        "Use centimeters. center and pivot are XYZ coordinates. size is full width depth height before rotation, "
        "minimum dimension 3. Angles in degrees. Cylinder and cone point up. "
        "Set moving true only on one part and choose its physical pivot. Use lift for a rigid object's lid. "
        "Choose distinct component dimensions and material colors to reproduce the silhouette.")
    return scaled(model_json(prompt,int(hashlib.sha256(prompt.encode()).hexdigest()[:7],16),schema))


def segment(bake,start,count,dest):
    with bake.open("rb") as f:
        objects,total=struct.unpack("ii",f.read(8))
        if not 0<=start<start+count<=total:
            raise ValueError("Bad animation range")
        for _ in range(objects):
            f.seek(16,1)
            f.seek(36*struct.unpack("i",f.read(4))[0],1)
        offset=f.tell()
        stride=52+48*objects
        f.seek(8)
        header=f.read(offset-8)
        f.seek(offset+start*stride)
        dest.write_bytes(struct.pack("ii",objects,count)+header+f.read(count*stride))


def build(term,shots,folder,recipe):
    from world_plates import verify_motion
    root=Path(__file__).resolve().parent
    folder.mkdir(parents=True,exist_ok=True)
    track=folder/"assembly.json"
    track.write_text(json.dumps(dict(shots=shots,plan=shots,fps=24,recipe=validate(recipe))))
    bake=folder/(term.replace(" ","-")+".bin")
    subprocess.run(["blender","-b","-t","2","--python-exit-code","1","--python",root/"real_world_scene.py",
                    "--","assembly",track,bake],check=True,timeout=60)
    verify_motion(bake,shots)
    return bake


def studio_command(path):
    return [sys.executable,Path(__file__).with_name("studio.py"),path]


def create(term,shots,folder):
    from PIL import Image
    from subject_media import verify_pixels
    recipe=validate(design(term,shots))
    bake=build(term,shots,folder,recipe)
    images=[]
    total=sum(s["stop"]-s["first"] for s in shots)
    preview=folder/"sample.bin"
    for i in (0,total//2,total-1):
        segment(bake,i,1,preview)
        rgb=subprocess.check_output(studio_command(preview),timeout=30)
        images.append(Image.frombytes("RGB",(1080,1920),rgb).crop((0,420,1080,1500)).resize((336,336)))
    score=verify_pixels(images,"rocket on a launch pad" if term in LAUNCH_TERMS else term)
    return dict(term=term,recipe=recipe,score=score,file=bake.name,frames=total,
                sha256=hashlib.sha256(bake.read_bytes()).hexdigest())

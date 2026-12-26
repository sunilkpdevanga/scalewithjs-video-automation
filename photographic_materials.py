"""Verified local CC0 photo-based PBR maps, no online lookup during rendering."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path

ROOT=Path(__file__).resolve().parent/"assets"/"materials"
POLICY="photo-pbr-v1"

@lru_cache(maxsize=1)
def inventory():
    data=json.loads((ROOT/"manifest.json").read_text())
    if set(data)!={"wood","concrete","fabric","asphalt"}:raise ValueError("Missing photographic material families")
    for m in data.values():
        if m["license"]!="CC0-1.0" or set(m["layers"])!={"Color","Displacement","Roughness"}:
            raise ValueError("Invalid photo-material provenance")
        for a in m["layers"].values():
            p=ROOT/a["file"]
            if p.parent!=ROOT or p.stat().st_size!=a["bytes"] or hashlib.sha256(p.read_bytes()).hexdigest()!=a["sha256"]:
                raise ValueError("Photographic material integrity mismatch")
    return data

def material_kind(name):
    n=name.casefold()
    if "asphalt" in n or "road surface" in n:return "asphalt"
    if any(x in n for x in ("wood","oak","walnut","timber")):return "wood"
    if any(x in n for x in ("concrete","plaster","cement")):return "concrete"
    if any(x in n for x in ("fabric","upholstery","cotton","linen","textile","cloth binding","ribbed trim")):return "fabric"
    return None

def apply(material,kind):
    import bpy
    if material.get("photographic_material"):return
    spec=inventory()[kind]
    node=material.node_tree.nodes;link=material.node_tree.links
    shader=node.get("Principled BSDF")
    tex=node.new("ShaderNodeTexCoord")
    scale=node.new("ShaderNodeVectorMath");scale.operation="MULTIPLY"
    scale.inputs[1].default_value={
        "wood":(.83,1.8,1.2),"concrete":(1.6,1.6,1.6),
        "asphalt":(.85,.85,.85),"fabric":(12.,12.,12.)}[kind]
    link.new(tex.outputs["Object"],scale.inputs[0])
    maps={}
    for layer,item in spec["layers"].items():
        im=bpy.data.images.load(str(ROOT/item["file"]),check_existing=True)
        im.colorspace_settings.name="sRGB" if layer=="Color" else "Non-Color"
        t=node.new("ShaderNodeTexImage");t.image=im;t.projection="BOX";t.projection_blend=.24;t.extension="REPEAT"
        link.new(scale.outputs["Vector"],t.inputs["Vector"]);maps[layer]=t
    base=shader.inputs["Base Color"]
    old=base.links[0].from_socket if base.is_linked else None
    blend=node.new("ShaderNodeMixRGB")
    if kind in {"fabric","concrete"}:
        # Retain the original clothing/architecture colour including random
        # theme and rest-space garment segmentation. Introduce photographed
        # local texture contrast instead of replacing it with a fixed colour.
        ramp=node.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position=.10;ramp.color_ramp.elements[0].color=(.61,.61,.61,1)
        ramp.color_ramp.elements[1].position=.90;ramp.color_ramp.elements[1].color=(1,1,1,1)
        link.new(maps["Color"].outputs["Color"],ramp.inputs["Fac"])
        blend.blend_type="MULTIPLY";blend.inputs[0].default_value=.55
        link.new(ramp.outputs["Color"],blend.inputs[2])
    else:
        blend.blend_type="MIX";blend.inputs[0].default_value=.76
        link.new(maps["Color"].outputs["Color"],blend.inputs[2])
    if old:link.new(old,blend.inputs[1])
    else:blend.inputs[1].default_value=base.default_value
    link.new(blend.outputs["Color"],base)
    # Native roughness and bump from the corresponding scan. Existing grout
    # bump and microgeometry stay below the photographic displacement.
    rough=node.new("ShaderNodeMapRange")
    rough.inputs["To Min"].default_value=.35 if kind=="wood" else .52
    rough.inputs["To Max"].default_value=.84 if kind=="wood" else .94
    link.new(maps["Roughness"].outputs["Color"],rough.inputs["Value"]);link.new(rough.outputs["Result"],shader.inputs["Roughness"])
    bump=node.new("ShaderNodeBump");bump.inputs["Strength"].default_value=.43 if kind!="fabric" else .25
    bump.inputs["Distance"].default_value={"wood":.002,"concrete":.004,"asphalt":.008,"fabric":.0006}[kind]
    previous=shader.inputs["Normal"]
    if previous.is_linked:link.new(previous.links[0].from_socket,bump.inputs["Normal"])
    link.new(maps["Displacement"].outputs["Color"],bump.inputs["Height"]);link.new(bump.outputs["Normal"],previous)
    material["photographic_material"]=kind

def refine():
    import bpy
    inventory()
    applied=[]
    for m in bpy.data.materials:
        kind=material_kind(m.name)
        if kind and m.use_nodes and m.node_tree.nodes.get("Principled BSDF"):
            apply(m,kind);applied.append(m.name)
    print("Photo-based PBR materials:",len(applied),flush=True)
    return applied

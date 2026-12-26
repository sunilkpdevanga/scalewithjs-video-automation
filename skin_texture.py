"""CC0 MakeHuman skin albedo on the original hm08 UVs.
Only selected, hash-pinned image bytes are fetched once in the GitHub prepare
job. Render workers use the prepared artifact, never an external service.
"""
import base64
from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import zlib

ROOT=Path(__file__).resolve().parent/"assets"/"human"
POLICY="hm08-uv-skin-v1"

@lru_cache(maxsize=1)
def uv_faces():
    m=json.loads((ROOT/"skin-uv.json").read_text())
    from human_actor import load_asset
    raw=zlib.decompress(base64.b85decode((ROOT/"skin-uv.b85").read_text()))
    if m["license"]!="CC0-1.0" or hashlib.sha256(raw).hexdigest()!=m["sha256"]:
        raise ValueError("Skin UV mapping integrity mismatch")
    if m["mesh_sha256"]!=json.loads((ROOT/"manifest.json").read_text())["sha256"]:
        raise ValueError("Skin UV mapping is for a different rig")
    data=json.loads(raw);meshes=load_asset()["meshes"]
    if set(data)!={"head","hands"}:raise ValueError("Unexpected skin UV parts")
    for part,faces in data.items():
        if len(faces)!=len(meshes[part]["f"]) or len(faces)!=m["faces"][part]:
            raise ValueError("Skin UV face coverage mismatch")
        if any(len(loop)!=len(face) or any(len(uv)!=2 or any(not math.isfinite(x) or not 0<=x<=1 for x in uv)
             for uv in loop) for loop,face in zip(faces,meshes[part]["f"])):
            raise ValueError("Invalid skin UV island")
    return data

def manifest():
    data=json.loads((ROOT/"skin-textures.json").read_text())
    if len(data)!=6 or any(x["license"]!="CC0-1.0" or not x["url"].startswith(
        "https://media.githubusercontent.com/media/nabrahma/CCPS2/7bef1c27585ccad777c4d11dfed0488b5362ba3e/assets/core/textures/skins/")
        or Path(x["file"]).name!=x["file"] or not 1<=x["bytes"]<=1_000_000 for x in data):
        raise ValueError("Invalid human skin manifest")
    return data

def valid(path,item):
    return path.is_file() and path.stat().st_size==item["bytes"] and hashlib.sha256(path.read_bytes()).hexdigest()==item["sha256"]

def setup(directory):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    uv_faces()
    for item in manifest():
        p=directory/item["file"]
        if valid(p,item):continue
        tmp=p.with_suffix(".part")
        try:
            subprocess.run(["curl","--fail","--location","--silent","--show-error",
                "--connect-timeout","10","--max-time","35","--retry","2","--max-filesize","1000000",
                "--output",str(tmp),item["url"]],check=True,timeout=115)
            if not valid(tmp,item):raise ValueError("Pinned human texture digest mismatch: "+p.name)
            # Validate image data before Blender tries to decode it.
            from PIL import Image
            with Image.open(tmp) as image:
                pixels=image.width*image.height
                if image.format!="JPEG" or not 512*512<=pixels<=4096*4096:
                    raise ValueError("Invalid human skin photo")
                image.verify()
            tmp.replace(p)
            print("Verified CC0 skin:",p.name,flush=True)
        finally:tmp.unlink(missing_ok=True)

def select(eid,directory):
    items=manifest();item=items[int.from_bytes(hashlib.sha256((eid+"-skin").encode()).digest()[:4],"big")%len(items)]
    p=Path(directory)/item["file"]
    if valid(p,item):return p
    if os.environ.get("SCALEWORLD_REQUIRE_PHOTO_SKIN")=="1":
        raise ValueError("Verified human skin not prepared: "+item["file"])
    return None # offline diagnostic only, not a production photo claim

def assign_uv(mesh,part):
    faces=uv_faces()[part]
    layer=mesh.uv_layers.new(name="hm08_skin")
    if len(mesh.polygons)!=len(faces):raise ValueError("Skin UVs differ from actual mesh")
    for face,uv in zip(mesh.polygons,faces):
        for index,coord in zip(face.loop_indices,uv):
            layer.data[index].uv=coord

def apply(material,eid):
    import bpy
    path=select(eid,os.getenv("SCALEWORLD_SKIN_DIR",str(Path.cwd()/"output"/"skin-textures")))
    if path is None:return False
    im=bpy.data.images.load(str(path),check_existing=True);im.colorspace_settings.name="sRGB"
    n=material.node_tree.nodes;l=material.node_tree.links;s=n.get("Principled BSDF")
    uv=n.new("ShaderNodeUVMap");uv.uv_map="hm08_skin"
    texture=n.new("ShaderNodeTexImage");texture.image=im;texture.extension="EXTEND"
    l.new(uv.outputs["UV"],texture.inputs["Vector"]);l.new(texture.outputs["Color"],s.inputs["Base Color"])
    # Use image for color only: don't mislabel albedo as a measured normal map.
    # Previous skin pore bumps and subsurface remain physically shaded.
    material["skin_texture_policy"]=POLICY
    material["skin_texture_name"]=path.name
    print("Applied verified UV skin:",eid,path.name,flush=True)
    return True

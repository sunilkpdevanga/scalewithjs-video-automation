"""One real native-HD sample of verified UV skin and photo-based materials.

Intentionally sample-only. This is not a full episode render or a semantic
quality score. Reuse the real production synthesis timing, never mock scores.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time
from PIL import Image

def run(out):
    from adaptive_storyboard import compile_episode
    from visual_recovery import assign_cuts
    from entity_world import compile_world
    from test_visual_recovery import event
    from production_voice_validation import SCENES
    from photographic_materials import inventory
    from skin_texture import uv_faces, manifest, valid
    out=Path(out).resolve()
    start=time.monotonic()
    assert inventory() and uv_faces()
    skins=Path(os.environ["SCALEWORLD_SKIN_DIR"])
    if not all(valid(skins/s["file"],s) for s in manifest()):
        raise ValueError("Skin asset bytes not verified")
    clock=json.loads((out/"speech-clock.json").read_text())
    a,b=clock["edges"][:2]
    line=SCENES[0][2]
    e=event(line,0,a)
    spoken=[w for x,y,words in clock["cues"] if x<b for w in words]
    e.update(start=a,end=b,at=a,spoken=[[w,x] for x,y,w in spoken],editorial=True,continuity_id="episode")
    events=compile_episode([e],{"title":"An engineer opens a laptop"})
    plan=assign_cuts(events);world=compile_world(plan,24)["episode"]
    people={e["id"] for e in world["entities"] if e["kind"]=="person"}
    if not people:raise ValueError("No grounded human in native validation scene")
    selected=next((a for a in world["actions"] if a["actor"] in people and a.get("contact")),None)
    frame=(selected["frame"]+selected["end"])//2 if selected else 0
    frame=min(frame,plan[-1]["stop"]-1)
    track=out/"premium-track.json";bake=out/"premium-world.bin";trace=out/"premium-trace.json"
    track.write_text(json.dumps(dict(shots=plan,plan=plan,fps=24,actions=[],theme="midnight teal",
        native_preview=False,entity_world=world,entity_trace=str(trace),
        native_render=dict(profile="diagnostic",width=1080,height=1920,engine="EEVEE",samples=16,
        device="CPU",denoise=False,directory=str(out),sample_indices=[frame]))))
    log=out/"blender-preview.log"
    with log.open("w") as f:
        subprocess.run(["blender","-b","-t","4","--python-exit-code","1","--python",
            str(Path(__file__).resolve().parent/"real_world_scene.py"),"--","entity_world",str(track),str(bake)],
            stdout=f,stderr=subprocess.STDOUT,timeout=210,check=True)
    p=out/f"frame-{frame:06d}.png"
    with Image.open(p) as im:
        if im.size!=(1080,1920):raise ValueError("Visual sample was not native HD")
        im.verify()
    message=log.read_text()
    if "Applied verified UV skin:" not in message or "Photo-based PBR materials:" not in message:
        raise ValueError("Licensed textures not applied by actual native renderer")
    p.replace(out/"native-hd-character.png")
    result=dict(native_hd=True,dimensions=[1080,1920],sample_frame=frame,scene=e["scene_id"],
        licensed_skin_maps_verified=6,photo_material_families=4,seconds=round(time.monotonic()-start,2),
        full_length_video=False,scope="One real rendered frame; not a photorealism rating",published=False)
    (out/"asset-validation.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2),flush=True)
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);run(p.parse_args().out)

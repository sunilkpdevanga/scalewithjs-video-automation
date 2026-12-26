"""No-publish native sample for a model-designed custom component.

The fixture supplies the same validated declarative recipe accepted from the
local storyboard model. No inference or publication service is called.
"""
import argparse,json,math,subprocess,time
from pathlib import Path
from PIL import Image,ImageStat
from adaptive_storyboard import compile_episode
from entity_world import compile_world
from visual_recovery import assign_cuts
from test_adaptive_storyboard import sample
from test_custom_motion import recipe
from world_plates import verify_motion

def run(out):
    out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False)
    start=time.monotonic()
    def infer(prompt,seed,schema):
        if "entities" in schema["properties"]:return {"entities":[{"name":"sensor case","role":"custom"}]}
        return recipe()
    plan=assign_cuts(compile_episode(sample(["The sensor case opens","The sensor case closes"]),{},infer))
    world=compile_world(plan,24)["episode"];a,b=world["actions"]
    selected=sorted({a["frame"]-1,a["end"],b["end"],plan[-1]["stop"]-1})
    track=out/"track.json";trace=out/"trace.json";bake=out/"world.bin"
    track.write_text(json.dumps(dict(shots=plan,plan=plan,fps=24,actions=[],theme="warm copper",entity_world=world,
        entity_trace=str(trace),native_render=dict(profile="hosted",width=360,height=640,engine="CYCLES",device="CPU",
        samples=8,denoise=False,directory=str(out),sample_indices=selected)),indent=2))
    with (out/"blender.log").open("w") as log:
        subprocess.run(["blender","-b","-t","2","--python-exit-code","1","--python",
            str(Path(__file__).resolve().parent/"real_world_scene.py"),"--","entity_world",str(track),str(bake)],
            stdout=log,stderr=subprocess.STDOUT,check=True,timeout=360)
    verify_motion(bake,plan,entity_world=True);bake.unlink()
    frames=sorted(out.glob("frame-*.png"))
    if [int(p.stem.split("-")[-1]) for p in frames]!=selected:raise ValueError("Missing native samples")
    for p in frames:
        with Image.open(p) as im:
            if ImageStat.Stat(im.convert("L")).stddev[0]<4:raise ValueError("Blank rendering")
    rows=json.loads(trace.read_text())
    def part(f,number):
        return next(x for r in rows if r["frame"]==f for x in r["transforms"] if x["name"].endswith("designed component "+str(number)))["world_translation"]
    shift=math.dist(part(a["frame"]-1,3),part(a["end"],3))
    stationary=math.dist(part(a["frame"]-1,0),part(a["end"],0))
    restored=math.dist(part(a["frame"]-1,3),part(b["end"],3))
    if shift<.02 or stationary>.001 or restored>.001:raise ValueError("Custom slide channel did not physically move and restore")
    report=dict(native_frames=len(frames),component_travel_m=round(shift,5),base_drift_m=round(stationary,5),
        closing_error_m=round(restored,5),seconds=round(time.monotonic()-start,2),published=False,
        source="validated deterministic fixture, not live model output")
    (out/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);run(p.parse_args().out)

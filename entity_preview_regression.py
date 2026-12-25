"""Offline representative native-frame proof for all 100 generated scripts.
Not a full render, narration timing or semantic certification.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
from PIL import Image, ImageStat
from entity_world import compile_world
from regression_100 import SCRIPT_COUNT, build_case, full_events
from world_plates import motion_plan,verify_motion


def proof(index,root):
    case=build_case(index)
    plan=list(motion_plan(list(full_events([case]))[:1],4))
    worlds=compile_world(plan,4)
    scope=case["event"]["continuity_id"]
    # If the first sentence uses specialized UI, use its actual native renderer.
    shot=next((s for s in plan if s.get("entity_ids")),plan[0])
    folder=root/f"case-{index:03}"
    folder.mkdir(exist_ok=True)
    track=folder/"track.json"
    world=worlds.get(scope) if shot.get("entity_ids") else None
    prop="entity_world" if world else shot["subject"]
    track.write_text(json.dumps(dict(shots=[shot],fps=4,plan=plan,actions=shot.get("actions",[]),
                                     entity_world=world,native_preview="midpoint")))
    with (folder/"blender.log").open("w") as log:
        subprocess.run(["blender","-b","-t","1","--python-exit-code","1","--python",
                         str(Path(__file__).with_name("real_world_scene.py")),"--",prop,
                         str(track),str(folder/"world.bin")],stdout=log,stderr=subprocess.STDOUT,
                         check=True,timeout=120)
    verify_motion(folder/"world.bin",[shot],entity_world=bool(world))
    frame=folder/("preview-%06d.png"%((shot["first"]+shot["stop"]-1)//2))
    with Image.open(frame) as image:
        image.load()
        spread=max(ImageStat.Stat(image.convert("RGB")).stddev)
        if image.size!=(180,320) or spread<5: raise ValueError("Blank or damaged frame")
    return dict(index=index,script=case["episode"]["title"],renderer=prop,frame=str(frame),
                pixel_stddev=spread,passed=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--workers",type=int,default=4)
    p.add_argument("--count",type=int,default=SCRIPT_COUNT)
    a=p.parse_args(); a.out=a.out.resolve(); a.out.mkdir(parents=True,exist_ok=True)
    def safe(i):
        try: return proof(i,a.out)
        except Exception as exc: return dict(index=i,passed=False,error=str(exc))
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        results=[]
        for r in pool.map(safe,range(a.count)):
            results.append(r)
            if len(results)%10==0: print("Native proofs:",len(results),flush=True)
    output=dict(mode="representative-native-pixel-proof",semantic_evaluation=False,
                full_script_render=False,passed=sum(r["passed"] for r in results),cases=results)
    (a.out/"report.json").write_text(json.dumps(output,indent=2))
    print(output["passed"],"native pixel proofs passed")
    if output["passed"]!=a.count: raise SystemExit(1)


if __name__=="__main__":
    main()

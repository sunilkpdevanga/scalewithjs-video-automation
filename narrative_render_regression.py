"""No-publish native location, interaction and travel regression.

Renders actual CPU Blender samples in two original narration domains.
Uses synthetic word timestamps for structural/render verification, not a
CLIP or production audio verification. No external model or assets.
"""
import argparse
import json
import math
from pathlib import Path
import subprocess,time
from PIL import Image,ImageStat
from adaptive_storyboard import compile_episode
from visual_recovery import assign_cuts
from entity_world import compile_world
from world_plates import verify_motion
from test_adaptive_storyboard import sample
from narrative_world import contact_point,position

CASES={
    "contact":["A developer carefully taps the phone","The phone opens the dashboard"],
    "road":["The vehicle drives along the road","The vehicle brakes"],
    "installation":["The engineer installs the chip","The chip processes data"],
}
def run(out,width=360,samples=12,cases=None,full=False):
    out=Path(out).resolve();out.mkdir(exist_ok=False,parents=True)
    start=time.monotonic();results={}
    for key in cases or CASES:
        root=out/key;root.mkdir()
        events=compile_episode(sample(CASES[key]),{})
        plan=assign_cuts(events);world=compile_world(plan,24)["episode"]
        action=world["actions"][0];stop=plan[-1]["stop"]
        # Actual motion, not a still-image slideshow. For the default
        # regression render representative native frames and inspect poses.
        sample_indices=list(range(stop)) if full else sorted(set([0,max(0,action["frame"]-1),
              min(stop-1,action["frame"]+3),min(stop-1,(action["frame"]+action["end"])//2),min(stop-1,action["end"]),stop-1]))
        config=dict(profile="hosted",width=width,height=width*16//9,engine="CYCLES",samples=samples,device="CPU",denoise=False)
        track=root/"track.json";bake=root/"world.bin";trace=root/"trace.json"
        track.write_text(json.dumps(dict(shots=plan,plan=plan,fps=24,actions=[],theme="midnight teal",
            native_preview=False,entity_world=world,entity_trace=str(trace),
            native_render=dict(config,directory=str(root),sample_indices=sample_indices)),indent=2))
        started=time.monotonic()
        with (root/"blender.log").open("w") as log:
            subprocess.run(["blender","-b","-t","2","--python-exit-code","1","--python",
                str(Path(__file__).resolve().parent/"real_world_scene.py"),"--","entity_world",str(track),str(bake)],
                stdout=log,stderr=subprocess.STDOUT,check=True,timeout=480)
        verify_motion(bake,plan,entity_world=True)
        frames=sorted(root.glob("frame-*.png"))
        if [int(f.stem.split("-")[-1]) for f in frames]!=sample_indices:raise ValueError("Missing actual native samples")
        contrast=[]
        for f in frames:
            with Image.open(f) as im:
                if im.size!=(config["width"],config["height"]):raise ValueError("Bad native size")
                contrast.append(ImageStat.Stat(im.convert("L")).stddev[0])
        if min(contrast)<4:raise ValueError("Blank or near-uniform actual render")
        rows=json.loads(trace.read_text());target=next(e for e in world["entities"] if e["id"]==action["target"])
        evidence=dict(frames=len(frames),seconds=round(time.monotonic()-started,2),layout=world["story_set"]["kind"],
                      source_size=[config["width"],config["height"]],min_contrast=round(min(contrast),2),scope="native pixels and action transforms; no semantic model scores")
        if key=="road":
            prior=next(r for r in rows if r["action_id"]==action["id"] and r["frame"]==action["frame"]-1)
            later=next(r for r in rows if r["action_id"]==action["id"] and r["frame"]==action["end"])
            def body(row):return next(o for o in row["transforms"] if o["name"].startswith(target["id"]+" stamped vehicle shell"))
            move=math.dist(body(prior)["world_translation"],body(later)["world_translation"])
            if move<1.0:raise ValueError("Chassis did not move along the road")
            # Check actual evaluated wheel matrix, not just the moving root.
            def hub(row):return next(o for o in row["transforms"] if "wheel spoke" in o["name"])
            before,after=hub(prior),hub(later)
            angle_change=max(abs(a-b) for a,b in zip(before["world_matrix"][:9],after["world_matrix"][:9]))
            if angle_change<.05:raise ValueError("No actual wheel rotation")
            evidence.update(chassis_travel_m=round(move,3),wheel_matrix_change=round(angle_change,4))
        if key=="contact":
            mid=next(r for r in rows if r["action_id"]==action["id"] and r["frame"]==(action["frame"]+action["end"])//2)
            joints=mid["human_joints"][0]["joints"]
            goal=contact_point(world,target,mid["frame"],action["kind"])
            evidence["wrist_to_control_m"]=round(min(math.dist(joints[j],goal) for j in ("l-hand","r-hand")),4)
        if key=="installation":
            before=next(r for r in rows if r["action_id"]==action["id"] and r["frame"]==action["frame"]-1)
            onset=next(r for r in rows if r["action_id"]==action["id"] and r["frame"]==action["frame"])
            end=next(r for r in rows if r["action_id"]==action["id"] and r["frame"]==action["end"])
            def component(row):
                return next(o for o in row["transforms"] if o["entity"]==target["id"] and "printed circuit substrate" in o["name"])
            c0,c1,c2=map(component,(before,onset,end))
            if c0["visible"] or not c1["visible"] or not c2["visible"]:
                raise ValueError("Installation visibility did not follow the spoken clock")
            lift=c1["world_translation"][2]-c2["world_translation"][2]
            if lift<.35:raise ValueError("The physical component did not settle")
            evidence.update(installation_visible_at_frame=action["frame"],settled_displacement_m=round(lift,3))
        results[key]=evidence
        (root/"result.json").write_text(json.dumps(evidence,indent=2));print(key,json.dumps(evidence),flush=True)
        if full:
            subprocess.run(["ffmpeg","-y","-v","error","-framerate","24","-i",str(root/"frame-%06d.png"),
                "-c:v","libx264","-preset","fast","-crf","17","-pix_fmt","yuv420p",str(root/"demo.mp4")],check=True)
        bake.unlink()
    result=dict(cases=results,total_seconds=round(time.monotonic()-start,2),publication=False)
    (out/"result.json").write_text(json.dumps(result,indent=2));print(json.dumps(result),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--width",type=int,choices=[180,360,540,720],default=360)
    p.add_argument("--samples",type=int,choices=[4,8,12,16,24,32],default=12)
    p.add_argument("--case",choices=sorted(CASES),action="append")
    p.add_argument("--full",action="store_true",help="All 24fps native frames, higher CPU time")
    a=p.parse_args();run(a.out,a.width,a.samples,a.case,a.full)

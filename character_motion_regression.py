"""No-publish, actual native CPU render of a continuous character story.

Synthetic timing fixture, not a finished narration/audio quality assessment.
The measured pose/mesh evidence is taken from evaluated Blender armatures.
"""
from pathlib import Path
import argparse,json,math,subprocess,time
from PIL import Image,ImageStat
from test_narrative_world import episode
from world_plates import verify_motion
from narrative_world import contact_point

LINES=("The engineer walks to the phone","The engineer lifts the phone",
       "The engineer places the phone on the desk")
def run(out,width=360,samples=12,engine="CYCLES",full=False):
    out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False)
    started=time.monotonic()
    _,plan,world=episode(*LINES)
    actions={a["kind"]:a for a in world["actions"] if a["kind"] in {"walk","lift","place"}}
    walk,lift,place=(actions[k] for k in ("walk","lift","place"))
    stop=plan[-1]["stop"]
    frames=list(range(stop)) if full else sorted({0,walk["frame"],walk["frame"]+8,walk["frame"]+16,
          walk["frame"]+24,walk["end"],lift["frame"]+9,lift["frame"]+18,lift["end"],
          place["frame"]+9,place["end"],stop-1})
    config=dict(profile="hosted",width=width,height=width*16//9,engine=engine,samples=samples,device="CPU",denoise=False)
    track=out/"track.json";bake=out/"world.bin";trace=out/"trace.json"
    track.write_text(json.dumps(dict(shots=plan,plan=plan,fps=24,actions=[],theme="midnight teal",
        native_preview=False,entity_world=world,entity_trace=str(trace),
        native_render=dict(config,directory=str(out),sample_indices=frames)),indent=2))
    with (out/"blender.log").open("w") as log:
        subprocess.run(["blender","-b","-t","2","--python-exit-code","1","--python",
            str(Path(__file__).resolve().parent/"real_world_scene.py"),"--","entity_world",str(track),str(bake)],
            stdout=log,stderr=subprocess.STDOUT,timeout=900,check=True)
    verify_motion(bake,plan,entity_world=True);bake.unlink()
    actual=sorted(out.glob("frame-*.png"))
    if [int(p.stem.split("-")[-1]) for p in actual]!=frames:raise ValueError("Missing native frames")
    contrast=[]
    for p in actual:
        with Image.open(p) as im:
            if im.size!=(width,width*16//9):raise ValueError("Incorrect native dimensions")
            contrast.append(ImageStat.Stat(im.convert("L")).stddev[0])
    if min(contrast)<4:raise ValueError("Blank native render")
    rows=json.loads(trace.read_text())
    def samples_for(a):return {r["frame"]:r for r in rows if r["action_id"]==a["id"]}
    def human(row):return next(h for h in row["human_joints"] if h["entity"]==walk["actor"])
    s=samples_for(walk);mid=(walk["frame"]+walk["end"])//2
    s0=human(s[walk["frame"]]);s1=human(s[mid]);s2=human(s[walk["end"]])
    # First foot swings; second stays on the same world-space point. Verify
    # actual IK output instead of just inspecting the planned root.
    drift=max(math.dist(s0["joints"]["r-foot"],human(row)["joints"]["r-foot"])
              for f,row in s.items() if walk["frame"]<=f<=mid)
    drift2=max(math.dist(s1["joints"]["l-foot"],human(row)["joints"]["l-foot"])
              for f,row in s.items() if mid<=f<=walk["end"])
    travel=math.dist(s0["joints"]["r-foot"],s2["joints"]["r-foot"])
    if travel<.30 or max(drift,drift2)>.035:raise ValueError(f"Unconvincing stance: {travel=} {drift=} {drift2=}")
    d=samples_for(lift);p=samples_for(place)
    def obj(row):return next(o for o in row["transforms"] if o["name"].startswith(lift["target"]+" machined chassis"))
    before=obj(d[lift["frame"]-1])["world_translation"]
    raised=obj(d[lift["end"]])["world_translation"]
    released=obj(p[place["end"]])["world_translation"]
    rise=raised[2]-before[2]
    if rise<.20 or math.dist(before,released)>.035:raise ValueError("Asset did not persist through grasp and release")
    device=next(e for e in world["entities"] if e["id"]==lift["target"])
    held=human(d[lift["end"]])
    goal=contact_point(world,device,lift["end"],"hold")
    tip=min(math.dist(held["tips"][side],goal) for side in ("l-hand","r-hand"))
    if tip>.10:raise ValueError(f"Held object is too distant from hand: {tip:.3f}m")
    if full:
        subprocess.run(["ffmpeg","-y","-v","error","-framerate","24","-i",str(out/"frame-%06d.png"),
                        "-c:v","libx264","-preset","fast","-crf","17","-pix_fmt","yuv420p",str(out/"demo.mp4")],check=True)
    report=dict(frames=len(actual),frame_size=[width,width*16//9],renderer=engine,
                foot_travel_m=round(travel,4),stance_drift_m=round(max(drift,drift2),4),
                lift_m=round(rise,4),release_error_m=round(math.dist(before,released),4),
                held_hand_tip_error_m=round(tip,4),minimum_luma_stddev=round(min(contrast),2),
                seconds=round(time.monotonic()-started,2),published=False,word_timing="synthetic")
    (out/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
    return report
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",required=True,type=Path)
    p.add_argument("--width",type=int,choices=[180,360,540,720],default=360)
    p.add_argument("--samples",type=int,default=12);p.add_argument("--engine",choices=["CYCLES","EEVEE"],default="CYCLES")
    p.add_argument("--full",action="store_true")
    a=p.parse_args();run(a.out,a.width,a.samples,a.engine,a.full)

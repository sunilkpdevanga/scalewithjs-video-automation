"""Nonpublishing native incident replay. --semantic adds the real CLIP gate."""
import argparse
import json
import time
from pathlib import Path
from PIL import Image, ImageStat
from test_visual_recovery import event, row
from visual_recovery import repair_plan, assign_cuts, preflight
from world_plates import _render_groups
from adaptive_storyboard import compile_episode

def incident():
    events=[event("data getting stuck lost or corrupted",0,0),
            event("implement network isolation to ensure",1,4),
            event("implement the chosen network isolation",2,8),
            event("the database sends a record to the server",3,12)]
    for i,e in enumerate(events[:3]):
        name,kind=("data","semantic_layer") if i==0 else ("network isolation","semantic_signal")
        j=next(j for j,(w,t) in enumerate(e["spoken"]) if w==name.split()[0])
        e.update(shot="real_world",prop="adaptive",adaptive=True,native_primary=name,native_label=name,
                 adaptive_entities=[dict(id=name,name=name,kind=kind,anchor=name,at=e["spoken"][j][1],index=j)],
                 adaptive_actions=[],adaptive_environment="network lab",native_camera="detail")
    # The fourth scene deliberately drops the relationship. Recovery must
    # restore the previously missing native endpoint and spoken action.
    last=compile_episode([events[3]],{})[0]
    last["adaptive_entities"]=last["adaptive_entities"][:1]
    last["native_primary"]=last["adaptive_entities"][0]["id"]
    last["adaptive_actions"]=[]
    events[3]=last
    return events

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--semantic",action="store_true")
    args=p.parse_args()
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    start=time.monotonic()
    original=incident()
    corrected,changes=repair_plan(original,[row(e) for e in original],1,native_first=True,pre_render=True)
    (out/"original-plan.json").write_text(json.dumps(original,indent=2))
    (out/"corrected-plan.json").write_text(json.dumps(corrected,indent=2))
    (out/"correction.json").write_text(json.dumps(changes,indent=2))
    plan=assign_cuts(corrected)
    from entity_world import compile_world
    worlds=compile_world(plan,24)
    (out/"worlds.json").write_text(json.dumps(worlds,indent=2))
    # No classifier or fabricated semantic score is used in the pixel-only
    # local proof. The hosted semantic run uses precisely the production gate.
    if args.semantic:
        state=dict(events=corrected,records={},cinematic_policy="adaptive-world-v2")
        preflight(out,state,seconds=240)
        gallery=out/"semantic-previews"
        comparisons=json.loads((out/"semantic-preview.json").read_text())
    else:
        gallery=out/"native-frames";gallery.mkdir(exist_ok=True)
        _render_groups(plan,gallery,Path(__file__).resolve().parent,gallery/"world",24,{},None,True,
                       deadline=time.monotonic()+240)
        comparisons=None
    frames=[]
    for f in sorted(gallery.rglob("*.png")):
        with Image.open(f) as im:
            spread=max(ImageStat.Stat(im.convert("RGB")).stddev)
            if spread<5:raise ValueError("Blank native frame "+f.name)
            frames.append(dict(file=str(f.relative_to(out)),size=im.size,pixel_stddev=spread))
    if not frames:raise ValueError("No actual Blender previews")
    result=dict(native_frames=len(frames),frames=frames,corrected_scenes=len(changes),
                semantic_verified=args.semantic,comparisons=len(comparisons) if comparisons is not None else None,
                synthetic_timestamps=True,full_video=False,published=False,
                elapsed_seconds=round(time.monotonic()-start,2))
    (out/"result.json").write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!="frames"}),flush=True)

if __name__=="__main__":main()

"""Private narrated CPU-native preview; optional GPU mode for other deployments."""
import argparse
import json
from pathlib import Path
import subprocess
from director import tokens
from regression_full import timed_events
from render import sentences
from world_plates import motion_plan, render_world_clip
from video_ai import decorate,Budget

DEMO=("Imagine a modern data center with rows of powerful server racks and intricate cooling equipment.",
      "A smartphone sends a request to the server, then the server records the data.",
      "Inside a microprocessor, incredibly small electronic components form an intricate circuit.")


def plan_only(lines):
    cues=[]
    offset=0.
    for text in lines:
        words=tokens(text)
        duration=max(1.5,len(words)*.27)
        cues.append((offset,offset+duration,[(offset+i*.27,offset+i*.27+.16,w) for i,w in enumerate(words)]))
        offset+=duration
    return cues,offset


def preview(out,lines,subject="server rack",*,dry_run=False,visual_backend="native",ai=False):
    out=out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    if dry_run:
        cues,duration=plan_only(lines)
        edges=[0,duration]
    else:
        from render import narrate
        edges,cues=narrate(out,[(None,None,s) for s in lines],short=False,whole_sentences=True)
        duration=edges[-1]
    events=timed_events({"index":0,"subject":subject},cues,duration)
    grounded=[]
    if ai and not dry_run:
        from context_storyboard import apply
        from episode_generator import model_json
        from cinematic_storyboard import spoken_context
        grounded=[event for event in events if list(spoken_context(event["spoken"],all_families=True))]
        apply(grounded,model_json)
        # Free the hosted runner's memory before Blender/CLIP take over.
        subprocess.run(["ollama","stop","qwen2.5:3b"],check=False,timeout=60)
    plan=list(motion_plan(events,24))
    routes=decorate(plan,24) if visual_backend=="hybrid" else [
        dict(first=s["first"],stop=s["stop"],subject=s["subject"],backend="native") for s in plan]
    for e in events:
        e.update(label="",detail="",color="FFE363",cuts=[s for s in plan if e["start"]<=s["first"]/24<e["end"]])
    report=dict(synthetic_timing=dry_run,script=list(lines),routes=routes,events=events,
                visual_backend=visual_backend,ai_storyboards=sum(bool(e.get("context_plan")) for e in grounded),
                ai_grounded_events=len(grounded),
                generated_seconds=sum(r.get("duration",0) for r in routes),
                generated_jobs=sum(r["backend"]=="wan" for r in routes))
    (out/"preview-plan.json").write_text(json.dumps(report,indent=2))
    print(f"Render plan: {len(routes)} shots, {report['ai_storyboards']}/{len(grounded)} AI-grounded events")
    if visual_backend=="hybrid":
        print(f"{report['generated_jobs']} Wan jobs, {report['generated_seconds']} GPU generation seconds")
    if dry_run: return
    if visual_backend=="hybrid": Budget.configured().check(routes)
    from subject_media import prepare
    records=prepare(plan,out/"world-plates")
    render_world_clip(out,events,records=records,visual_backend=visual_backend)
    from master import graphics
    graphics(out,edges,cues,events)
    # Using a relative filter filename avoids escaping arbitrary user-supplied paths.
    subprocess.run(["ffmpeg","-v","error","-y","-i","real-world.mp4","-i","voice.wav",
        "-vf","ass=master.ass","-c:v","libx264","-preset","fast","-crf","16",
        "-c:a","aac","-shortest","premium-preview.mp4"],cwd=out,check=True)
    from rendered_semantics import audit
    review=audit(out/"premium-preview.mp4",plan,24,out/"semantic-preview-master.json",absolute_frames=True)
    flagged=sum(row["review_required"] for row in review if row.get("phase")!="before")
    report.update(semantic_samples=len(review),semantic_review_required=flagged,
                  human_review_required=True)
    (out/"preview-plan.json").write_text(json.dumps(report,indent=2))
    if ai and len(grounded)!=report["ai_storyboards"]:
        raise ValueError("Preview narrative contains AI storyboard fallbacks; inspect retained evidence")
    if flagged:
        raise ValueError("Preview needs semantic review; inspect retained video and frame report")
    print("Private preview ready for human quality review; not production-certified.")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--script",type=Path,help="Optional plain-text technology narration")
    p.add_argument("--subject",default="server rack")
    p.add_argument("--plan-only",action="store_true",help="Synthetic clock, no narration or render")
    p.add_argument("--visual-backend",choices=["native","hybrid"],default="native")
    p.add_argument("--ai-storyboard",action="store_true")
    a=p.parse_args()
    lines=list(sentences(a.script.read_text())) if a.script else DEMO
    if not lines or len(lines)>30: p.error("Supply 1–30 technology narration sentences")
    preview(a.out,lines,a.subject,dry_run=a.plan_only,visual_backend=a.visual_backend,ai=a.ai_storyboard)


if __name__=="__main__":
    main()

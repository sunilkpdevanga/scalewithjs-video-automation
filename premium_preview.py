"""Private, narrated hybrid preview. No YouTube, paid API or music."""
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


def preview(out,lines,subject="server rack",*,dry_run=False):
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
    plan=list(motion_plan(events,24))
    routes=decorate(plan,24)
    for e in events:
        e.update(label="",detail="",color="FFE363",cuts=[s for s in plan if e["start"]<=s["first"]/24<e["end"]])
    report=dict(synthetic_timing=dry_run,script=list(lines),routes=routes,events=events,
                generated_seconds=sum(r.get("duration",0) for r in routes),
                generated_jobs=sum(r["backend"]=="wan" for r in routes))
    (out/"preview-plan.json").write_text(json.dumps(report,indent=2))
    print(f"{report['generated_jobs']} Wan jobs, {report['generated_seconds']} GPU generation seconds")
    if dry_run: return
    Budget.configured().check(routes)
    from subject_media import prepare
    records=prepare(plan,out/"world-plates")
    render_world_clip(out,events,records=records,visual_backend="hybrid")
    from master import graphics
    graphics(out,edges,cues,events)
    # Using a relative filter filename avoids escaping arbitrary user-supplied paths.
    subprocess.run(["ffmpeg","-v","error","-y","-i","real-world.mp4","-i","voice.wav",
        "-vf","ass=master.ass","-c:v","libx264","-preset","fast","-crf","16",
        "-c:a","aac","-shortest","premium-preview.mp4"],cwd=out,check=True)
    from rendered_semantics import audit
    review=audit(out/"premium-preview.mp4",plan,24,out/"semantic-preview-master.json",absolute_frames=True)
    if any(row["review_required"] and row.get("visual_backend")=="wan" for row in review):
        raise ValueError("Generated visual failed assembled preview semantic review")
    print("Private preview ready for human quality review; not production-certified.")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--script",type=Path,help="Optional plain-text technology narration")
    p.add_argument("--subject",default="server rack")
    p.add_argument("--plan-only",action="store_true",help="Synthetic clock, no narration or render")
    a=p.parse_args()
    lines=list(sentences(a.script.read_text())) if a.script else DEMO
    if not lines or len(lines)>30: p.error("Supply 1–30 technology narration sentences")
    preview(a.out,lines,a.subject,dry_run=a.plan_only)


if __name__=="__main__":
    main()

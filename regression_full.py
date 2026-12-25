"""Resumable full-script Blender regression, never publishes any video.

Run shards on render machines; merge reports only after every actual video,
word clock, native-render manifest and semantic audit has been produced.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback

from regression_100 import build_case, SCRIPT_COUNT, FPS
from world_plates import motion_plan, render_world_clip, native_settings
from tech_scenes import SETS
from director import tokens


def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda:src.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()


def timed_events(case, cues, duration):
    """Retain the original Kokoro word timestamps through every sentence."""
    events=[]
    active=case["subject"]
    for i,(start,end,words) in enumerate(cues):
        spoken=[[w,a] for a,b,phrase in words for w in tokens(phrase)]
        text=" "+" ".join(w for w,_ in spoken)+" "
        terms=sorted((term for term in SETS if " "+term+" " in text),key=lambda t:-len(t))
        active=terms[0] if terms else active
        events.append(dict(shot="real_world",prop="media:"+active,subjects=list(dict.fromkeys(terms+[active])),
            start=0 if i==0 else start,end=cues[i+1][0] if i+1<len(cues) else duration,
            at=start,spoken=spoken,continuity_id=f"regression-{case['index']:03}"))
    if not events or any(not e["spoken"] for e in events):
        raise ValueError("Missing aligned narration")
    return events


def atomic_json(path, data):
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(data,indent=2))
    temp.replace(path)


def run_case(index, root, *, ai=False, visual_backend="native"):
    from render import narrate
    case=build_case(index)
    folder=root/f"case-{index:03}"
    folder.mkdir(parents=True,exist_ok=True)
    result=folder/"result.json"
    profile=native_settings()
    commit=os.environ.get("GITHUB_SHA") or subprocess.check_output(
        ["git","rev-parse","HEAD"],text=True).strip()
    key=dict(index=index,script_sha256=hashlib.sha256(case["script"].encode()).hexdigest(),
             commit=commit,profile=profile,ai_requested=ai,visual_backend=visual_backend)
    if result.exists():
        old=json.loads(result.read_text())
        if old.get("key")==key and old.get("status")=="pass" and all(
                (folder/name).is_file() and digest(folder/name)==sha for name,sha in old["files"].items()):
            return old
    # A crashed or rejected run may leave partial native frames. Clear only
    # this harness-owned render directory before attempting this case again.
    render_dir=folder/"world-plates"
    if render_dir.exists():
        import shutil
        if visual_backend=="hybrid" and (render_dir/"generated").is_dir():
            # Retain content-addressed GPU results across failed reviews/restarts.
            for item in render_dir.iterdir():
                if item.name=="generated": continue
                if item.is_dir(): shutil.rmtree(item)
                else: item.unlink()
        else:
            shutil.rmtree(render_dir)
    try:
        edges,cues=narrate(folder,case["episode"]["scenes"],short=False,whole_sentences=True)
        events=timed_events(case,cues,edges[-1])
        if ai:
            from context_storyboard import apply
            from episode_generator import model_json
            from cinematic_storyboard import spoken_context
            grounded=[event for event in events if list(spoken_context(event["spoken"],all_families=True))]
            # Generic connective narration may have no concrete new scene.
            # Preserve the previous world instead of forcing ungrounded model evidence.
            if not grounded:
                raise ValueError("No grounded context for AI storyboard")
            apply(grounded,model_json)
            if any(not event.get("context_plan") for event in grounded):
                raise ValueError("AI storyboard fallback on grounded narration")
            if profile.get("profile")=="hosted":
                subprocess.run(["ollama","stop","qwen2.5:3b"],check=False,timeout=60)
        plan=list(motion_plan(events,FPS))
        if visual_backend=="hybrid":
            from video_ai import decorate, Budget
            Budget.configured().check(decorate(plan,FPS))
        atomic_json(folder/"script.json",dict(script=case["script"],events=events,cues=cues))
        render_world_clip(folder,events,FPS,records={},visual_backend=visual_backend)
        video=folder/"real-world.mp4"
        # Real, synchronized voice accompanies the full rendered clip; no external music.
        subprocess.run(["ffmpeg","-v","error","-y","-i",video,"-i",folder/"voice.wav",
                        "-c:v","copy","-c:a","aac","-shortest",folder/"narrated.mp4"],check=True)
        semantic=folder/"world-plates"/"semantic-audit.json"
        rows=json.loads(semantic.read_text())
        checked=[r for r in rows if r.get("phase")!="before"]
        if not checked or not any(r.get("action") for r in checked):
            raise ValueError("No spoken-action frame evidence")
        if not (folder/"world-plates"/"entity-worlds.json").is_file():
            raise ValueError("No persistent world graph in full-script render")
        traces=sorted((folder/"world-plates").glob("entity-trace-*.json"))
        if not traces or not any(json.loads(p.read_text()) for p in traces):
            raise ValueError("No actual entity mesh transform evidence")
        flagged=sum(r["review_required"] for r in checked)
        # Strict no-mismatch gate for a premium certification; no coerced pass.
        status="pass" if checked and flagged==0 else "review-required"
        files={name:digest(folder/name) for name in
               ("narrated.mp4","real-world.mp4","voice.wav","script.json",
                "world-plates/renderer.json","world-plates/motion.json","world-plates/semantic-audit.json")}
        for trace in traces:
            files[str(trace.relative_to(folder))]=digest(trace)
        files["world-plates/entity-worlds.json"]=digest(folder/"world-plates"/"entity-worlds.json")
        native_samples=sorted((folder/"world-plates").glob("native-samples-*.json"))
        if profile.get("profile")=="hosted" and not native_samples:
            raise ValueError("Missing hosted native sampling evidence")
        for sample in native_samples:
            files[str(sample.relative_to(folder))]=digest(sample)
        generated_clips=0
        if visual_backend=="hybrid":
            from video_ai import verify_manifest
            generated=folder/"world-plates"/"generated"
            doc=verify_manifest(generated,plan)
            generated_clips=len(doc["clips"])
            for name in ["manifest.json"]+[row["file"] for row in doc["clips"]]:
                artifact=generated/name
                files[str(artifact.relative_to(folder))]=digest(artifact)
        output=dict(key=key,status=status,script=case["episode"]["title"],seconds=edges[-1],
                    generated_clips=generated_clips,
                    sentences=len(events),word_count=sum(len(e["spoken"]) for e in events),
                    frames=sum(s["stop"]-s["first"] for s in plan),
                    evaluated=len(checked),review_required=flagged,files=files)
    except Exception as exc:
        output=dict(key=key,status="error",error=f"{type(exc).__name__}: {exc}")
        traceback.print_exc()
    atomic_json(result,output)
    return output


def aggregate(root, *, require_ai=True):
    results=[]
    for i in range(SCRIPT_COUNT):
        path=root/f"case-{i:03}"/"result.json"
        if path.is_file():
            row=json.loads(path.read_text())
            if row.get("key",{}).get("index")!=i:
                raise ValueError("Case identity mismatch")
            if row.get("status")=="pass":
                names=["narrated.mp4","script.json","world-plates/semantic-audit.json",
                       "world-plates/renderer.json","world-plates/motion.json","world-plates/entity-worlds.json"]
                traces=[name for name in row.get("files",{}) if name.startswith("world-plates/entity-trace-")]
                if not traces:
                    row=dict(row,status="invalid-evidence",error="Missing entity transform trace")
                if row["key"].get("visual_backend")=="hybrid":
                    generated=[name for name in row.get("files",{}) if name.startswith("world-plates/generated/")]
                    if not row.get("generated_clips") or not generated:
                        row=dict(row,status="invalid-evidence",error="Missing generated-video evidence")
                    names+=generated
                if row["key"]["profile"].get("profile")=="hosted":
                    samples=[name for name in row.get("files",{}) if name.startswith("world-plates/native-samples-")]
                    if not samples:
                        row=dict(row,status="invalid-evidence",error="Missing hosted sampling evidence")
                    names+=samples
                for name in names+traces:
                    artifact=path.parent/name
                    if not artifact.is_file() or digest(artifact)!=row.get("files",{}).get(name):
                        row=dict(row,status="invalid-evidence",error="Missing or modified "+name)
                        break
            results.append(row)
    signatures={(r["key"]["commit"],json.dumps(r["key"]["profile"],sort_keys=True),r["key"].get("visual_backend","native")) for r in results}
    passes=[r for r in results if r["status"]=="pass"]
    complete=(len(results)==len(passes)==SCRIPT_COUNT and len(signatures)==1 and
              len({r["key"]["script_sha256"] for r in results})==SCRIPT_COUNT)
    hosted=(complete and all(r["key"]["profile"].get("profile")=="hosted"
                            and r["key"]["profile"]["width"]>=540
                            and r["key"].get("visual_backend","native")=="native"
                            and (r["key"]["ai_requested"] or not require_ai) for r in results))
    premium=(complete and
             all(r["key"]["profile"]["width"]==1080 and r["key"]["profile"]["samples"]>=32
                 and r["key"]["profile"].get("quiet_stride",1)==1 and r["key"]["profile"].get("profile")=="premium"
                 and (r["key"]["ai_requested"] or not require_ai) for r in results))
    return dict(cases_found=len(results),passed=len(passes),premium_regression_pass=premium,hosted_regression_pass=hosted,
                hybrid_regression_pass=premium and all(r["key"].get("visual_backend")=="hybrid" and r.get("generated_clips",0)>0 for r in results),
                # Neither a model score nor a regression suite alone proves production readiness.
                production_ready=False,results=results)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--start",type=int,default=0)
    p.add_argument("--count",type=int,default=10)
    p.add_argument("--ai",action="store_true")
    p.add_argument("--visual-backend",choices=["native","hybrid"],default="native")
    p.add_argument("--aggregate",action="store_true")
    p.add_argument("--certification",choices=["hosted","premium"],default="premium")
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    if a.aggregate:
        report=aggregate(a.out)
        atomic_json(a.out/"regression-summary.json",report)
        print(json.dumps({k:v for k,v in report.items() if k!="results"}))
        gate="hosted_regression_pass" if a.certification=="hosted" else "hybrid_regression_pass" if a.visual_backend=="hybrid" else "premium_regression_pass"
        sys.exit(0 if report[gate] else 1)
    if not 0<=a.start<a.start+a.count<=SCRIPT_COUNT:
        p.error("Case range must be inside 0..99")
    results=[run_case(i,a.out,ai=a.ai,visual_backend=a.visual_backend) for i in range(a.start,a.start+a.count)]
    print(json.dumps([dict(index=r["key"]["index"],status=r["status"]) for r in results]))
    sys.exit(0 if all(r["status"]=="pass" for r in results) else 1)


if __name__=="__main__":
    main()

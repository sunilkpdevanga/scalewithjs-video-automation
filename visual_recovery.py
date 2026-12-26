"""Bounded preflight and post-render correction. Fail closed on exhaustion.

Preflight uses actual native Blender thumbnails and the production diagram
renderer. Post-render repair reuses the approved soundtrack, captions, closing
card and all unaffected decoded frames; it regenerates only rejected event
ranges as grounded spatial diagrams. Native worker evidence is retained.
"""
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import time
from rendered_semantics import SemanticFailure

MAX_ATTEMPTS=3
POLICY="phase13-v1"

def rejected(rows):
    """Retain the existing global gate and additionally reject bad individual scenes."""
    checked=[r for r in rows if not r.get("diagnostic_only")]
    failures=[r for r in checked if r.get("review_required")]
    by_event={}
    for r in checked:by_event.setdefault(r.get("event_id"),[]).append(r)
    if not checked:raise ValueError("No independent semantic evidence")
    severe=any(r.get("reason")=="blank_visual_region" for r in failures)
    bad_scene=any(sum(bool(r["review_required"]) for r in group)*2>len(group)
                  for group in by_event.values() if len(group)>=2)
    return bool(severe or bad_scene or len(failures)>max(2,len(checked)//4) or
                any(r.get("visual_backend")=="wan" for r in failures))

def load_log(out):
    path=out/"visual-recovery.json"
    return json.loads(path.read_text()) if path.exists() else dict(policy=POLICY,attempts=[])

def save_log(out,log):
    (out/"visual-recovery.json").write_text(json.dumps(log,indent=2))

def time_left(deadline):
    left=deadline-time.monotonic()
    if left<=0:raise TimeoutError("Visual recovery time budget exhausted; publication blocked")
    return left

def repair_plan(events,failed,attempt,*,native_first=False,pre_render=False):
    """Replace only rejected scene IDs with grounded, distinct configurations."""
    from mechanism_visual import build,apply
    ids={r.get("event_id") for r in failed if r.get("review_required")}
    revised=copy.deepcopy(events); changed=[]
    for i,event in enumerate(revised):
        eid=event.get("scene_id",f"scene-{i:03d}")
        if eid not in ids:continue
        # Never silently downgrade a native production scene to labeled
        # boxes. Before the expensive pass, try an alternate real camera.
        # After assembly, native failures cannot be fixed by a diagram.
        if native_first and event.get("shot")=="real_world":
            if not pre_render or not event.get("native_primary"):continue
            camera=("establish","detail","tracking")[(attempt-1)%3]
            if camera==event.get("native_camera"):
                camera=("detail" if camera!="detail" else "tracking")
            event["native_camera"]=camera
            if event.get("adaptive"):
                # Reframe the scene around a different *spoken* entity; keep
                # the same persistent assets and every action endpoint.
                entities=event["adaptive_entities"]
                if len(entities)>1:
                    focus=entities[attempt%len(entities)]
                    event["native_primary"]=focus["id"]
                    event["native_label"]=focus["name"]
                    event["adaptive_entities"]=[focus]+[r for r in entities if r["id"]!=focus["id"]]
            event["correction_attempt"]=attempt
            changed.append(dict(event_id=eid,first=math.ceil(event["start"]*24),
                stop=math.ceil(event["end"]*24),reasons=["native_camera_reframe"],entities=[event["native_primary"]]))
            continue
        # A replacement must not invalidate a verified licensed/recipe asset
        # inventory. Uncorrectable assets fail closed, not silently discarded.
        if any(c["subject"].startswith("media:") for c in event.get("cuts",[])):
            continue
        visual=build(event,revised[max(0,i-2):i]+revised[i+1:i+3],attempt=attempt)
        if not visual or not visual["nodes"]:continue
        old=event.get("mechanism")
        if old==visual:continue
        apply(event,visual)
        event["scene_id"]=eid
        event["correction_attempt"]=attempt
        changed.append(dict(event_id=eid,first=math.ceil(event["start"]*24),
                            stop=math.ceil(event["end"]*24),
                            reasons=sorted({r.get("reason","semantic_mismatch") for r in failed
                                            if r.get("event_id")==eid and r.get("review_required")}),
                            entities=[n["id"] for n in visual["nodes"]]))
    return revised,changed

def assign_cuts(events):
    from world_plates import motion_plan
    plan=list(motion_plan(events))
    for event in events:
        if event["shot"]=="real_world":
            event["cuts"]=[c for c in plan if math.ceil(event["start"]*24)<=c["first"]<math.ceil(event["end"]*24)]
    return plan

def preview_frames(out,state,deadline):
    """Render three representative actual frames per scene; use same assets and theme."""
    from PIL import Image,ImageChops,ImageStat
    from architecture import event_frame
    from semantic_plan import cuts_for
    from rendered_semantics import evaluate_image,visual_crop,preview_samples
    from world_plates import _render_groups,motion_plan
    from subject_media import PREFIX,render_insert
    from documentary import SOURCES,film
    events=state["events"]; records=state["records"]
    plan=list(motion_plan(events)); src=Path(__file__).resolve().parent
    work=out/"preview-work"
    if work.exists():shutil.rmtree(work)
    work.mkdir()
    try:
        for record in records.values():
            name=record["file"]; source=out/"world-plates"/name
            target=work/name;target.parent.mkdir(parents=True,exist_ok=True)
            os.link(source,target)
        if plan:
            print(f"Preflight: rendering native preview frames for {len(plan)} cuts",flush=True)
            _render_groups(plan,work,src,work/"world",24,records,None,True,deadline=deadline)
        # Native evaluated joint coordinates, not inferred animation intent.
        traces=[]
        for path in sorted(work.glob("entity-trace-*.json")):
            for row in json.loads(path.read_text()):
                if row.get("human_joints"):
                    traces.append({k:row[k] for k in ("frame","action_id","human_joints")})
        if traces:
            (out/"human-motion.json").write_text(json.dumps(traces,indent=2))
        result=[]
        by_id={e["scene_id"]:e for e in events}
        for index,shot in enumerate(cuts_for(events)):
            time_left(deadline)
            event=by_id[shot["event_id"]]
            first,stop=shot["first"],shot["stop"]
            samples=preview_samples(shot)
            frames=[f for f,_,_ in samples]
            images={}
            native=event["shot"]=="real_world"
            prop=shot["subject"]
            if native and (prop in SOURCES or prop.startswith(PREFIX) and "recipe" not in records.get(prop,{})):
                # Use the production media framing, with only three frames.
                raw=work/f"media-{index}.rgb"
                with raw.open("wb") as pipe:
                    if prop in SOURCES:film(work,prop,len(frames),1,pipe)
                    else:render_insert(work,records[prop],len(frames),1,pipe)
                with raw.open("rb") as stream:
                    for f in frames:
                        b=stream.read(1080*1920*3)
                        if len(b)!=1080*1920*3:raise ValueError("Incomplete media preview")
                        images[f]=Image.frombytes("RGB",(1080,1920),b).resize((224,398))
                raw.unlink()
            prior=None
            for f,action,phase in samples:
                if f in images:image=images[f]
                elif native:
                    with Image.open(work/f"preview-{f:06d}.png") as source:image=source.convert("RGB")
                elif event["shot"]=="architecture":
                    image=event_frame(event,f/24,(224,398))
                else:
                    raise ValueError(f"No preflight renderer for {event['shot']}")
                verdict=evaluate_image(image,shot,action=action)
                if phase=="before":
                    prior=visual_crop(image)
                    verdict["review_required"]=verdict["reason"]=="blank_visual_region"
                    verdict["diagnostic_only"]=not verdict["review_required"]
                elif phase=="after" and prior is not None:
                    change=sum(ImageStat.Stat(ImageChops.difference(prior,visual_crop(image))).mean)/3
                    if change<.35:verdict.update(review_required=True,reason="no_visible_action_change")
                result.append(dict(frame=f,time_seconds=f/24,event_id=shot["event_id"],
                    cut_first=first,cut_stop=stop,subject=shot["subject"],phase=phase,**verdict))
                # Keep actual small diagnostic samples, including rejected ones.
                gallery=out/"semantic-previews"/f"attempt-{len(load_log(out)['attempts'])}";gallery.mkdir(parents=True,exist_ok=True)
                image.save(gallery/f"{shot['event_id']}-{f:06d}.png")
            if index%5==0:print(f"Preflight: evaluated scene cut {index+1}",flush=True)
        if not result:raise ValueError("No semantic preview frames")
        return result
    finally:
        shutil.rmtree(work,ignore_errors=True)

def preflight(out,state,*,preview=preview_frames,seconds=300):
    deadline=time.monotonic()+seconds;log=load_log(out)
    while True:
        time_left(deadline)
        (out/"preflight-plan.json").write_text(json.dumps(state["events"],indent=2))
        if state.get("cinematic_policy"):
            from cinematic_policy import require
            require(state["events"])
        rows=preview(out,state,deadline)
        path=out/"semantic-preview.json";path.write_text(json.dumps(rows,indent=2))
        if not rejected(rows):
            log["preflight"]="passed";save_log(out,log)
            print(f"Preflight: accepted {len(rows)} actual frame comparisons",flush=True)
            return state
        if len(log["attempts"])>=MAX_ATTEMPTS:break
        attempt=len(log["attempts"])+1
        revised,changed=repair_plan(state["events"],rows,attempt,native_first=bool(state.get("cinematic_policy")),pre_render=True)
        if not changed:break
        (out/f"semantic-preview-rejected-{attempt}.json").write_text(json.dumps(rows,indent=2))
        state["events"]=revised;assign_cuts(revised)
        log["attempts"].append(dict(stage="preflight",attempt=attempt,scenes=changed))
        save_log(out,log)
        print(f"Preflight correction {attempt}/{MAX_ATTEMPTS}: {len(changed)} affected scenes",flush=True)
    log["preflight"]="rejected";save_log(out,log)
    raise SemanticFailure(rows)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def run(cmd,deadline,**kwargs):
    return subprocess.run(cmd,check=True,timeout=time_left(deadline),**kwargs)

def media_clock(path,deadline):
    """The master must preserve the exact video frame and audio packet clocks."""
    doc=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_entries",
        "stream=codec_type,nb_frames,duration,r_frame_rate,sample_rate","-of","json",str(path)],
        timeout=time_left(deadline)))
    streams=doc["streams"]
    if len(streams)!=2 or [s["codec_type"] for s in streams]!=["video","audio"] or any(
            int(s.get("nb_frames",0))<=0 for s in streams):
        raise ValueError("Missing original media frame/packet counts")
    return streams


def patch_master(out,state,events,changed,deadline):
    """Only affected frames are regenerated; unchanged video decoded/reencoded,
    audio stream copied bit-for-bit. No Blender is required on the merge job."""
    from architecture import event_frame
    from branding import SIGNATURE
    from master import graphics
    from render import verify
    from thumbnail_optimizer import select as thumbnail
    # Preserve original, exact word-level caption overlay. New diagram frames
    # are authored in the same absolute timeline. Keep closing card untouched.
    by_id={e["scene_id"]:e for e in events}
    path=out/"short.mp4"; source=out/"repair-input.mp4"
    original_clock=media_clock(path,deadline)
    original_metadata={name:(out/name).read_bytes() for name in ("review.json","direction.json")}
    work=out/"repair-work";work.mkdir(exist_ok=True)
    path.replace(source)
    clips=[]
    try:
        for j,item in enumerate(sorted(changed,key=lambda r:r["first"])):
            e=by_id[item["event_id"]];first,stop=item["first"],item["stop"]
            target=work/f"repair-{j:03d}.mp4"
            # Offset PTS before applying ASS, then reset for concatenation.
            filtergraph=(f"settb=1/24,setpts=N+{first},ass={out.resolve()/'master.ass'},"
                         "settb=1/24,setpts=N,"+SIGNATURE)
            cmd=["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","1080x1920",
                 "-r","24","-i","pipe:0","-vf",filtergraph,"-an","-c:v","libx264","-threads","2",
                 "-preset","veryfast","-crf","15","-pix_fmt","yuv420p","-r","24",str(target)]
            with subprocess.Popen(cmd,stdin=subprocess.PIPE) as p:
                try:
                    for frame in range(first,stop):
                        time_left(deadline)
                        if (frame-first)%120==0:print(f"Repair {item['event_id']}: {frame-first}/{stop-first} frames",flush=True)
                        p.stdin.write(event_frame(e,frame/24).tobytes())
                    p.stdin.close()
                    if p.wait(timeout=time_left(deadline)):raise RuntimeError("Correction clip encode failed")
                except BaseException:
                    p.kill();p.wait();raise
            info=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
                "-show_entries","stream=nb_frames,duration","-of","json",str(target)],timeout=time_left(deadline)))["streams"][0]
            count=int(info["nb_frames"])
            if count!=stop-first or abs(float(info["duration"])-(stop-first)/24)>.001:
                raise ValueError(f"Correction scene {item['event_id']} encoded an invalid frame clock: {info}; expected {stop-first} frames")
            clips.append((first,stop,target))
        # Use original encoded scene ranges, not all original source assets or frames.
        args=["ffmpeg","-y","-v","error","-i",str(source)]
        for _,_,p in clips:args+=["-i",str(p)]
        filters=[];labels=[];cursor=0
        for j,(first,stop,_) in enumerate(clips,1):
            if first<cursor:raise ValueError("Overlapping correction ranges")
            if first>cursor:
                tag=f"o{j}";filters.append(f"[0:v]trim=start_frame={cursor}:end_frame={first},setpts=PTS-STARTPTS[{tag}]");labels.append(f"[{tag}]")
            tag=f"r{j}";filters.append(f"[{j}:v]trim=end_frame={stop-first},setpts=PTS-STARTPTS[{tag}]");labels.append(f"[{tag}]")
            cursor=stop
        filters.append(f"[0:v]trim=start_frame={cursor},setpts=PTS-STARTPTS[tail]");labels.append("[tail]")
        # concat uses a microsecond timebase; accumulated segment rounding can
        # otherwise silently drop/duplicate a frame at -r 24. Reclock each
        # decoded frame by its sequential index on the original 24 fps grid.
        filters.append("".join(labels)+f"concat=n={len(labels)}:v=1:a=0,settb=1/24,setpts=N[v]")
        run(args+["-filter_complex_threads","2","-filter_complex",";".join(filters),"-map","[v]","-map","0:a:0",
                  "-c:a","copy","-c:v","libx264","-threads","2","-preset","veryfast","-crf","15",
                  "-pix_fmt","yuv420p","-r","24","-movflags","+faststart",str(path)],deadline)
        repaired_clock=media_clock(path,deadline)
        if repaired_clock!=original_clock:
            raise ValueError(f"Correction changed the master frame or audio packet clock: {original_clock} -> {repaired_clock}")
        digest=verify(out)
        # Keep exact original audio, preserved by stream copy. Source and
        # timing metadata remain unchanged; only affected visual scene ranges change.
        review=json.loads((out/"review.json").read_text());review["sha256"]=digest
        (out/"review.json").write_text(json.dumps(review,indent=2))
        (out/"direction.json").write_text(json.dumps(events,indent=2))
        try:thumbnail(out)
        except (ValueError,OSError,subprocess.SubprocessError) as exc:print("Cover preview unavailable:",type(exc).__name__,flush=True)
    except BaseException:
        if path.exists():path.unlink()
        source.replace(path)
        for name,old in original_metadata.items():(out/name).write_bytes(old)
        raise
    finally:
        shutil.rmtree(work,ignore_errors=True)
    source.unlink()
    return digest

def recover_and_audit(out,*,audit=None,patch=patch_master,seconds=480):
    """No rerender on technical gate failure; only semantic failures are recoverable."""
    if audit is None:
        from audit_video import audit
    state=json.loads((out/"prepared-state.json").read_text())
    events=json.loads((out/"direction.json").read_text());log=load_log(out)
    deadline=time.monotonic()+seconds
    log["original_sha256"]=sha(out/"short.mp4")
    save_log(out,log)
    while True:
        time_left(deadline)
        try:
            audit(out)
            log.update(result="passed",final_sha256=sha(out/"short.mp4"))
            save_log(out,log)
            print(f"Final semantic and technical gates passed after {len(log['attempts'])} correction attempts",flush=True)
            return log
        except SemanticFailure as error:
            rows=error.rows
            if len(log["attempts"])>=MAX_ATTEMPTS:
                log["failure_reason"]="correction_attempts_exhausted"
                break
            attempt=len(log["attempts"])+1
            revised,changed=repair_plan(events,rows,attempt,native_first=bool(state.get("cinematic_policy")))
            if not changed:
                log["failure_reason"]="no_grounded_safe_replacement"
                break
            (out/f"semantic-master-rejected-{attempt}.json").write_text(json.dumps(rows,indent=2))
            log["attempts"].append(dict(stage="master",attempt=attempt,scenes=changed))
            save_log(out,log)
            print(f"Master correction {attempt}/{MAX_ATTEMPTS}: regenerating {len(changed)} rejected scenes",flush=True)
            if state.get("cinematic_policy"):
                from cinematic_policy import require
                require(revised)
            patch(out,state,revised,changed,deadline)
            events=revised
    log.update(result="rejected",final_sha256=sha(out/"short.mp4"));save_log(out,log)
    raise SemanticFailure(rows)

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("output"))
    p.add_argument("--seconds",type=int,default=480)
    args=p.parse_args()
    recover_and_audit(args.out,seconds=args.seconds)

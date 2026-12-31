"""Bounded preflight and post-render correction. Fail closed on exhaustion.

Preflight uses actual native Blender thumbnails and the production diagram
renderer. Post-render repair reuses the approved soundtrack, captions, closing
card and all unaffected decoded frames; it regenerates only rejected event
ranges as native Blender scenes where applicable. Native worker evidence is retained.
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
from story_audit import StoryFailure

MAX_ATTEMPTS=3
PREFLIGHT_ATTEMPTS=MAX_ATTEMPTS
MASTER_ATTEMPTS=MAX_ATTEMPTS

def stage_attempts(log,stage):
    return sum(a.get("stage")==stage for a in log["attempts"])

def plan_signature(events):
    # Exclude retry metadata and derived cuts; count actual scene configurations.
    return hashlib.sha256(json.dumps([
        {k:v for k,v in e.items() if k not in {"correction_attempt","cuts"}}
        for e in events],sort_keys=True).encode()).hexdigest()

def clean_scenes(rows):
    checked=[r for r in rows if not r.get("diagnostic_only")]
    return {r.get("event_id") for r in checked}-{r.get("event_id") for r in checked if r.get("review_required")}

def failure_rank(rows):
    checked=[r for r in rows if not r.get("diagnostic_only")]
    return len(repair_targets(rows)),sum(bool(r.get("review_required")) for r in checked)

POLICY="phase13-v1"

def repair_targets(rows):
    """Choose blocking scenes first. Every pass still checks the full timeline."""
    from collections import Counter
    checked=[r for r in rows if not r.get("diagnostic_only")]
    if not checked:raise ValueError("No independent semantic evidence")
    failures=[r for r in checked if r.get("review_required")]
    total=Counter(r.get("event_id") for r in checked)
    counts=Counter(r.get("event_id") for r in failures)
    targets={r.get("event_id") for r in failures
             if r.get("reason") in {"blank_visual_region","repeated_story_layout"} or r.get("visual_backend")=="wan"}
    targets.update(k for k,n in counts.items() if total[k]>=2 and n*2>total[k])
    excess=len(failures)-max(2,len(checked)//4)-sum(counts[k] for k in targets)
    for k in sorted(counts,key=lambda k:(counts[k],counts[k]/total[k]),reverse=True):
        if excess<=0:break
        if k not in targets:
            targets.add(k)
            excess-=counts[k]
    return targets

def rejected(rows):
    return bool(repair_targets(rows))

def preview_verdict(image,shot,action,frame,cache):
    from rendered_semantics import evaluate_image
    # Cache only the raw classifier result. Motion comparisons run every pass.
    key=(image.mode,image.size,hashlib.sha256(image.tobytes()).digest(),
         json.dumps([shot,action,frame],sort_keys=True))
    if key not in cache:
        cache[key]=evaluate_image(image,shot,action.get("context") if action else None,action,frame=frame)
    return copy.deepcopy(cache[key])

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
    initial_ids=set(ids)
    content_changes=set()
    if native_first and pre_render and all(e.get("adaptive") and e.get("prop")=="adaptive" for e in revised):
        from grounded_recovery import revise,reconnect,restore_context
        try:
            content_changes=revise(revised,ids,attempt)
            content_changes.update(reconnect(revised,ids))
            if attempt==2:content_changes.update(restore_context(revised,ids))
        except ValueError as exc:
            print("Grounded scene rebuild invalid; retaining last valid scene graph:",str(exc)[:160],flush=True)
            revised=copy.deepcopy(events)
            content_changes=set()
        ids|=content_changes
    for i,event in enumerate(revised):
        eid=event.get("scene_id",f"scene-{i:03d}")
        if eid not in ids:continue
        if eid not in initial_ids and eid in content_changes:
            # A global entity correction may affect a previously accepted cut,
            # but it does not authorize changing that cut's camera or speech.
            event["correction_attempt"]=attempt
            changed.append(dict(event_id=eid,first=math.ceil(event["start"]*24),
                stop=math.ceil(event["end"]*24),reasons=["shared_entity_regeneration"],
                entities=[r["id"] for r in event["adaptive_entities"]]))
            continue
        # Never silently downgrade a native production scene to labeled
        # boxes. Before the expensive pass, try an alternate real camera.
        # After assembly, native failures are corrected by native frames, not diagrams.
        if native_first and event.get("shot")=="real_world":
            if (not pre_render and not event.get("adaptive")) or not event.get("native_primary"):continue
            layout=None
            if pre_render and event.get("adaptive"):
                from transfer_story import LAYOUTS,direction
                if direction(revised,i):
                    layout=LAYOUTS[attempt] if attempt<len(LAYOUTS) else None
                    if layout is None:continue
                    event["transfer_layout"]=layout
                    content_changes.add(eid)
            # Stagger repeated compositions instead of moving all cuts to the same lens.
            repeat = any(r.get("event_id")==eid and r.get("reason")=="repeated_story_layout" for r in failed)
            variant = (attempt-1 + (len(changed) if repeat else 0)) % 3
            camera=("establish","detail","tracking")[variant]
            if camera==event.get("native_camera"):
                camera=("detail" if camera!="detail" else "tracking")
            event["native_camera"]=camera
            if event.get("adaptive"):
                # Anchor repairs to the failed spoken instant. A verb like
                # "record" must not displace the camera that performs it.
                entities=event["adaptive_entities"]
                frames=[r["frame"]/24 for r in failed if r.get("event_id")==eid
                        and r.get("review_required") and "frame" in r]
                actors={a["actor"] for a in event.get("adaptive_actions",[])
                        if a["kind"] in {"record","verify","scan","process"}}
                def priority(item):
                    at=item.get("at",event["start"])
                    local=event["start"]<=at<event["end"]
                    concrete=not item["kind"].startswith("semantic_")
                    distance=min((abs(at-t) for t in frames),default=0)
                    return (item["id"] in actors, local, concrete, -distance)
                from transfer_story import direction
                # A transfer rig is bound to its original primary entity.
                # Reassigning it after rendering changes the frozen world.
                if frames and entities and eid not in content_changes and not direction(revised,i):
                    ranked=sorted(entities,key=priority,reverse=True)
                    # Explore a different grounded focal entity on each retry.
                    # Keep the first repair focused on the highest-ranked actor.
                    focus=ranked[(attempt-1)%len(ranked)]
                    event["native_primary"]=focus["id"]
                    event["native_label"]=focus["name"]
                # Before rendering, the grounded scene compiler may rebuild
                # endpoints. After workers render, the frozen persistent world
                # is immutable and only shot presentation may change.
                reason={r.get("reason") for r in failed if r.get("event_id")==eid and r.get("review_required")}
                if "no_visible_action_change" in reason:
                    event["native_variant"]="action"
                elif len(entities)==1 and attempt==3:
                    # A detail shot already used the macro lens on pass two.
                    event["native_camera"]="tracking"
                    event["native_variant"]="action"
                else:
                    event["native_variant"]=("hero","relationship","inspection")[variant]
            event["correction_attempt"]=attempt
            changed.append(dict(event_id=eid,first=math.ceil(event["start"]*24),
                stop=math.ceil(event["end"]*24),reasons=["transfer_mesh_"+layout] if layout else ["grounded_entity_action_regeneration"] if eid in content_changes else ["native_scene_reframe"] if event.get("adaptive") else ["native_camera_reframe"],entities=[r["id"] for r in event.get("adaptive_entities",[])] or [event["native_primary"]]))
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

def preview_frames(out,state,deadline,*,cache=None,verdicts=None):
    """Check every master cue against native preview pixels using the same assets and theme."""
    from PIL import Image
    from architecture import event_frame
    from semantic_plan import cuts_for
    from rendered_semantics import check_motion,preview_samples
    if verdicts is None:verdicts={}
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
            _render_groups(plan,work,src,work/"world",24,records,None,True,deadline=deadline,preview_cache=cache)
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
            frames=sorted({f for f,_,_ in samples})
            images={}
            native=event["shot"]=="real_world"
            prop=shot["subject"]
            if native and (prop in SOURCES or prop.startswith(PREFIX) and "recipe" not in records.get(prop,{})):
                # Use the production media framing, once per distinct timestamp.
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
            prior={}
            saved=set()
            for f,action,phase in samples:
                if f in images:image=images[f]
                elif native:
                    with Image.open(work/f"preview-{f:06d}.png") as source:
                        image=source.convert("RGB").resize((224,398),Image.Resampling.BICUBIC)
                elif event["shot"]=="architecture":
                    image=event_frame(event,f/24,(224,398))
                else:
                    raise ValueError(f"No preflight renderer for {event['shot']}")
                images[f]=image
                verdict=preview_verdict(image,shot,action,f,verdicts)
                change=check_motion(image,action,phase,prior,verdict)
                result.append(dict(frame=f,time_seconds=f/24,event_id=shot["event_id"],
                    cut_first=first,cut_stop=stop,subject=shot["subject"],phase=phase,action=action,
                    pixel_change_from_before=change,visual_backend=shot.get("visual_backend","native"),**verdict))
                if f in saved:continue
                saved.add(f)
                # Keep actual small diagnostic samples, including rejected ones.
                gallery=out/"semantic-previews"/f"attempt-{len(load_log(out)['attempts'])}";gallery.mkdir(parents=True,exist_ok=True)
                image.save(gallery/f"{shot['event_id']}-{f:06d}.png")
            if index%5==0:print(f"Preflight: evaluated scene cut {index+1}",flush=True)
        if not result:raise ValueError("No semantic preview frames")
        return result
    finally:
        shutil.rmtree(work,ignore_errors=True)

# One initial pass and up to three full scene corrections. Pool the
# allowance so long shots can borrow time, without resetting on retries.
PREFLIGHT_SECONDS = 300 * (1 + PREFLIGHT_ATTEMPTS)

def retain_framing(best,trial,targets,trial_rows):
    """Salvage isolated presentation changes, never scores or shared world edits."""
    restored=copy.deepcopy(best)
    keep=set()
    improved=targets & clean_scenes(trial_rows)
    fields={"native_camera","native_variant","native_primary","native_label","transfer_layout"}
    def content(event):
        return {k:v for k,v in event.items() if k not in fields|{"cuts","correction_attempt"}}
    for old,new in zip(restored,trial):
        eid=old.get("scene_id")
        if (eid not in improved or not old.get("adaptive") or content(old)!=content(new)
                or not any(old.get(k)!=new.get(k) for k in fields)):
            continue
        for key in fields|{"correction_attempt"}:
            if key in new:old[key]=copy.deepcopy(new[key])
            else:old.pop(key,None)
        keep.add(eid)
    return restored,keep


def preflight(out,state,*,preview=preview_frames,seconds=PREFLIGHT_SECONDS):
    deadline=time.monotonic()+seconds;log=load_log(out)
    cache={};verdicts={}
    seen={plan_signature(state["events"])}
    best_events=None;best_rows=None
    while True:
        time_left(deadline)
        (out/"preflight-plan.json").write_text(json.dumps(state["events"],indent=2))
        if state.get("cinematic_policy"):
            from cinematic_policy import require
            require(state["events"])
        print(f"Preflight pass {len(log['attempts'])+1}: {time_left(deadline):.0f}s remaining",flush=True)
        try:
            options={"cache":cache,"verdicts":verdicts} if preview is preview_frames else {}
            rows=preview(out,state,deadline,**options)
            time_left(deadline)
        except (TimeoutError,subprocess.SubprocessError,ValueError,OSError) as error:
            log["preflight"]="failed"
            log["failure"]=dict(type=type(error).__name__,attempt=len(log["attempts"])+1,
                                remaining_seconds=max(0,round(deadline-time.monotonic())))
            save_log(out,log)
            raise
        path=out/"semantic-preview.json";path.write_text(json.dumps(rows,indent=2))
        targets=repair_targets(rows)
        for r in rows:
            if r.get("event_id") in targets and r.get("review_required") and not r.get("diagnostic_only"):
                print("Preflight rejected:",json.dumps({k:r.get(k) for k in
                    ("event_id","frame","subject","reason","phase")}),flush=True)
        if not targets and (best_rows is None or clean_scenes(best_rows)<=clean_scenes(rows)):
            log["preflight"]="passed";save_log(out,log)
            print(f"Preflight: accepted {len(rows)} actual frame comparisons",flush=True)
            return state
        # Keep the best independently evaluated scene graph. Shared native
        # world changes must not regress a previously clean scene.
        retained=set()
        if best_rows is None or (clean_scenes(best_rows)<=clean_scenes(rows)
                                 and failure_rank(rows)<=failure_rank(best_rows)):
            best_events=copy.deepcopy(state["events"]);best_rows=rows
        else:
            print("Preflight correction regressed accepted scenes or failure count; restoring best plan",flush=True)
            targets=repair_targets(best_rows)
            state["events"],retained=retain_framing(best_events,state["events"],targets,rows)
            targets-=retained
            rows=best_rows
        if stage_attempts(log,"preflight")>=PREFLIGHT_ATTEMPTS:break
        failed=[r for r in rows if not r.get("diagnostic_only") and r.get("event_id") in targets]
        changed=[]
        while stage_attempts(log,"preflight")<PREFLIGHT_ATTEMPTS:
            attempt=stage_attempts(log,"preflight")+1
            if failed:
                revised,changed=repair_plan(state["events"],failed,attempt,native_first=bool(state.get("cinematic_policy")),pre_render=True)
            else:
                revised,changed=state["events"],[]
            # The combined plan must pass a fresh full-timeline check. If it
            # duplicates an earlier attempt, retry from the untouched baseline.
            if retained and plan_signature(revised) in seen:
                retained=set()
                state["events"]=copy.deepcopy(best_events)
                targets=repair_targets(best_rows)
                failed=[r for r in best_rows if not r.get("diagnostic_only") and r.get("event_id") in targets]
                continue
            # The same geometry can produce different pixels when the lens,
            # focal entity or framing changes. Deduplicate complete plans
            # across rollbacks, ignoring only retry counters and derived cuts.
            signature=plan_signature(revised)
            if (changed or retained) and signature not in seen:
                seen.add(signature)
                break
            log["attempts"].append(dict(stage="preflight",attempt=attempt,scenes=[],skipped="repeated_or_unchanged_plan"))
            save_log(out,log)
            changed=[]
        if not changed and not retained:break
        (out/f"semantic-preview-rejected-{attempt}.json").write_text(json.dumps(rows,indent=2))
        state["events"]=revised;assign_cuts(revised)
        log["attempts"].append(dict(stage="preflight",attempt=attempt,scenes=changed,retained_framing=sorted(retained)))
        save_log(out,log)
        print(f"Preflight correction {attempt}/{MAX_ATTEMPTS}: {len(changed)} affected scenes",flush=True)
    log["preflight"]="rejected"
    log["failure_reason"]="preflight_corrections_exhausted_or_no_distinct_plan"
    if best_events is not None:
        (out/"preflight-best-plan.json").write_text(json.dumps(best_events,indent=2))
        (out/"semantic-preview-best.json").write_text(json.dumps(best_rows,indent=2))
    save_log(out,log)
    raise SemanticFailure(rows)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def run(cmd,deadline,**kwargs):
    return subprocess.run(cmd,check=True,timeout=time_left(deadline),**kwargs)

def original_audio_input(source,deadline):
    """Keep the last partial AAC packet even when the MP4 edit rounds it away."""
    # A 1 ms edit-list timescale can hide the last 16 samples at 48 kHz.
    # Read only audio from a separate unedited input and restore encoder delay
    # from the original first packet. Video still uses its normal edit list.
    first=json.loads(subprocess.check_output([
        "ffprobe","-v","error","-select_streams","a:0","-read_intervals","%+#1",
        "-show_entries","packet=pts_time","-of","json",str(source)],
        timeout=time_left(deadline)))["packets"][0]
    return ["-threads","1","-itsoffset",first["pts_time"],"-ignore_editlist","1","-i",str(source)]


def raw_audio_hash(source,deadline):
    return subprocess.check_output(["ffmpeg","-v","error","-ignore_editlist","1",
        "-i",str(source),"-map","0:a:0","-c:a","copy","-f","hash","-hash","sha256","-"],
        timeout=time_left(deadline))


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


def native_clip_deadline(deadline):
    """Keep three minutes for the full-length encode, stream checks and audit."""
    remaining=deadline-time.monotonic()
    return deadline-min(180, max(0,remaining)*.30)


def patch_master(out,state,events,changed,deadline):
    """Only affected frames are regenerated; unchanged video decoded/reencoded,
    audio stream copied bit-for-bit. Blender is only required for native repairs."""
    from architecture import event_frame
    from branding import SIGNATURE
    from master import graphics
    from render import verify
    # Preserve original, exact word-level caption overlay. New diagram frames
    # are authored in the same absolute timeline. Keep closing card untouched.
    by_id={e["scene_id"]:e for e in events}
    path=out/"short.mp4"; source=out/"repair-input.mp4"
    original_clock=media_clock(path,deadline)
    original_metadata={name:(out/name).read_bytes() for name in ("review.json","direction.json")}
    native=bool(state.get("cinematic_policy")) and all(e.get("adaptive") for e in events)
    plates=out/"world-plates"
    native_rows=[]
    clip_deadline=native_clip_deadline(deadline) if native else deadline
    if native:
        from native_repair import plan_for,load,fingerprint,audio_hash,POLICY as REPAIR_POLICY
        before,after,worlds,new=plan_for(out,events,changed)
        config=json.loads((plates/"renderer.json").read_text())["native"]
        if config.get("device")!="CPU":raise ValueError("Native recovery must stay CPU-only")
        original_metadata["world-plates/motion.json"]=(plates/"motion.json").read_bytes()
        ledger=load(plates)
        if ledger:original_metadata["world-plates/native-repairs.json"]=(plates/"native-repairs.json").read_bytes()
        else:ledger=dict(policy=REPAIR_POLICY,base_plan=before,world_sha256=fingerprint(worlds),config=config,
                         original_master_sha256=sha(path),attempts=[])
        input_hash=sha(path);original_audio=audio_hash(path,deadline)
    work=out/"repair-work";work.mkdir(exist_ok=True)
    path.replace(source)
    clips=[]
    try:
        for j,item in enumerate(sorted(changed,key=lambda r:r["first"])):
            e=by_id[item["event_id"]];first,stop=item["first"],item["stop"]
            target=work/f"repair-{j:03d}.mp4"
            if native:
                from native_repair import render_clip
                shot=new[item["event_id"]]
                if (first,stop)!=(shot["first"],shot["stop"]):raise ValueError("Repair scene clock differs")
                native_rows.append(render_clip(out,work,shot,worlds[shot["continuity_id"]],config,after,clip_deadline,target))
            else:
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
        from runner_resources import cpu_threads
        threads=str(cpu_threads())
        args=["ffmpeg","-y","-v","error","-threads","1","-i",str(source)]
        for _,_,p in clips:args+=["-threads","1","-i",str(p)]
        args+=original_audio_input(source,deadline)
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
        run(args+["-filter_complex_threads","2","-filter_complex",";".join(filters),"-map","[v]","-map",f"{len(clips)+1}:a:0",
                  "-c:a","copy","-c:v","libx264","-threads",threads,"-preset","veryfast","-crf","15",
                  "-pix_fmt","yuv420p","-r","24","-movflags","+faststart",str(path)],deadline)
        repaired_clock=media_clock(path,deadline)
        if repaired_clock!=original_clock:
            raise ValueError(f"Correction changed the master frame or audio packet clock: {original_clock} -> {repaired_clock}")
        if raw_audio_hash(source,deadline)!=raw_audio_hash(path,deadline):
            raise ValueError("Correction changed stored audio packets")
        if native and audio_hash(path,deadline)!=original_audio:
            raise ValueError("Native repair changed the original encoded narration/audio")
        digest=verify(out)
        # Keep exact original audio, preserved by stream copy. Source and
        # timing metadata remain unchanged; only affected visual scene ranges change.
        review=json.loads((out/"review.json").read_text());review["sha256"]=digest
        (out/"review.json").write_text(json.dumps(review,indent=2))
        (out/"direction.json").write_text(json.dumps(events,indent=2))
        if native:
            ledger["attempts"].append(dict(plan=after,scenes=native_rows,input_sha256=input_hash,
                output_sha256=digest,audio_packets_sha256=original_audio))
            (plates/"motion.json").write_text(json.dumps(after,indent=2))
            (plates/"native-repairs.json").write_text(json.dumps(ledger,indent=2))
            from hosted_render import verify_evidence
            verify_evidence(plates)
    except BaseException:
        if path.exists():path.unlink()
        source.replace(path)
        for name,old in original_metadata.items():(out/name).write_bytes(old)
        if native and "world-plates/native-repairs.json" not in original_metadata:
            (plates/"native-repairs.json").unlink(missing_ok=True)
        raise
    finally:
        shutil.rmtree(work,ignore_errors=True)
    source.unlink()
    return digest

def probe(out):
    """Normal merge path needs no Blender. Return 75 only for repairable semantic failure."""
    from audit_video import audit
    state=json.loads((out/"prepared-state.json").read_text())
    log=load_log(out);log["original_sha256"]=sha(out/"short.mp4")
    try:
        audit(out)
    except SemanticFailure as error:
        events=json.loads((out/"direction.json").read_text())
        targets=repair_targets(error.rows)
        failed=[r for r in error.rows if r.get("event_id") in targets and not r.get("diagnostic_only")]
        native=bool(state.get("cinematic_policy"))
        possible=False
        for attempt in range(stage_attempts(log,"master")+1,MASTER_ATTEMPTS+1):
            revised,changed=repair_plan(events,failed,attempt,native_first=native)
            if changed and (not native or plan_signature(revised)!=plan_signature(events)):
                possible=True;break
        if not possible:
            log.update(result="rejected",failure_reason="no_remaining_safe_repair")
            save_log(out,log);raise
        # A failed story gate follows a passing semantic report. Re-audit
        # that master instead of treating its passing report as failed.
        if isinstance(error,StoryFailure):
            log.pop("pending_master_sha256",None)
        else:
            log["pending_master_sha256"]=sha(out/"short.mp4")
        save_log(out,log)
        return 75
    log.update(result="passed",final_sha256=sha(out/"short.mp4"))
    save_log(out,log)
    return 0

def recover_and_audit(out,*,audit=None,patch=patch_master,seconds=480):
    """No rerender on technical gate failure; only semantic failures are recoverable."""
    if audit is None:
        from audit_video import audit
    state=json.loads((out/"prepared-state.json").read_text())
    events=json.loads((out/"direction.json").read_text());log=load_log(out)
    deadline=time.monotonic()+seconds
    log.setdefault("original_sha256",sha(out/"short.mp4"))
    pending=log.pop("pending_master_sha256",None)
    initial_rows=None
    if pending==sha(out/"short.mp4") and (out/"semantic-master.json").is_file():
        initial_rows=json.loads((out/"semantic-master.json").read_text())
        if not rejected(initial_rows):raise ValueError("Inconsistent rejected-master probe")
    save_log(out,log)
    native=bool(state.get("cinematic_policy"))
    seen={plan_signature(events)}|{a["signature"] for a in log["attempts"]
        if a.get("stage")=="master" and "signature" in a}
    accepted=set()
    while True:
        time_left(deadline)
        try:
            if initial_rows is not None:
                rows0=initial_rows;initial_rows=None
                raise SemanticFailure(rows0)
            audit(out)
            if native and accepted:
                report=json.loads((out/"semantic-master.json").read_text())
                if not accepted<=clean_scenes(report):
                    raise SemanticFailure(report)
            log.update(result="passed",final_sha256=sha(out/"short.mp4"))
            save_log(out,log)
            print(f"Final semantic and technical gates passed after {len(log['attempts'])} correction attempts",flush=True)
            return log
        except SemanticFailure as error:
            rows=error.rows
            current_clean=clean_scenes(json.loads((out/"semantic-master.json").read_text())
                                       if isinstance(error,StoryFailure) else rows)
            if native and not accepted<=current_clean:
                log["failure_reason"]="master_repair_regressed_accepted_scene"
                break
            accepted|=current_clean
            if stage_attempts(log,"master")>=MASTER_ATTEMPTS:
                log["failure_reason"]="correction_attempts_exhausted"
                break
            attempt=stage_attempts(log,"master")+1
            targets=repair_targets(rows)
            failed=[r for r in rows if r.get("event_id") in targets and not r.get("diagnostic_only")]
            revised,changed=repair_plan(events,failed,attempt,native_first=native)
            signature=plan_signature(revised)
            if not changed or (native and signature in seen):
                if not native:
                    log["failure_reason"]="no_grounded_safe_replacement"
                    break
                log["attempts"].append(dict(stage="master",attempt=attempt,scenes=[],skipped="repeated_or_unchanged_plan"))
                save_log(out,log)
                continue
            seen.add(signature)
            (out/f"semantic-master-rejected-{attempt}.json").write_text(json.dumps(rows,indent=2))
            log["attempts"].append(dict(stage="master",attempt=attempt,scenes=changed,signature=signature))
            save_log(out,log)
            print(f"Master correction {attempt}/{MASTER_ATTEMPTS}: regenerating {len(changed)} rejected scenes",flush=True)
            if state.get("cinematic_policy"):
                from cinematic_policy import require
                assign_cuts(revised)
                require(revised)
            try:
                patch(out,state,revised,changed,deadline)
            except (ValueError,OSError,subprocess.SubprocessError,TimeoutError) as exc:
                detail=log["attempts"][-1]
                detail["render_error"]=str(exc)[:350]
                detail["error_type"]=type(exc).__name__
                if isinstance(exc,subprocess.TimeoutExpired):
                    # patch_master rolls back and removes temporary frames.
                    # Preserve deadline evidence independently of command length.
                    detail["timeout_seconds"]=round(exc.timeout,2)
                    detail["render_error"]=f"{exc.cmd[0]} exceeded {exc.timeout:.1f}s during native correction"
                log.update(result="rejected",failure_reason="native_regeneration_failed",final_sha256=sha(out/"short.mp4"))
                save_log(out,log)
                raise
            events=revised
    log.update(result="rejected",final_sha256=sha(out/"short.mp4"));save_log(out,log)
    raise SemanticFailure(rows)

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("output"))
    p.add_argument("--seconds",type=int,default=480)
    p.add_argument("--probe",action="store_true")
    args=p.parse_args()
    if args.probe:raise SystemExit(probe(args.out))
    recover_and_audit(args.out,seconds=args.seconds)


"""Compile timed speech into Blender action tracks, then rasterize every frame."""
import json
import math
import os
import shutil
from pathlib import Path
import struct
import subprocess
from itertools import groupby
from subject_media import matches, PREFIX, render_insert
from documentary import SOURCES, cut_plan, film, LOOKUP, subject as specific_subject


def _action_cues(words, storyboard=()):
    from narration_actions import build
    actions = build(words)
    planned = {(cue["index"], cue["kind"]): cue for cue in storyboard}
    for cue in actions:
        generated = planned.get((cue["index"], cue["kind"]))
        if generated:
            cue["target"] = generated["target"]
            cue["object_id"] = generated["object_id"]
            cue["context"] = generated["context"]
    return actions


def _attach_actions(cut, actions, fps):
    cues = [cue for cue in actions
            if cut["first"] <= math.ceil(cue["at"] * fps) < cut["stop"]]
    if cues:
        cut["actions"] = cues
    return cut


def _motion_plan(events, fps=24):
    from episode_generator import PROPS
    from tech_scenes import SETS
    subjects = {word.rstrip("s"): key for key, nouns in PROPS.items() for word in nouns}
    subjects.update(driver="vehicle", traffic="road", rainfall="water", runoff="water",
                    flooding="water", charging="power", paid="money")
    shots = [e for e in events if e["shot"] == "real_world"]
    bridge = any(w in ("bridge", "bridges") for e in shots for w, _ in e["spoken"])
    previous = None
    from reaction import storyboard
    reaction_plan = storyboard(events)
    for i,e in enumerate(events):
        if e["shot"] != "real_world":
            continue
        action_cues = _action_cues(e.get("spoken", []), e.get("storyboard_actions", []))
        # A device interaction remains a specialized UI shot unless it narrates
        # multiple infrastructure entities; in that case stage the actual transfer.
        from entity_world import mentions
        kinds={kind for _,kind in mentions(" ".join(w for w,_ in e.get("spoken",[])))}
        infrastructure={"server","resolver","database","replica","cache","router","queue","model"}
        if e.get("adaptive"):
            first,stop=math.ceil(e["start"]*fps),math.ceil(e["end"]*fps)
            if stop>first:
                yield dict(subject="adaptive",model=True,adaptive=True,first=first,stop=stop,
                    at=e["start"],words=e["spoken"],actions=e["adaptive_actions"],
                    camera=e["native_camera"],native_primary=e["native_primary"],
                    native_variant=e.get("native_variant","auto"),repair_attempt=e.get("correction_attempt",0),
                    adaptive_entities=e["adaptive_entities"],adaptive_environment=e["adaptive_environment"],
                    illustrates=" and ".join(r["name"] for r in e["adaptive_entities"]))
            previous=None
            continue
        if e.get("editorial_native"):
            first,stop=math.ceil(e["start"]*fps),math.ceil(e["end"]*fps)
            if stop>first:
                base=dict(subject=e["prop"],model=True,first=first,stop=stop,at=e["at"],
                          words=e["spoken"],actions=action_cues,
                          camera=e.get("native_camera") or ("detail" if e.get("cinematic_hero") else "tracking"),
                          native_primary=e.get("native_primary"),native_context=e.get("native_context",[]),
                          illustrates=e.get("native_label") or " and ".join(sorted(kinds)) or e["prop"])
                # Establish a recognizable product before its first real
                # transfer, then reveal the destination ON the spoken verb.
                # Never split inside the entity name or into a flash cut.
                from cinematic_policy import PRODUCTS
                transfer=next((a for a in action_cues if a["kind"] in {"send","confirm"}
                    and first+18<=math.ceil(a["at"]*fps)<=stop-18),None)
                if i==0 and e.get("native_primary") in PRODUCTS and transfer and len(kinds)>=2:
                    split=math.ceil(transfer["at"]*fps)
                    hero=dict(base,stop=split,camera="detail",native_context=[])
                    hero["words"]=[w for w in e["spoken"] if math.ceil(w[1]*fps)<split]
                    hero["actions"]=[a for a in action_cues if math.ceil(a["at"]*fps)<split]
                    rest=dict(base,first=split,at=transfer["at"],camera="tracking")
                    rest["words"]=[w for w in e["spoken"] if math.ceil(w[1]*fps)>=split]
                    rest["actions"]=[a for a in action_cues if math.ceil(a["at"]*fps)>=split]
                    yield hero
                    yield rest
                else:
                    yield base
            previous=None
            continue
        if i in reaction_plan and not (kinds & infrastructure and len(kinds)>1):
            first, stop = (math.ceil(e[k]*fps) for k in ("start","end"))
            if stop>first:
                yield dict(subject="reaction", model=True, first=first, stop=stop,
                           words=e["spoken"], actions=action_cues, **reaction_plan[i])
            previous = None
            continue
        words = e["spoken"]
        if e.get("context_plan"):
            rows=e["context_plan"]
            first,stop=math.ceil(e["start"]*fps),math.ceil(e["end"]*fps)
            model_cuts=[]
            for j,row in enumerate(rows):
                a=first if j==0 else math.ceil(row["at"]*fps)
                b=stop if j+1==len(rows) else math.ceil(rows[j+1]["at"]*fps)
                if b>a:
                    cut=dict(subject=row["scene"],model=True,first=a,stop=b,at=row["at"],
                             illustrates=row["evidence"],camera=row.get("camera"),
                             objects=row.get("objects",[]),entity_specs=row.get("entity_specs",[]),environment=row.get("environment",row["scene"]),
                             words=[[w,t] for w,t in words if a<=math.ceil(t*fps)<b])
                    model_cuts.append(_attach_actions(cut,action_cues,fps))
            from cinematic_storyboard import contextual_cuts
            yield from contextual_cuts(model_cuts,words,action_cues,fps,all_families=True)
            previous=None
            continue
        # Recognize local technology phrases even if the script model missed them.
        # Longer exact phrases take precedence over single-word components.
        terms = set(e.get("subjects", ())) | (SETS.keys() - {"glasses"})
        e = dict(e, subjects=sorted(terms))
        candidates=[(specific_subject(words,i) or (subjects.get(w.rstrip("s")) if w not in LOOKUP else None))
                    for i,(w,_) in enumerate(words)]
        for i,key in matches(words,e.get("subjects",[])).items():
            candidates[i]=key
        subject = next((c for c in candidates if c), e["prop"])
        if bridge and subject in ("vehicle", "water", "road"):
            subject = "bridge"
        # Prefer the meaning of the spoken clause over a repeated product noun.
        # Context sets are illustrative, and do not assert a particular legal outcome.
        local_cuts=[]
        for cut in cut_plan(e, subject, fps, subjects):
            key = cut["subject"]
            if key.startswith(PREFIX) and key[len(PREFIX):] in SETS:
                cut["illustrates"] = key[len(PREFIX):]
                cut["subject"] = SETS[cut["illustrates"]]
                cut["model"] = True
            # Keep the camera moving across neighboring shots of the same object.
            # Preserve each cut and its own verb timing for the audit.
            if (previous and previous["stop"]==cut["first"] and
                    previous["subject"]==cut["subject"] and cut.get("model")):
                cut["camera_start"]=previous.get("camera_start",previous["first"])
            previous=cut
            local_cuts.append(_attach_actions(cut,action_cues,fps))
        from cinematic_storyboard import contextual_cuts
        # Extra context anchors also apply when the local AI is unavailable.
        yield from contextual_cuts(local_cuts,words,action_cues,fps)


def motion_plan(events, fps=24):
    from cinematic_storyboard import continuity
    # A production episode retains state even across an architecture/footage
    # insert. Independent regression episodes can explicitly namespace it.
    events=list(events)
    def scoped():
        for cut in _motion_plan(events,fps):
            event=next((e for e in events if math.ceil(e["start"]*fps)<=cut["first"]<
                        math.ceil(e["end"]*fps)),{})
            if event.get("scene_id"):
                cut["event_id"]=event["scene_id"]
            cut["continuity_id"]=event.get("continuity_id","episode")
            if event.get("theme"):
                cut["theme"]=event["theme"]
            cut["event_spoken"]=event.get("spoken",cut.get("words",[]))
            if event.get("editorial"):cut["editorial"]=True
            yield cut
    yield from continuity(scoped())


def verify_motion(bake, shots, *, entity_world=False):
    """Inspect world transforms independently of camera motion and encoding."""
    with bake.open("rb") as stream:
        objects, frames = struct.unpack("ii",stream.read(8))
        if frames != sum(s["stop"]-s["first"] for s in shots) or objects < 1:
            raise ValueError("Bad Blender frame manifest")
        for _ in range(objects):
            stream.seek(16,1)  # RGB, gloss
            triangles, = struct.unpack("i",stream.read(4))
            stream.seek(36*triangles,1)
        for shot in shots:
            first = None
            moved = False
            count = shot["stop"]-shot["first"]
            for _ in range(count):
                stream.seek(52,1)  # camera and focal length
                transforms = stream.read(objects*48)
                if len(transforms) != objects*48:
                    raise ValueError("Truncated animation")
                if first is None:
                    first = transforms
                moved |= transforms != first
            if count > 1 and not moved and not entity_world:
                raise ValueError(f"Camera-only motion at frame {shot['first']}")


def preview_schedule(shots,world,fps):
    """Evaluate absolute pose times, including every trace and semantic sample."""
    from rendered_semantics import preview_samples
    from frame_partition import action_checkpoints
    checkpoints=set()
    for action in world["actions"]:
        checkpoints.update(action_checkpoints(action))
    result=[]
    for shot in shots:
        first,stop=shot["first"],shot["stop"]
        frames={first,stop-1,first+(stop-first)//2,(first+stop-1)//2}
        frames.update(f for f,_,_ in preview_samples(shot,fps))
        frames.update(f for f in checkpoints if first<=f<stop)
        result.append(sorted(frames))
    return result


def preview_keys(shots,world,fps,settings,actions):
    """Run-local reuse only. Changes to the shared scene invalidate every shot."""
    from hashlib import sha256
    from rendered_semantics import preview_samples
    def digest(data):
        return sha256(json.dumps(data,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    shared=digest([world,fps,settings,actions,shots[0].get("theme")])
    return {frame:(shared,index,digest(shot),frame) for index,shot in enumerate(shots)
            for frame,_,_ in preview_samples(shot,fps)}


def _render_groups(plan, folder, src, exe, fps, records, encoder, native_preview, native_config=None, ai_session=None,
                   *, partition=None, pre_rendered=False, deadline=None, preview_cache=None):
    if partition is not None and (not native_config or encoder or ai_session or native_preview or pre_rendered):
        raise ValueError("Frame partitions require native CPU rendering only")
    if pre_rendered and (not native_config or not encoder or ai_session or native_preview):
        raise ValueError("Pre-rendered frames require a native master")
    offsets={}
    partition_rows=[]
    from entity_world import compile_world, FAMILIES
    use_graph=bool(native_config or native_preview)
    worlds=compile_world(plan,fps) if use_graph else {}
    if worlds:
        (folder/"entity-worlds.json").write_text(json.dumps(worlds,indent=2))
    routes={(r["first"],r["stop"],r["scope"]):r for r in ai_session.routes
            if r["backend"]=="wan"} if ai_session else {}
    def group_key(shot):
        scope=shot.get("continuity_id","episode")
        key=(shot["first"],shot["stop"],scope)
        if key in routes: return ("generated:"+str(shot["first"]),scope)
        prop=shot["subject"]
        return ("entity_world" if use_graph and prop in FAMILIES else prop,
                shot.get("continuity_id","episode"))
    for group_index, ((prop, scope), group) in enumerate(groupby(plan,key=group_key)):
        track = folder/"track.json"
        shots = list(group)
        print(f"Native scene group {group_index+1}: {prop}, {sum(s['stop']-s['first'] for s in shots)} timeline frames",flush=True)
        render_prop=prop
        recipe=None
        if prop.startswith("generated:"):
            if len(shots)!=1 or encoder is None:
                raise ValueError("Generated shot must have its own output stream")
            row=routes[(shots[0]["first"],shots[0]["stop"],scope)]
            clip=ai_session.render(row)
            subprocess.run(["ffmpeg","-nostdin","-v","error","-i",clip,
                "-map","0:v:0","-frames:v",str(row["stop"]-row["first"]),
                "-pix_fmt","rgb24","-f","rawvideo","pipe:1"],stdout=encoder.stdin,check=True)
            continue
        if prop.startswith(PREFIX):
            if not records or prop not in records:
                raise ValueError("Unverified visual insert")
            record=records[prop]
            length=sum(s["stop"]-s["first"] for s in shots)
            if "recipe" in record:
                from assembly import segment, studio_command
                import hashlib
                source=folder/record["file"]
                if hashlib.sha256(source.read_bytes()).hexdigest()!=record["sha256"]:
                    raise ValueError("Blender track changed after verification")
                if native_preview or native_config and (encoder or partition is not None):
                    from assembly import validate
                    recipe=validate(record["recipe"])
                    render_prop="assembly"
                else:
                    part=folder/"active.bin"
                    first=offsets.get(prop,0)
                    segment(source,first,length,part)
                    offsets[prop]=first+length
                    if encoder:
                        subprocess.run(studio_command(part),stdout=encoder.stdin,check=True)
                    continue
            else:
                if encoder:
                    render_insert(folder,record,length,fps,encoder.stdin)
                continue
        if prop in SOURCES:
            if encoder:
                film(folder,prop,sum(s["stop"]-s["first"] for s in shots),fps,encoder.stdin)
            continue
        actions = list({(cue["at"],cue["kind"],cue["object_id"]):cue
                        for shot in shots for cue in shot.get("actions",[])}.values())
        actions.sort(key=lambda cue:(cue["at"],cue["index"]))
        # Preserve prior cues when the same environment returns after a cut.
        # Relative object transforms derive from the original absolute speech clock.
        first=shots[0]["first"]
        origin=shots[0].get("scene_origin",first)
        previous_actions=[cue for old in plan if origin<=old["first"]<first and old["subject"]==prop and old.get("continuity_id","episode")==scope
                          for cue in old.get("actions",[])]
        actions=sorted({(c["at"],c["kind"],c["object_id"]):c
                        for c in previous_actions+actions}.values(),key=lambda c:(c["at"],c["index"]))
        native_dir=None
        if native_config and (encoder or partition is not None):
            native_dir=folder/("native-group-%04d"%group_index)
            if not pre_rendered:
                native_dir.mkdir()
        # Only the persistent graph has complete action-state coverage. Sample
        # quiet frames there; all other renderers remain native every frame.
        sample_world=worlds.get(scope) if prop=="entity_world" else None
        stride=native_config.get("quiet_stride",1) if native_config and sample_world else 1
        sample_indices=None
        if native_dir and stride>1:
            from hosted_render import sample_offsets
            sample_indices=sample_offsets(shots,sample_world,stride)
        length=sum(s["stop"]-s["first"] for s in shots)
        expected=sample_indices if sample_indices is not None else list(range(length))
        if partition is not None:
            index,count=partition
            from frame_partition import partition_offsets
            sample_indices=partition_offsets(expected,index,count)
            partition_rows.append(dict(group=group_index,offsets=sample_indices))
            if not sample_indices:
                native_dir.rmdir()
                continue
        if not pre_rendered:
            schedule=None
            native_schedule=None
            trace_owner=bool(prop=="entity_world" and (partition is None or partition[0]==0))
            if partition is not None and sample_world and sample_world.get("adaptive"):
                from frame_partition import native_pose_schedule
                native_schedule=native_pose_schedule(shots,sample_world,sample_indices,include_trace=trace_owner)
                print(f"Native partition: {len(sample_indices)} pixel frames; {sum(map(len,native_schedule))} absolute poses (previously {length})",flush=True)
            if prop=="entity_world" and native_preview in (True,"midpoint") and not encoder and not native_config and worlds[scope].get("adaptive"):
                schedule=preview_schedule(shots,worlds[scope],fps)
                print(f"Blender preview: evaluating {sum(map(len,schedule))} absolute poses including action checkpoints",flush=True)
            keys={}
            reused=[]
            if schedule is not None and preview_cache is not None:
                keys=preview_keys(shots,worlds[scope],fps,preview_settings(),actions)
                for frame,key in keys.items():
                    if key in preview_cache:
                        (folder/f"preview-{frame:06d}.png").write_bytes(preview_cache[key])
                        reused.append(frame)
                print(f"Preflight: rechecking {len(reused)} unchanged PNGs, rendering {len(keys)-len(reused)}",flush=True)
            track.write_text(json.dumps(dict(reused_previews=reused,shots=shots, fps=fps, plan=plan, actions=actions,preview_schedule=schedule,native_pose_schedule=native_schedule,
                                         theme=shots[0].get("theme"),
                                         native_preview=native_preview,recipe=recipe,
                                         preview_render=preview_settings() if native_preview else None,
                                         entity_world=worlds.get(scope) if prop=="entity_world" else None,
                                         entity_trace=str(folder/("entity-trace-%04d.json"%group_index)) if trace_owner else None,
                                         native_render=dict(native_config, directory=str(native_dir), sample_indices=sample_indices,
                                                            deadline=deadline,checkpoint=partition is not None)
                                         if native_dir else None)))
            bake = folder/"world.bin"
            threads=max(1,min(4,len(os.sched_getaffinity(0)) if hasattr(os,"sched_getaffinity") else os.cpu_count() or 2))
            # The hosted worker allocates the runner's actual CPU count rather
            # than starting excessive competing Blender processes.
            if os.environ.get("GITHUB_ACTIONS")=="true":
                threads=min(threads,4)
            else:
                threads=min(threads,2)
            command=["blender","-b","-t",str(threads),"--python-exit-code","1","--python",
                     src/"real_world_scene.py","--",render_prop,track,bake]
            if partition is not None:
                from native_checkpoint import run_native_group,FrameCheckpoint
                process_attempts=run_native_group(command,deadline)
                checkpoint=FrameCheckpoint(json.loads(track.read_text())).complete()
                partition_rows[-1]["recovery"]=dict(checkpoint,process_attempts=process_attempts)
            else:
                subprocess.run(command,check=True,
                               timeout=max(1,deadline-__import__("time").monotonic()) if deadline else None)
            pose_schedule=native_schedule if native_schedule is not None else schedule
            manifest=shots if pose_schedule is None else [dict(first=0,stop=len(frames)) for frames in pose_schedule]
            verify_motion(bake,manifest,entity_world=prop=="entity_world")
            if keys:
                preview_cache.clear()
                for frame,key in keys.items():
                    preview_cache[key]=(folder/f"preview-{frame:06d}.png").read_bytes()
        if partition is not None or pre_rendered:
            wanted=set(sample_indices if partition is not None else expected)
            actual={int(p.stem.split("-")[-1]) for p in native_dir.glob("frame-*.png")}
            if wanted!=actual:
                raise ValueError("Incomplete or overlapping distributed native frames")
        if encoder:
            if native_dir:
                length=sum(s["stop"]-s["first"] for s in shots)
                if sample_world and native_config["profile"]=="hosted":
                    from hosted_render import expand_sequence
                    expand_sequence(native_dir,shots,sample_world,stride,
                                    folder/("native-samples-%04d.json"%group_index),
                                    size=(native_config["width"],native_config["height"]))
                elif native_config.get("quality_contract"):
                    raise ValueError("HD master requires persistent native scene evidence")
                if len(list(native_dir.glob("frame-*.png")))!=length:
                    raise ValueError("Incomplete native Blender frame sequence")
                subprocess.run(["ffmpeg","-nostdin","-v","error","-framerate",str(fps),
                    "-start_number","0","-i",native_dir/"frame-%06d.png",
                    "-frames:v",str(length),*([] if native_config.get("quality_contract") else
                    ["-vf","scale=1080:1920:flags=lanczos"]),
                    "-pix_fmt","rgb24","-f","rawvideo","pipe:1"],stdout=encoder.stdin,check=True)
                shutil.rmtree(native_dir)
            else:
                subprocess.run([exe,bake],stdout=encoder.stdin,check=True)
    return partition_rows


def native_settings():
    """Bound native rendering costs, keep final aspect ratio and allow full HD."""
    profile=os.environ.get("SCALEWORLD_RENDER_PROFILE","balanced").lower()
    if profile not in {"balanced","hosted","premium"}:
        raise ValueError("Unknown native render profile")
    premium=profile=="premium"
    hosted=profile=="hosted"
    width=int(os.environ.get("SCALEWORLD_NATIVE_WIDTH","1080" if premium or hosted else "540"))
    samples=int(os.environ.get("SCALEWORLD_NATIVE_SAMPLES","32" if premium else "12" if hosted else "8"))
    engine=os.environ.get("SCALEWORLD_NATIVE_ENGINE","CYCLES" if premium else "EEVEE").upper()
    if premium and (width!=1080 or samples<32):
        raise ValueError("Premium render requires native 1080 width and at least 32 samples")
    if width not in (180,360,540,720,1080) or not 1<=samples<=128 or engine not in ("CYCLES","EEVEE"):
        raise ValueError("Invalid native world renderer settings")
    device=os.environ.get("SCALEWORLD_CYCLES_DEVICE","CPU").upper()
    backend=os.environ.get("SCALEWORLD_CYCLES_BACKEND","CUDA").upper()
    diagnostic=hosted and os.environ.get("SCALEWORLD_LOCAL_DIAGNOSTIC")=="1" and os.environ.get("GITHUB_ACTIONS")!="true"
    denoise=os.environ.get("SCALEWORLD_CYCLES_DENOISE","1" if hosted or premium else "0")=="1"
    if hosted and not diagnostic and (width!=1080 or samples<12 or (engine=="CYCLES" and not denoise)):
        raise ValueError("Hosted production requires native 1080x1920, at least 12 samples and Cycles denoising")
    if hosted and device!="CPU":
        raise ValueError("Hosted profile uses standard CPU runner only")
    if device not in {"CPU","GPU"} or backend not in {"CUDA","OPTIX","HIP","METAL","ONEAPI"}:
        raise ValueError("Invalid Cycles device")
    return dict(profile=profile,width=width,height=width*16//9,samples=samples,engine=engine,device=device,gpu_backend=backend,
                quiet_stride=2 if diagnostic else 1,
                denoise=denoise,quality_contract="native-hd-v1" if hosted and not diagnostic else None)


def preview_settings():
    """Bound preview cost while preserving the actual scene/camera/materials.

    Software EEVEE shader initialization can dominate a tiny preview on CPU
    runners. Use lightweight CPU Cycles here; the final native EEVEE master
    remains independently audited at the same representative timestamps.
    """
    settings=native_settings()
    samples=min(8,max(4,settings["samples"])) if settings["engine"]=="CYCLES" else 6
    return dict(settings,width=180,height=320,engine="CYCLES",device="CPU",samples=samples,denoise=True)


def render_world_clip(out, events, fps=24, records=None, native_preview=False,
                      native_preview_only=False, renderer="native", visual_backend="native", pre_rendered=False):
    folder = (out / "world-plates").resolve()
    folder.mkdir(exist_ok=True)
    src = Path(__file__).resolve().parent
    exe = folder / "world"
    plan = list(motion_plan(events, fps))
    if not plan:
        raise ValueError("No world frames")
    if renderer not in ("native","legacy"):
        raise ValueError("Unsupported world renderer")
    if visual_backend not in {"native","hybrid"}:
        raise ValueError("Unsupported visual backend")
    ai_session=None
    if visual_backend=="hybrid":
        if renderer!="native" or native_preview or native_preview_only:
            raise ValueError("Hybrid video requires a full native master")
        from video_ai import decorate, Session
        routes=decorate(plan,fps)
        # Preflight the entire local GPU workload before generation.
        ai_session=Session(folder/"generated",routes,fps)
    native_config=native_settings() if renderer=="native" and not native_preview_only else None
    if renderer=="legacy" and not native_preview_only:
        subprocess.run(["g++","-std=c++17","-O3",src/"world.cpp","-o",exe],check=True)
    (folder/"motion.json").write_text(json.dumps(plan,indent=2))
    (folder/"renderer.json").write_text(json.dumps(dict(renderer=renderer,
        native=native_config, preview_only=native_preview_only,visual_backend=visual_backend),indent=2))
    total = sum(s["stop"]-s["first"] for s in plan)
    if native_preview_only:
        _render_groups(plan,folder,src,exe,fps,records,None,native_preview)
    else:
        with subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24",
            "-s","1080x1920","-r",str(fps),"-i","pipe:0","-an","-c:v","libx264",
            "-preset","veryfast","-crf","12","-pix_fmt","yuv420p","-threads","2",
            out/"real-world.mp4"],stdin=subprocess.PIPE) as encoder:
            _render_groups(plan,folder,src,exe,fps,records,encoder,native_preview,native_config,ai_session,
                           pre_rendered=pre_rendered)
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("World encode failed")
        count = subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
            "-show_entries","stream=nb_frames","-of","csv=p=0",out/"real-world.mp4"])
        if int(count) != total:
            raise ValueError("Incomplete animated world stream")
        if native_config and native_config.get("profile")=="hosted":
            from hosted_render import verify_evidence
            verify_evidence(folder)
        if ai_session:
            ai_session.finish()
            from video_ai import verify_manifest
            verify_manifest(folder/"generated",plan)
    audit_video=out/"real-world.mp4"
    audit_plan=plan
    audit_fps=fps
    if native_preview:
        import shutil
        preview_dir=folder/"native-preview"
        preview_dir.mkdir(exist_ok=True)
        for i,shot in enumerate(plan):
            middle=shot["first"]+(shot["stop"]-shot["first"]-(1 if native_preview=="midpoint" else 0))//2
            source=folder/("preview-%06d.png"%middle)
            if not source.is_file():
                raise ValueError("Missing Blender native preview at frame "+str(middle))
            shutil.copyfile(source,preview_dir/("%05d.png"%i))
        audit_video=folder/"native-preview.mp4"
        subprocess.run(["ffmpeg","-y","-v","error","-framerate","1","-i",
            preview_dir/"%05d.png","-vf","scale=224:398:flags=lanczos","-c:v","libx264",
            "-pix_fmt","yuv420p",audit_video],check=True)
        audit_plan=[dict(shot,first=i,stop=i+1,actions=[],original_midpoint=(shot["first"]+shot["stop"]-(1 if native_preview=="midpoint" else 0))//2) for i,shot in enumerate(plan)]
        audit_fps=1
    # Audit the actual encoded stream, not merely the storyboard or source mesh.
    from rendered_semantics import audit
    review=audit(audit_video,audit_plan,audit_fps,folder/"semantic-audit.json")
    if ai_session and any(row.get("visual_backend")=="wan" and row["review_required"] for row in review):
        raise ValueError("Generated B-roll failed rendered-frame semantic review")

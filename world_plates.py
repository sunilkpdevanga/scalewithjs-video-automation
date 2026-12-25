"""Compile timed speech into Blender action tracks, then rasterize every frame."""
import json
import math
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


def motion_plan(events, fps=24):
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
        if i in reaction_plan:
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
            for j,row in enumerate(rows):
                a=first if j==0 else math.ceil(row["at"]*fps)
                b=stop if j+1==len(rows) else math.ceil(rows[j+1]["at"]*fps)
                if b>a:
                    cut=dict(subject=row["scene"],model=True,first=a,stop=b,at=row["at"],
                             illustrates=row["evidence"],
                             words=[[w,t] for w,t in words if a<=math.ceil(t*fps)<b])
                    yield _attach_actions(cut,action_cues,fps)
            previous=None
            continue
        # Recognize local technology phrases even if the script model missed them.
        # Longer exact phrases take precedence over single-word components.
        terms = set(e.get("subjects", ())) | (SETS.keys() - {"glasses"})
        e = dict(e, subjects=sorted(terms))
        candidates=[specific_subject(words,i) if w in LOOKUP else subjects.get(w.rstrip("s"))
                    for i,(w,_) in enumerate(words)]
        for i,key in matches(words,e.get("subjects",[])).items():
            candidates[i]=key
        subject = next((c for c in candidates if c), e["prop"])
        if bridge and subject in ("vehicle", "water", "road"):
            subject = "bridge"
        # Prefer the meaning of the spoken clause over a repeated product noun.
        # Context sets are illustrative, and do not assert a particular legal outcome.
        contextual = {"privacy","legal","retail"}
        for cut in cut_plan(e, subject, fps, subjects):
            spoken = " " + " ".join(w for w,_ in cut["words"]) + " "
            context = next((term for term in sorted(SETS,key=len,reverse=True)
                            if SETS[term] in contextual and " "+term+" " in spoken),None)
            if context:
                cut["subject"] = PREFIX + context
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
            yield _attach_actions(cut,action_cues,fps)


def verify_motion(bake, shots):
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
            if count > 1 and not moved:
                raise ValueError(f"Camera-only motion at frame {shot['first']}")


def _render_groups(plan, folder, src, exe, fps, records, encoder, native_preview):
    offsets={}
    for prop, group in groupby(plan, key=lambda s:s["subject"]):
        track = folder/"track.json"
        shots = list(group)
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
                part=folder/"active.bin"
                first=offsets.get(prop,0)
                segment(source,first,length,part)
                offsets[prop]=first+length
                if encoder:
                    subprocess.run(studio_command(part),stdout=encoder.stdin,check=True)
            elif encoder:
                render_insert(folder,record,length,fps,encoder.stdin)
            continue
        if prop in SOURCES:
            if encoder:
                film(folder,prop,sum(s["stop"]-s["first"] for s in shots),fps,encoder.stdin)
            continue
        actions = list({(cue["at"],cue["kind"],cue["object_id"]):cue
                        for shot in shots for cue in shot.get("actions",[])}.values())
        actions.sort(key=lambda cue:(cue["at"],cue["index"]))
        track.write_text(json.dumps(dict(shots=shots, fps=fps, plan=plan, actions=actions,
                                         native_preview=native_preview)))
        bake = folder/"world.bin"
        subprocess.run(["blender","-b","-t","2","--python-exit-code","1","--python",
                        src/"real_world_scene.py","--",prop,track,bake],check=True)
        verify_motion(bake, shots)
        if encoder:
            subprocess.run([exe,bake],stdout=encoder.stdin,check=True)


def render_world_clip(out, events, fps=24, records=None, native_preview=False,
                      native_preview_only=False):
    folder = (out / "world-plates").resolve()
    folder.mkdir(exist_ok=True)
    src = Path(__file__).resolve().parent
    exe = folder / "world"
    plan = list(motion_plan(events, fps))
    if not plan:
        raise ValueError("No world frames")
    if not native_preview_only:
        subprocess.run(["g++","-std=c++17","-O3",src/"world.cpp","-o",exe],check=True)
    (folder/"motion.json").write_text(json.dumps(plan,indent=2))
    total = sum(s["stop"]-s["first"] for s in plan)
    if native_preview_only:
        _render_groups(plan,folder,src,exe,fps,records,None,native_preview)
    else:
        with subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24",
            "-s","1080x1920","-r",str(fps),"-i","pipe:0","-an","-c:v","libx264",
            "-preset","ultrafast","-crf","14","-pix_fmt","yuv420p","-threads","2",
            out/"real-world.mp4"],stdin=subprocess.PIPE) as encoder:
            _render_groups(plan,folder,src,exe,fps,records,encoder,native_preview)
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("World encode failed")
        count = subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
            "-show_entries","stream=nb_frames","-of","csv=p=0",out/"real-world.mp4"])
        if int(count) != total:
            raise ValueError("Incomplete animated world stream")
    audit_video=out/"real-world.mp4"
    audit_plan=plan
    audit_fps=fps
    if native_preview:
        import shutil
        preview_dir=folder/"native-preview"
        preview_dir.mkdir(exist_ok=True)
        for i,shot in enumerate(plan):
            middle=shot["first"]+(shot["stop"]-shot["first"]-1)//2
            source=folder/("preview-%06d.png"%middle)
            if not source.is_file():
                raise ValueError("Missing Blender native preview at frame "+str(middle))
            shutil.copyfile(source,preview_dir/("%05d.png"%i))
        audit_video=folder/"native-preview.mp4"
        subprocess.run(["ffmpeg","-y","-v","error","-framerate","1","-i",
            preview_dir/"%05d.png","-vf","scale=224:398:flags=lanczos","-c:v","libx264",
            "-pix_fmt","yuv420p",audit_video],check=True)
        audit_plan=[dict(shot,first=i,stop=i+1) for i,shot in enumerate(plan)]
        audit_fps=1
    # Audit the actual encoded stream, not merely the storyboard or source mesh.
    from rendered_semantics import audit
    audit(audit_video,audit_plan,audit_fps,folder/"semantic-audit.json")

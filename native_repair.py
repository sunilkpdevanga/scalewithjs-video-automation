"""Targeted CPU Blender recovery for an already encoded adaptive master.

An immutable original render manifest is retained. Replacement frames are
re-rendered in the original absolute-time world, with the same entity state,
theme and native render settings. Only rejected scene ranges are replaced.
"""
import copy
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import time
from runner_resources import cpu_threads,pipeline_threads

POLICY="native-scene-repair-v1"

def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"))

def fingerprint(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def load(folder):
    path=folder/"native-repairs.json"
    return json.loads(path.read_text()) if path.exists() else None

def shots_map(plan):
    result={}
    for shot in plan:
        key=shot.get("event_id")
        if not isinstance(key,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}",key) or key in result or not shot.get("adaptive"):
            raise ValueError("Native repair requires one adaptive cut per scene")
        result[key]=shot
    return result

def validate_transition(before,after,ids):
    """Only presentation changes are permitted. Speech, identity and interactions
    cannot be altered to make an audit easier to pass."""
    old,new=shots_map(before),shots_map(after)
    if list(old)!=list(new) or not ids or not set(ids)<=set(old):
        raise ValueError("Invalid native repair scope")
    editable={"camera","composition","native_primary","native_variant","repair_attempt"}
    for eid,s in old.items():
        t=new[eid]
        if eid not in ids:
            if s!=t:raise ValueError("Native repair modified an accepted cut")
        else:
            if s==t or {k:v for k,v in s.items() if k not in editable}!={k:v for k,v in t.items() if k not in editable}:
                raise ValueError("Native repair changed spoken timing, identity, or action evidence")
    return old,new

def plan_for(out,events,changed):
    from world_plates import motion_plan
    from entity_world import compile_world
    folder=out/"world-plates"
    before=json.loads((folder/"motion.json").read_text())
    after=json.loads(canonical(list(motion_plan(events))))
    ids=[c["event_id"] for c in changed]
    _,new=validate_transition(before,after,ids)
    worlds=json.loads((folder/"entity-worlds.json").read_text())
    compiled=compile_world(copy.deepcopy(after),24)
    from hosted_render import verify_worlds
    try:
        verify_worlds(compiled,worlds)
    except ValueError as exc:
        raise ValueError("Native repair would change an already rendered persistent world") from exc
    return before,after,worlds,new

def render_clip(out,work,shot,world,config,full_plan,deadline,target):
    """Render every changed frame at the original master quality, not a preview."""
    from world_plates import verify_motion
    from branding import SIGNATURE
    from visual_recovery import time_left,run
    from entity_world import compile_world
    from PIL import Image
    out=out.resolve();work=work.resolve();target=target.resolve()
    render_dir=work/f"{shot['event_id']}-{shot.get('repair_attempt',0)}"
    render_dir.mkdir()
    # Rehydrate deterministic camera-focus and entity IDs before asking Blender.
    complete=copy.deepcopy(full_plan);compile_world(complete,24)
    hydrated=next(s for s in complete if s["event_id"]==shot["event_id"])
    n=shot["stop"]-shot["first"]
    track=render_dir/"track.json";bake=render_dir/"world.bin"
    track.write_text(json.dumps(dict(shots=[hydrated],fps=24,plan=complete,
        actions=hydrated.get("actions",[]),theme=hydrated.get("theme"),
        native_preview=False,entity_world=world,native_render=dict(config,directory=str(render_dir),sample_indices=list(range(n))))))
    src=Path(__file__).resolve().parent
    print(f"Native regeneration {shot['event_id']}: {n} frames at {config['width']}x{config['height']}",flush=True)
    try:
        run(["blender","-b","-t",str(cpu_threads()),"--python-exit-code","1","--python",
        str(src/"real_world_scene.py"),"--","entity_world",str(track),str(bake)],deadline)
    except subprocess.TimeoutExpired:
        saved=len(list(render_dir.glob("frame-*.png")))
        print(f"Repair timeout for {shot['event_id']}: {saved}/{n} frame files. Restoring original video.",flush=True)
        raise
    verify_motion(bake,[hydrated],entity_world=True)
    paths=sorted(render_dir.glob("frame-*.png"))
    if [p.name for p in paths]!=[f"frame-{j:06d}.png" for j in range(n)]:
        raise ValueError("Native repair produced an incomplete frame sequence")
    hashes=[]
    for p in paths:
        with Image.open(p) as image:
            if image.size!=(config["width"],config["height"]):raise ValueError("Native repair resolution mismatch")
            image.verify()
        hashes.append(digest(p))
    first=shot["first"]
    vf=(f"scale=1080:1920:flags=lanczos,settb=1/24,setpts=N+{first},"
        f"ass={out.resolve()/'master.ass'},settb=1/24,setpts=N,{SIGNATURE}")
    decode,encode=pipeline_threads()
    run(["ffmpeg","-y","-v","error","-threads",str(decode),"-framerate","24","-i",str(render_dir/"frame-%06d.png"),
        "-frames:v",str(n),"-vf",vf,"-an","-c:v","libx264","-threads",str(encode),"-preset","veryfast",
        "-crf","15","-pix_fmt","yuv420p","-r","24",str(target)],deadline)
    return dict(event_id=shot["event_id"],first=first,stop=shot["stop"],native_frames=n,
        native_size=[config["width"],config["height"]],frames_sha256=hashes,
        clip_sha256=digest(target),shot_sha256=fingerprint(shot))

def verify(folder,final_plan,worlds,config):
    """Verify the immutable first-pass sampling contract plus every patch's
    exact scope, frame inventory, configuration and master hash chain."""
    ledger=load(folder)
    if ledger is None:return final_plan
    if ledger.get("policy")!=POLICY or ledger.get("world_sha256")!=fingerprint(worlds) or ledger.get("config")!=config:
        raise ValueError("Native repair world or settings changed")
    base=ledger["base_plan"];previous=base
    last_master=ledger["original_master_sha256"]
    valid_hash=lambda v:isinstance(v,str) and re.fullmatch(r"[a-f0-9]{64}",v)
    if not valid_hash(last_master):raise ValueError("Missing original native master digest")
    attempts=ledger.get("attempts",[])
    if not 1<=len(attempts)<=3:raise ValueError("Invalid native repair attempt count")
    original_audio=None
    for attempt in attempts:
        current=attempt["plan"];rows=attempt["scenes"]
        ids=[r["event_id"] for r in rows]
        if len(set(ids))!=len(ids):raise ValueError("Repeated repaired scene")
        _,new=validate_transition(previous,current,ids)
        for row in rows:
            shot=new[row["event_id"]];n=shot["stop"]-shot["first"]
            if (row.get("first")!=shot["first"] or row.get("stop")!=shot["stop"] or row.get("native_frames")!=n
                or row.get("native_size")!=[config["width"],config["height"]]
                or row.get("shot_sha256")!=fingerprint(shot) or len(row.get("frames_sha256",[]))!=n
                or not all(valid_hash(h) for h in row["frames_sha256"]) or not valid_hash(row.get("clip_sha256"))):
                raise ValueError("Incomplete actual native repair frame evidence")
        if attempt.get("input_sha256")!=last_master or not valid_hash(attempt.get("output_sha256")):
            raise ValueError("Native repair master hash chain is broken")
        if not valid_hash(attempt.get("audio_packets_sha256")):
            raise ValueError("Missing repaired master audio packet evidence")
        if original_audio is None:original_audio=attempt["audio_packets_sha256"]
        elif original_audio!=attempt["audio_packets_sha256"]:raise ValueError("Native repair audio hash chain changed")
        last_master=attempt["output_sha256"];previous=current
    if previous!=final_plan or last_master!=digest(folder.parent/"short.mp4"):
        raise ValueError("Native repair manifest does not match final master")
    if audio_hash(folder.parent/"short.mp4",time.monotonic()+45)!=original_audio:
        raise ValueError("Final native master audio differs from the repair ledger")
    return base

def audio_hash(path,deadline):
    # Hash encoded AAC packets, rather than timestamps/duration alone.
    from visual_recovery import time_left
    data=subprocess.check_output(["ffmpeg","-v","error","-i",str(path),"-map","0:a:0","-c","copy",
        "-f","hash","-hash","sha256","-"],timeout=time_left(deadline)).decode().strip()
    if not data.startswith("SHA256=") or not re.fullmatch(r"[a-f0-9]{64}",data[7:]):
        raise ValueError("Could not verify original audio packets")
    return data[7:]

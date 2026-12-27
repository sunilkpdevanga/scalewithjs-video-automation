"""Distributed native frame rendering for independent GitHub-hosted CPU jobs.

Every worker receives the same narrated timeline, scene graph, absolute
clock and renderer settings. Workers render disjoint native offsets, never
independent storyboards; final assembly validates their exact union.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import time
from frame_partition import DEFAULT_RENDER_WORKERS,worker_count,partition_offsets,matrix_outputs


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def state_for(out):
    return json.loads((out/"prepared-state.json").read_text())


def check_world_roundtrip(state):
    """Reject a non-replayable plan before launching any Blender workers."""
    from world_plates import motion_plan
    from entity_world import compile_world
    from hosted_render import verify_worlds
    plan=list(motion_plan(state["events"],24))
    if not any(s.get("adaptive") for s in plan):
        return
    persisted=json.loads(json.dumps(plan,allow_nan=False))
    worlds=json.loads(json.dumps(compile_world(plan,24),allow_nan=False))
    verify_worlds(compile_world(persisted,24),worlds)


def verify_skin_bundle(folder):
    """Workers are offline. All pinned human material variants must travel together."""
    from skin_texture import manifest,valid
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Missing or unsafe skin texture directory")
    files=[]
    for item in manifest():
        path=folder/item["file"]
        if path.is_symlink() or not valid(path,item):
            raise ValueError("Missing or changed native skin texture: "+path.name)
        files.append(path)
    return files


def pack_worker_input(out,artifact,*,require_skin=False):
    """Copy only the immutable narrated plan and verified native asset records.

    Assembler retains the complete prepared artifact (audio, captions, previews
    and audit evidence). Native workers consume the original state bytes and
    the exact media files referenced under world-plates, never the audio or
    unreferenced preview assets.
    """
    state_path=out/"prepared-state.json"
    if state_path.is_symlink() or not state_path.is_file():
        raise ValueError("Unsafe prepared state")
    state=state_for(out)
    records=state["records"]
    if not isinstance(records,dict):
        raise ValueError("Invalid native asset records")
    folder=out/"world-plates"
    files={}
    for record in records.values():
        name,sha=record["file"],record["sha256"]
        if (not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_.-]+",name)
                or name.startswith(".") or not isinstance(sha,str)
                or not re.fullmatch(r"[a-f0-9]{64}",sha)):
            raise ValueError("Unsafe native asset record")
        path=folder/name
        if folder.is_symlink() or path.is_symlink() or not path.is_file() or digest(path)!=sha:
            raise ValueError("Native asset is missing or changed")
        files[name]=sha
    skins=out/"skin-textures"
    textures=verify_skin_bundle(skins) if require_skin or skins.exists() else []
    artifact.mkdir(exist_ok=False)
    if textures:
        target=artifact/"skin-textures"
        target.mkdir()
        for path in textures:
            shutil.copyfile(path,target/path.name)
        verify_skin_bundle(target)
    shutil.copyfile(state_path,artifact/state_path.name)
    if digest(artifact/state_path.name)!=digest(state_path):
        raise ValueError("Prepared state changed during packaging")
    if files:
        target=artifact/"world-plates"
        target.mkdir()
        for name,sha in files.items():
            shutil.copyfile(folder/name,target/name)
            if digest(target/name)!=sha:
                raise ValueError("Native asset changed during packaging")
    size=sum(p.stat().st_size for p in artifact.rglob("*") if p.is_file())
    total=sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"Native worker input: {size:,} bytes vs {total:,} bytes complete preparation",flush=True)
    return size


def has_world(state):
    return any(e["shot"]=="real_world" for e in state["events"])


def configuration(out):
    from world_plates import native_settings
    native=native_settings()
    if native["profile"]!="hosted" or native["device"]!="CPU":
        raise ValueError("Parallel workers require the hosted CPU profile")
    return dict(state_sha256=digest(out/"prepared-state.json"),native=native)


def frame_paths(rows):
    names=[]
    seen=set()
    for row in rows:
        group=row["group"]
        if type(group) is not int or not 0<=group<=9999 or group in seen:
            raise ValueError("Invalid distributed group manifest")
        seen.add(group)
        if any(type(i) is not int or not 0<=i<=999999 for i in row["offsets"]):
            raise ValueError("Invalid distributed offsets")
        names.extend(f"native-group-{group:04d}/frame-{i:06d}.png" for i in row["offsets"])
    if len(set(names))!=len(names):
        raise ValueError("Duplicate distributed frame offsets")
    return names


def recovery_summary(rows):
    """Reject missing/fabricated recovery counts before a shard can merge."""
    from native_checkpoint import MAX_ATTEMPTS
    attempts=0
    reused=0
    for row in rows:
        frames=len(row["offsets"])
        recovery=row.get("recovery")
        if not frames:
            if recovery is not None:raise ValueError("Unexpected empty native checkpoint")
            continue
        if (not isinstance(recovery,dict) or type(recovery.get("attempts")) is not int
                or type(recovery.get("process_attempts")) is not int
                or not 1<=recovery["attempts"]<=recovery["process_attempts"]<=MAX_ATTEMPTS
                or type(recovery.get("native_frames")) is not int or recovery["native_frames"]!=frames
                or type(recovery.get("reused_frames")) is not int or not 0<=recovery["reused_frames"]<=frames
                or recovery["attempts"]==1 and recovery["reused_frames"]!=0):
            raise ValueError("Invalid native checkpoint recovery manifest")
        attempts+=recovery["process_attempts"]-1
        reused+=recovery["reused_frames"]
    return dict(retried_groups=attempts,reused_native_frames=reused)


def worker_seconds(slot,now):
    """Reserve 45 minutes for merge, final audit and publication in the original slot."""
    from datetime import datetime,timezone,timedelta
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}-\d{2}(?:-manual-[1-9][0-9]*)?",slot):
        raise ValueError("Missing worker release slot")
    start=datetime.strptime(slot[:13],"%Y-%m-%d-%H").replace(tzinfo=timezone(timedelta(hours=5,minutes=30)))
    remaining=int((start+timedelta(hours=4)-now).total_seconds())-45*60
    if now<start or remaining<=0:
        raise ValueError("No time for native render and audit in this slot")
    return min(100*60,remaining)

def render_partition(out,index,count):
    from world_plates import motion_plan,_render_groups
    partition_offsets([],index,count)
    state=state_for(out)
    if not has_world(state) or state["visual_backend"]!="native":
        raise ValueError("No native scene partition to render")
    config=configuration(out)
    folder=(out/"world-plates").resolve()
    folder.mkdir(exist_ok=True)
    plan=list(motion_plan(state["events"],24))
    start=time.monotonic()
    import os
    deadline=None
    if os.environ.get("GITHUB_ACTIONS")=="true":
        from datetime import datetime,timezone
        verify_skin_bundle(out/"skin-textures")
        seconds=worker_seconds(state["topic"]["slot"],datetime.now(timezone.utc))
        print(f"Native render ceiling {seconds}s including scene setup, retaining merge and audit time",flush=True)
        deadline=start+seconds
    rows=_render_groups(plan,folder,Path(__file__).resolve().parent,folder/"world",24,
        state["records"],None,False,config["native"],partition=(index,count),deadline=deadline)
    paths=frame_paths(rows)
    files={name:digest(folder/name) for name in paths}
    if set(files)!={str(p.relative_to(folder)) for p in folder.glob("native-group-*/frame-*.png")}:
        raise ValueError("Unexpected worker frame inventory")
    # Bind the worker's final frame digest to the digest committed by
    # Blender immediately after the successful render. No post-checkpoint
    # substitution is accepted even if the file is a valid PNG.
    from native_checkpoint import LEDGER
    for row in rows:
        if not row["offsets"]:continue
        directory=f"native-group-{row['group']:04d}"
        saved=json.loads((folder/directory/LEDGER).read_text())["frames"]
        actual={str(i):files[f"{directory}/frame-{i:06d}.png"] for i in row["offsets"]}
        if saved!=actual:raise ValueError("Native frame changed after checkpoint")
    traces={}
    if index==0:
        traces={p.name:digest(p) for p in folder.glob("entity-trace-*.json")}
    else:
        for p in folder.glob("entity-trace-*.json"):
            p.unlink()
    recovery=recovery_summary(rows)
    report=dict(index=index,count=count,groups=rows,frames=files,traces=traces,
                seconds=round(time.monotonic()-start,2),**recovery,**config)
    (folder/f"shard-{index}.json").write_text(json.dumps(report,indent=2))
    print(f"Worker {index+1}/{count}: {len(files)} native frames in {report['seconds']}s; "
          f"{recovery['retried_groups']} retried groups, {recovery['reused_native_frames']} recovered pixels",flush=True)
    return report


def stage_partition(out,report,artifact):
    """Stage an explicit directory; artifact path flattening cannot drop the group."""
    folder=out/"world-plates"
    artifact.mkdir(exist_ok=False)
    for name in [*report["frames"],*report["traces"],f"shard-{report['index']}.json"]:
        target=artifact/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.move(str(folder/name),target)


def merge(out,shards,count):
    """Require every worker, exact plan/settings, disjoint offsets and file hashes."""
    count=worker_count(count)
    expected=configuration(out)
    reports={}
    files={}
    traces={}
    groups={}
    for path in shards.glob("*/shard-*.json"):
        report=json.loads(path.read_text())
        i=report["index"]
        if (type(i) is not int or not 0<=i<count or i in reports or report["count"]!=count
                or path.name!=f"shard-{i}.json"
                or any(report.get(k)!=v for k,v in expected.items())):
            raise ValueError("Inconsistent distributed render manifest")
        names=set(frame_paths(report["groups"]))
        recovery=recovery_summary(report["groups"])
        if any(report.get(k)!=v for k,v in recovery.items()):
            raise ValueError("Native checkpoint recovery totals are inconsistent")
        if names!=set(report["frames"]):
            raise ValueError("Incomplete distributed frame inventory")
        reports[i]=report
        for row in report["groups"]:
            groups.setdefault(row["group"],{})[i]=row["offsets"]
        for name,sha in report["frames"].items():
            source=path.parent/name
            if name in files or not source.is_file() or digest(source)!=sha:
                raise ValueError("Duplicate, missing or changed native frame")
            files[name]=source
        for name,sha in report["traces"].items():
            if i!=0 or not re.fullmatch(r"entity-trace-[0-9]{4}\.json",name):
                raise ValueError("Unexpected worker trace")
            source=path.parent/name
            if not source.is_file() or digest(source)!=sha:
                raise ValueError("Changed entity trace")
            traces[name]=source
    if set(reports)!=set(range(count)):
        raise ValueError("Missing distributed render worker")
    # Each worker should have exactly its share of the ordered union. The
    # final world assembler independently recomputes expected native offsets.
    for g,partitions in groups.items():
        if set(partitions)!=set(range(count)):
            raise ValueError("Missing native group partition")
        union=sorted(x for part in partitions.values() for x in part)
        if any(partitions[i]!=union[i::count] for i in range(count)):
            raise ValueError("Incorrect native frame partition")
    folder=out/"world-plates"
    folder.mkdir(exist_ok=True)
    sources={**files,**traces}
    if any((folder/name).exists() for name in sources):
        raise ValueError("Unsafe duplicate merge target")
    for name,source in sources.items():
        target=folder/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.move(str(source),target)
    stats=dict(workers=count,native_frames=len(files),worker_seconds=
               [reports[i]["seconds"] for i in range(count)])
    stats["worker_compute_minutes"]=round(sum(stats["worker_seconds"])/60,3)
    stats["slowest_worker_seconds"]=max(stats["worker_seconds"])
    stats["worker_frames"]=[len(reports[i]["frames"]) for i in range(count)]
    stats["retried_groups"]=sum(r["retried_groups"] for r in reports.values())
    stats["reused_native_frames"]=sum(r["reused_native_frames"] for r in reports.values())
    stats["verified_disjoint_frames"]=True
    (out/"parallel-performance.json").write_text(json.dumps(stats,indent=2))
    print(f"Merged {stats['native_frames']} native frames from {count} CPU workers",flush=True)
    return stats


def finish(out,shards,count):
    from director import finish_direct
    state=state_for(out)
    distributed=has_world(state)
    if distributed:
        stats=merge(out,shards,count)
        print("Worker render durations:",stats["worker_seconds"],flush=True)
    start=time.monotonic()
    finish_direct(out,state,pre_rendered=distributed)
    print(f"Assemble and encode: {time.monotonic()-start:.1f}s",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("operation",choices=["has-world","matrix","pack-input","shard","finish"])
    p.add_argument("--out",type=Path,default=Path("output"))
    p.add_argument("--worker",type=int,default=0)
    p.add_argument("--count",type=worker_count,default=DEFAULT_RENDER_WORKERS)
    p.add_argument("--shards",type=Path,default=Path("shards"))
    p.add_argument("--artifact",type=Path)
    a=p.parse_args()
    if a.operation=="has-world":
        state=state_for(a.out)
        if has_world(state):
            check_world_roundtrip(state)
        print(str(has_world(state)).lower())
    elif a.operation=="matrix":
        print(matrix_outputs(a.count))
    elif a.operation=="pack-input":
        if not a.artifact:p.error("pack-input requires --artifact")
        pack_worker_input(a.out,a.artifact,require_skin=True)
    elif a.operation=="shard":
        report=render_partition(a.out,a.worker,a.count)
        if a.artifact:
            stage_partition(a.out,report,a.artifact)
    else:
        finish(a.out,a.shards,a.count)

"""CPU-aware native frame sampling for a standard GitHub-hosted Linux runner.

Every frame is still posed by Blender; expensive image rendering is reduced
only between noncritical frames. No interpolation crosses a camera cut, action
onset, settling interval, or object visibility transition.
"""
import json
from pathlib import Path


def sample_offsets(shots, world, stride=2):
    if stride not in {1,2}:
        raise ValueError("Hosted frame sampling stride must be 1 or 2")
    result=[]
    offset=0
    actions=world.get("actions",[]) if world else []
    appearances={e["first_frame"] for e in world.get("entities",[])} if world else set()
    if world and world.get("adaptive"):
        appearances.update(f["frame"] for s in shots for f in s.get("entity_focus",[]))
    for shot in shots:
        first,stop=shot["first"],shot["stop"]
        if stop<=first: raise ValueError("Empty shot")
        from native_screen import checkpoints
        beats=checkpoints(shot)
        for frame in range(first,stop):
            critical=(any(f-2<=frame<=f+8 for f in beats) or frame in {first,stop-1} or not world or stride==1 or
                any(a["frame"]-1<=frame<=a["end"]+(4 if world and world.get("adaptive") else 1) for a in actions) or
                any(abs(frame-f)<=1 for f in appearances))
            if critical or (frame-first)%stride==0:
                result.append(offset+frame-first)
        offset+=stop-first
    return result


def expand_sequence(directory, shots, world, stride, report, size=None):
    """Recover exact 24-fps delivery; only quiet intermediate images are blended.

    Blending is intentionally bounded to a one-frame gap with both neighbors
    from the same shot. Native action frame samples are never fabricated.
    """
    from PIL import Image
    from concurrent.futures import ThreadPoolExecutor
    from runner_resources import cpu_threads
    directory=Path(directory)
    expected=set(sample_offsets(shots,world,stride))
    total=sum(s["stop"]-s["first"] for s in shots)
    native={int(p.stem.split("-")[-1]) for p in directory.glob("frame-*.png")}
    if native!=expected:
        raise ValueError("CPU-native sampled frame manifest mismatch")
    def validate_frame(i):
        with Image.open(directory/f"frame-{i:06d}.png") as im:
            if im.size!=tuple(size):
                raise ValueError("Native frame dimensions differ from render contract")
            im.verify()

    def interpolate(i):
        left=directory/f"frame-{i-1:06d}.png"
        right=directory/f"frame-{i+1:06d}.png"
        with Image.open(left) as a,Image.open(right) as b:
            if a.size!=b.size: raise ValueError("Native rendered frame dimensions differ")
            frame=Image.blend(a.convert("RGB"),b.convert("RGB"),.5)
            frame.save(directory/f"frame-{i:06d}.png",compress_level=1)

    synthesized=[i for i in range(total) if i not in expected]
    if any(i-1 not in expected or i+1 not in expected for i in synthesized):
        raise ValueError("Unsafe noncritical frame interpolation gap")
    # Each task reads immutable native neighbors and writes a distinct path.
    # Finish all verification before allowing even a single interpolation.
    with ThreadPoolExecutor(max_workers=cpu_threads()) as pool:
        if size:
            for _ in pool.map(validate_frame,sorted(native)): pass
        for _ in pool.map(interpolate,synthesized): pass
    record=dict(total_frames=total,native_frames=len(native),interpolated_frames=len(synthesized),
                native_offsets=sorted(native),interpolated_offsets=synthesized,
                policy="native-all-frames" if stride==1 else "native-on-actions-and-cuts; one-frame blend only on quiet motion")
    if size:record["native_size"]=list(size)
    Path(report).write_text(json.dumps(record,indent=2))
    return record


def check_projection(durations,remaining,seconds_left):
    """After initial shader compilation, reject an evidently unfinishable
    worker early instead of silently reducing native dimension/frame quality.
    Allow 35% margin for faster later poses and scene complexity changes."""
    from statistics import median
    if len(durations)<4 or remaining<=0:return None
    pace=median(durations[-3:])
    projection=pace*remaining
    if projection>seconds_left*1.35:
        raise RuntimeError(f"Native HD render cannot fit worker budget: {remaining} frames, "
                           f"{pace:.2f}s/frame, estimated {projection/60:.1f} min versus {seconds_left/60:.1f} min remaining")
    return projection

def camera_direction(composition, subject, index, progress, multiple):
    """Intentional shot design with bounded zoom and smooth change."""
    u=max(0,min(1,progress))
    ease=u*u*(3-2*u)
    if multiple:
        return dict(angle=.20-.40*ease,distance=1-.08*ease,height=.26)
    # Establish, close detail and tracking are visually distinct, while
    # preserving the same actual object positions in the persistent world.
    if subject=="silicon":
        return dict(angle=-.46+.70*ease,distance=.96-.11*ease,height=.46)
    if composition=="detail":
        return dict(angle=(-.30 if index%2 else .30)+(.22 if index%2 else -.22)*ease,
                    distance=.93-.10*ease,height=.21)
    if composition=="tracking":
        return dict(angle=-.38+.70*ease,distance=.99,height=.24)
    if composition=="medium":
        return dict(angle=.16-.32*ease,distance=.97-.04*ease,height=.28)
    return dict(angle=(.30 if index%2==0 else -.28)+(-.44 if index%2==0 else .46)*ease,
                distance=1-.1*ease,height=.32)


def verify_worlds(compiled,stored):
    """Compare persisted JSON types strictly, including all timestamps and IDs."""
    def canonical(value):
        return json.dumps(value,sort_keys=True,allow_nan=False,separators=(",",":"))
    if canonical(compiled)!=canonical(stored):
        raise ValueError("Adaptive native world manifest differs from narration")


def verify_evidence(folder):
    """Recompute the native-sampling contract from the retained scene graph."""
    from itertools import groupby
    from entity_world import FAMILIES
    folder=Path(folder)
    renderer=json.loads((folder/"renderer.json").read_text())
    native=renderer.get("native") or {}
    if native.get("profile")!="hosted":
        return []
    stride=native.get("quiet_stride")
    hd=native.get("quality_contract")=="native-hd-v1"
    if renderer.get("visual_backend")!="native" or native.get("device")!="CPU" or stride not in (1,2):
        raise ValueError("Invalid standard-hosted render settings")
    if hd and (stride!=1 or native.get("width")!=1080 or native.get("height")!=1920
               or native.get("samples",0)<12 or native.get("engine") not in ("CYCLES","EEVEE")
               or native.get("engine")=="CYCLES" and not native.get("denoise")):
        raise ValueError("Invalid full-resolution native master settings")
    plan=json.loads((folder/"motion.json").read_text())
    worlds_path=folder/"entity-worlds.json"
    worlds=json.loads(worlds_path.read_text()) if worlds_path.exists() else {}
    if (folder/"native-repairs.json").exists():
        from native_repair import verify
        plan=verify(folder,plan,worlds,native)
    if any(s.get("adaptive") for s in plan):
        # Persisted manifest precedes Blender's graph compilation. Rebuild
        # exact focus frames for the independent merge/release verification.
        from entity_world import compile_world
        compiled=compile_world(plan,24)
        verify_worlds(compiled,worlds)
    reports=[]
    def key(shot):
        prop=shot["subject"]
        return ("entity_world" if prop in FAMILIES else prop,shot.get("continuity_id","episode"))
    for index,((prop,scope),group) in enumerate(groupby(plan,key=key)):
        shots=list(group)
        if prop!="entity_world": continue
        world=worlds.get(scope)
        if not world:
            raise ValueError("Missing hosted episode state graph")
        expected=sample_offsets(shots,world,stride)
        total=sum(s["stop"]-s["first"] for s in shots)
        report=json.loads((folder/f"native-samples-{index:04d}.json").read_text())
        interpolation=sorted(set(range(total))-set(expected))
        if (report.get("native_offsets")!=expected or report.get("interpolated_offsets")!=interpolation
            or report.get("total_frames")!=total or report.get("native_frames")!=len(expected)
            or report.get("interpolated_frames")!=len(interpolation)):
            raise ValueError("Hosted native/action frame evidence is inconsistent")
        if hd and (report.get("native_size")!=[1080,1920] or report.get("policy")!="native-all-frames" or interpolation):
            raise ValueError("Missing full-resolution, every-frame render evidence")
        reports.append(report)
    if len(list(folder.glob("native-samples-*.json")))!=len(reports):
        raise ValueError("Unexpected hosted sample report")
    return reports

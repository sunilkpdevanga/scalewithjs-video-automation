"""Shared limits and absolute pose schedules for standard CPU runner shards."""
import json
import re

# GitHub Free permits up to twenty concurrently running standard hosted jobs.
# A lower repository setting is useful where remaining included minutes matter.
MAX_RENDER_WORKERS = 20
DEFAULT_RENDER_WORKERS = MAX_RENDER_WORKERS


def worker_count(value):
    if isinstance(value,str):
        if not re.fullmatch(r"[1-9][0-9]*",value):
            raise ValueError("Render workers must be an integer from 1 to 20")
        value=int(value)
    if type(value) is not int or not 1<=value<=MAX_RENDER_WORKERS:
        raise ValueError("Render workers must be an integer from 1 to 20")
    return value


def worker_matrix(count):
    return {"worker":list(range(worker_count(count)))}


def matrix_outputs(count):
    count=worker_count(count)
    return f"worker_count={count}\nworker_matrix={json.dumps(worker_matrix(count),separators=(',',':'))}"


def partition_offsets(expected,index,count):
    count=worker_count(count)
    if type(index) is not int or not 0<=index<count:
        raise ValueError("Invalid worker index")
    return expected[index::count]


def action_checkpoints(action):
    start,end=action["frame"],action["end"]
    frames={start-1,start,(start+end)//2,end}
    if action.get("walk_vector") or action.get("grasp"):
        frames.update(start+round((end-start)*q) for q in (.125,.25,.375,.625,.75,.875))
    return frames


def native_pose_schedule(shots,world,sample_indices,*,include_trace=False):
    """For a persistent adaptive world, evaluate only assigned pixel frames,
    cut boundaries, and (on worker zero) all required action/joint evidence.

    Pixel offsets are group-relative; scene state/camera remain on the
    original absolute frame clock. No native pixels are synthesized.
    """
    if not world.get("adaptive"):
        raise ValueError("Sparse native poses require an adaptive world")
    length=sum(s["stop"]-s["first"] for s in shots)
    if (not sample_indices or any(type(i) is not int or not 0<=i<length for i in sample_indices)
            or len(set(sample_indices))!=len(sample_indices)):
        raise ValueError("Invalid native pixel offsets")
    samples=set(sample_indices)
    trace=set()
    if include_trace:
        for action in world["actions"]:
            trace.update(action_checkpoints(action))
    rows=[]
    offset=0
    for shot in shots:
        first,stop=shot["first"],shot["stop"]
        if stop<=first:raise ValueError("Invalid native shot span")
        frames={first,stop-1}
        frames.update(first+i-offset for i in samples if offset<=i<offset+stop-first)
        frames.update(f for f in trace if first<=f<stop)
        rows.append(sorted(frames))
        offset+=stop-first
    return rows

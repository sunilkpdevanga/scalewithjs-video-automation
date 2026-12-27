"""Cheap script-to-native compatibility check before voice or Blender work.

The times below are synthetic planning indices, never presented as measured
audio or frame evidence. The director still recompiles against actual TTS times
and must pass the existing real-image quality gates.
"""
from director import tokens

def plan_beats(lines, topic):
    from adaptive_storyboard import compile_episode, validate_events, occurrences, GENERIC
    from entity_world import compile_world
    from visual_recovery import assign_cuts
    events=[]
    for i,line in enumerate(lines):
        start=i*10.
        words=tokens(line)
        if not words:raise ValueError("Animation contract: empty beat")
        spoken=[[w,start+.1+j*8/max(1,len(words))] for j,w in enumerate(words)]
        events.append(dict(scene_id=f"script-{i:03d}",start=start,end=start+10,
            at=start,spoken=spoken,shot="real_world",prop="adaptive",label="Technology",
            detail="Mechanism",color="FFE363",theme="midnight teal"))
    grounded=sum(any(r["name"] not in GENERIC and r["kind"]!="custom" for r in occurrences(e["spoken"])) for e in events)
    if grounded < (len(events)+1)//2:
        raise ValueError("Animation contract: too few beats name supported native subjects")
    planned=compile_episode(events,topic,infer=None)
    validate_events(planned)
    worlds=compile_world(assign_cuts(planned),24)
    actions=[a for w in worlds.values() for a in w["actions"]]
    actionable=sum(bool(e["adaptive_actions"]) for e in planned)
    if actionable < max(2,len(events)//3) or len(actions)<3:
        raise ValueError("Animation contract: too few grounded, animatable actions")
    if not any(a["actor"]!=a["target"] for a in actions):
        # A mechanical explanation may legitimately animate one actor.
        if not any(a["kind"] in {"rotate","charge","discharge","walk","drive","open","close","assemble","disassemble"} for a in actions):
            raise ValueError("Animation contract: no directed interaction or physical state change")
    return dict(policy="native-beat-contract-v1",beats=len(events),grounded_beats=grounded,
                actionable_beats=actionable,actions=len(actions))


def check_editorial_cuts(episode):
    """Exercise the same word-trigger splitter, at a representative speech rate."""
    from director import timeline
    from editorial_sync import align
    from adaptive_storyboard import compile_episode, validate_events
    from entity_world import compile_world
    from visual_recovery import assign_cuts
    words=tokens(" ".join(s[2] for s in episode["scenes"]))
    cues=[(0,len(words)*.34,[(i*.34,(i+1)*.34,w) for i,w in enumerate(words)])]
    cuts=timeline(cues,len(words)*.34,episode["rules"])
    counts={}
    for arm in ("balanced","brisk"):
        events=align(cuts,cues,len(words)*.34,arm)
        for i,event in enumerate(events):event["scene_id"]=f"contract-{i:03d}"
        events=compile_episode(events,episode,infer=None)
        validate_events(events)
        world=compile_world(assign_cuts(events),24)
        if not any(w["actions"] for w in world.values()):
            raise ValueError("Animation contract: editorial cuts lost all actions")
        counts[arm]=len(events)
    return counts

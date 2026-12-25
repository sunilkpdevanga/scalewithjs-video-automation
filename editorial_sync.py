"""Narration-clock editing and sound cue contract for autonomous CPU episodes.

No arbitrary cuts between words of a named concept. Every transition is anchored
to a spoken word; semantic emphasis happens inside shots, not at a fixed beat rate.
"""
import copy
import json
import math

POLICY="editorial-sync-v1"
FPS=24
RATE=48000

def spoken(cues):
    from director import tokens
    return [(w,float(a)) for _,_,group in cues for a,_,word in group for w in tokens(word)]

def align(events,cues,duration,edit_arm="balanced"):
    """Use actual trigger onsets and bound long, unchanging compositions."""
    from mechanism_visual import mentions,RELATIONS,norm
    from content_optimization import EDIT_ARMS
    if edit_arm not in EDIT_ARMS:raise ValueError("Unknown editorial pacing treatment")
    words=spoken(cues)
    aligned=copy.deepcopy(events)
    # A rule boundary can accidentally fall inside a technical name. Repair
    # it using the global word clock before any per-scene extraction.
    inside={}
    for m in mentions(words):
        for j in range(m["index"]+1,m["index"]+len(m["evidence"].split())):
            inside[words[j][1]]=m["at"]
    starts=[0.]+[inside.get(float(e["at"]),float(e["at"])) for e in aligned[1:]]
    if any(b<=a for a,b in zip(starts,starts[1:])):
        starts=[0.]+[float(e["at"]) for e in aligned[1:]]
    for i,e in enumerate(aligned):
        e["start"]=starts[i]
        e["end"]=starts[i+1] if i+1<len(starts) else float(duration)
    result=[]
    for e in aligned:
        local=[(w,t) for w,t in words if e["start"]<=t<e["end"]]
        if not local:raise ValueError("Unspoken editorial scene")
        # Preserve contiguous multiword entities. Prefer concept/action onsets
        # near 2–3 seconds; never produce a flash cut merely to hit a cadence.
        entities=mentions(local)
        blocked={j for m in entities for j in range(m["index"]+1,m["index"]+len(m["evidence"].split()))}
        anchors={m["index"] for m in entities}|{i for i,(w,_) in enumerate(local) if norm(w) in RELATIONS}
        starts=[e["start"]]
        while True:
            opening=starts[-1]<.001
            limit=(3.0 if edit_arm=="brisk" else 3.5) if opening else (3.4 if edit_arm=="brisk" else 4.0)
            if e["end"]-starts[-1]<=limit:break
            preferred=1.90 if opening else 2.15 if edit_arm=="brisk" else 2.5
            options=[(j,t) for j,(_,t) in enumerate(local) if j not in blocked and
                     starts[-1]+1.35<=t<=min(starts[-1]+limit-.25,e["end"]-1.15)]
            if not options:break
            j,t=min(options,key=lambda v:(v[0] not in anchors,abs(v[1]-starts[-1]-preferred)))
            starts.append(t)
        for a,b in zip(starts,starts[1:]+[e["end"]]):
            row=copy.deepcopy(e)
            row.update(start=a,end=b,at=a,spoken=[[w,t] for w,t in local if a<=t<b],
                       editorial=True,edit_arm=edit_arm)
            if not row["spoken"]:raise ValueError("Empty editorial scene")
            result.append(row)
    if sum(len(e["spoken"]) for e in result)!=len(words):
        raise ValueError("Editorial lost individual spoken words")
    return result

def sound_cues(events):
    """Actual action words and content-bearing shot starts on one shared clock.

    Cues are independent of a chosen renderer, so visual recovery can preserve
    narration and the mixed soundtrack. Closely spaced cues are intentionally
    consolidated into one soft accent, not a distracting effect per syllable.
    """
    from mechanism_visual import RELATIONS,norm,NEGATION
    from narration_actions import classify
    candidates=[]
    for e in events:
        if not e.get("editorial"):continue
        words=e["spoken"]
        if words and e["start"]>0:
            candidates.append(dict(at=words[0][1],kind="transition",word=words[0][0],event_id=e["scene_id"]))
        for i,(word,at) in enumerate(words):
            if set(norm(w) for w,_ in words[max(0,i-3):i])&NEGATION:continue
            relation=RELATIONS.get(norm(word))
            action=classify(word)
            # Prefer the same mechanism vocabulary used for actual graphics.
            if not relation and not action:continue
            candidates.append(dict(at=at,kind=(relation or action).lower(),word=word,event_id=e["scene_id"]))
    candidates.sort(key=lambda c:(c["at"],c["kind"]=="transition"))
    chosen=[]
    for c in candidates:
        if chosen and c["at"]-chosen[-1]["at"]<.22:
            # A meaningful action supersedes a nearby generic transition.
            if chosen[-1]["kind"]=="transition" and c["kind"]!="transition":chosen.pop()
            else:continue
        c.update(visual_frame=math.ceil(c["at"]*FPS),audio_sample=round(c["at"]*RATE))
        chosen.append(c)
    return chosen

def write_report(out,events,voice_samples):
    plan=sound_cues(events)
    report=dict(policy=POLICY,fps=FPS,sample_rate=RATE,voice_samples=voice_samples,
                word_count=sum(len(e["spoken"]) for e in events if e.get("editorial")),
                scenes=len(events),sound_cues=plan,
                max_audio_to_frame_ms=round(max((abs(c["visual_frame"]/FPS-c["audio_sample"]/RATE)*1000 for c in plan),default=0),4))
    (out/"editorial-sync.json").write_text(json.dumps(report,indent=2))
    return plan

def verify(out,events):
    report=json.loads((out/"editorial-sync.json").read_text())
    if report["policy"]!=POLICY or report["fps"]!=FPS or report["sample_rate"]!=RATE:
        raise ValueError("Missing editorial clock")
    if report["sound_cues"]!=sound_cues(events) or report["max_audio_to_frame_ms"]>1000/FPS+.1:
        raise ValueError("Editorial audio/visual cue clock mismatch")
    if report["word_count"]!=sum(len(e["spoken"]) for e in events if e.get("editorial")) or report["scenes"]!=len(events):
        raise ValueError("Editorial scene/word coverage mismatch")
    if any(c["audio_sample"]>=report["voice_samples"] for c in report["sound_cues"]):
        raise ValueError("Sound cue outside narration")
    if abs(report["voice_samples"]/RATE-events[-1]["end"])>.15:
        raise ValueError("Narration length differs from visual clock")
    return report

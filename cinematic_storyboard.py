"""Grounded visual beats and durable scene-state metadata.

A language model may suggest cuts, but it cannot suppress directly spoken
context changes. No generated Python, arbitrary asset paths or code is run.
"""
import math
from tech_scenes import GROUPS

# Contextual nouns and explicit phrases are stronger than repeated device names.
# Generic verbs ("stop", "order") alone do not imply a legal ruling.
CONTEXT_FAMILIES = {"privacy", "legal", "retail", "intrusion"}
CONTEXT_TERMS = {**{term: kind for kind in CONTEXT_FAMILIES for term in GROUPS[kind]},
                 "privacy concerns": "privacy", "privacy rules": "privacy",
                 "data collection": "privacy", "personal privacy": "privacy",
                 "court order": "legal", "legal order": "legal",
                 "court orders": "legal", "regulatory action": "legal",
                 "regulatory authority": "legal", "ordered to halt": "legal",
                 "ordered to stop": "legal", "halt sales": "retail",
                 "stop selling": "retail", "product launch": "retail",
                 "product availability": "retail"}


def spoken_context(words, all_families=False):
    """Yield exact (word index, set, evidence, timestamp) anchors."""
    tokens = [word.casefold() for word, _ in words]
    terms={**{term:kind for kind, phrases in GROUPS.items() for term in phrases}, **CONTEXT_TERMS} if all_families else CONTEXT_TERMS
    phrases = sorted(terms, key=lambda item: (-len(item.split()), item))
    i = 0
    while i < len(tokens):
        for phrase in phrases:
            parts = phrase.split()
            if tokens[i:i+len(parts)] == parts:
                yield dict(index=i, scene=terms[phrase], evidence=phrase,
                           at=words[i][1])
                i += len(parts)
                break
        else:
            i += 1


def contextual_cuts(cuts, words, actions, fps, all_families=False):
    """Split the underlying plan on contextual changes, not generic nouns.

    The opening retains its lead if no context has been spoken. Very short
    phrases stay in the active composition rather than causing a flash cut.
    """
    cuts = list(cuts)
    anchors = list(spoken_context(words,all_families))
    if not cuts or not anchors:
        return cuts
    first, stop = cuts[0]["first"], cuts[-1]["stop"]
    boundaries = {cut["first"]: (cut, False) for cut in cuts}
    for anchor in anchors:
        frame = math.ceil(anchor["at"] * fps)
        if first <= frame < stop:
            old=boundaries.get(frame,({},False))[0]
            retained=old if old.get("subject")==anchor["scene"] else {}
            boundaries[frame] = (dict(retained,subject=anchor["scene"], model=True,
                                      illustrates=anchor["evidence"], at=anchor["at"]), True)
    result = []
    min_frames = max(1, math.ceil(.36 * fps))
    for frame, (cut, context) in sorted(boundaries.items()):
        # Retain the context at the event's first frame if the utterance is
        # only a few frames later; otherwise avoid a sub-second flash.
        if frame != first and stop-frame < min_frames:
            continue
        if result and result[-1]["subject"] == cut["subject"]:
            continue
        if result and frame-result[-1]["first"] < min_frames:
            # No retroactive scene changes before the spoken word.
            if not context:
                continue
        result.append(dict(cut, first=frame))
    for i, shot in enumerate(result):
        shot["stop"] = result[i+1]["first"] if i+1 < len(result) else stop
        shot["words"] = [[w,t] for w,t in words if shot["first"] <= math.ceil(t*fps) < shot["stop"]]
        shot["actions"] = [cue for cue in actions if shot["first"] <= math.ceil(cue["at"]*fps) < shot["stop"]]
    return result


def continuity(plan):
    """Record stable identities and before/after state, including return cuts."""
    ledger = {}
    scene_origins = {}
    last_scope = None
    last_stop = None
    for shot in plan:
        if shot['stop']<=shot['first'] or (last_stop is not None and shot['first']<last_stop):
            raise ValueError('Overlapping or empty cinematic shot')
        last_stop=shot['stop']
        scope=shot.get("continuity_id","episode")
        if last_scope is not None and scope != last_scope:
            ledger.clear()
            scene_origins.clear()
        subject = shot["subject"]
        shot["scene_id"] = subject
        shot["scene_origin"] = scene_origins.setdefault(subject, shot["first"])
        shot["state_before"] = {key: dict(value) for key,value in ledger.items()}
        for cue in shot.get("actions", []):
            object_id = cue["object_id"]
            prior = ledger.get(object_id, {})
            ledger[object_id] = dict(state=cue.get("state") or prior.get("state"),
                                     kind=cue["kind"], at=cue["at"],
                                     target=cue["target"],
                                     interactions=prior.get("interactions",0)+1)
        shot["state_after"] = {key: dict(value) for key,value in ledger.items()}
        for key, prior in shot["state_before"].items():
            if key not in shot["state_after"] or shot["state_after"][key]["interactions"]<prior["interactions"]:
                raise ValueError("Cinematic object state continuity lost")
        # Alternate wide/medium/macro only where a real new context is shown.
        # Same-family neighboring shots retain one continuous camera path.
        shot["composition"] = shot.get("camera") or (
            "establish" if shot["scene_origin"] == shot["first"]
            else "detail" if shot.get("actions") else "medium")
        shot.setdefault("environment",subject)
        last_scope=scope
        yield shot

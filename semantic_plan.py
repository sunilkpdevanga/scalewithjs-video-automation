"""Complete semantic sampling plan for native and diagram scenes."""
import math
from mechanism_visual import evidence,mentions
from narration_actions import build

def cuts_for(events,fps=24):
    events=list(events)
    result=[]
    for i,e in enumerate(events):
        first=math.ceil(e["start"]*fps);stop=math.ceil(e["end"]*fps)
        if stop<=first:continue
        eid=e.get("scene_id",f"scene-{i:03d}")
        words=e.get("spoken",[])
        if e["shot"]=="real_world":
            for cut in e.get("cuts",[]):
                if not cut.get("words"):continue
                adaptive=cut.get("adaptive_entities",[])
                context=([w for neighbor in events[max(0,i-2):i+3] for w in neighbor.get("spoken",[])]
                         if adaptive else words or cut["words"])
                result.append(dict(cut,event_id=eid,semantic_kind="physical",
                    concepts=[r["name"] for r in adaptive] if adaptive else list(dict.fromkeys([m["id"] for m in mentions(cut["words"])]))[:4],
                    context_words=context))
        elif words:
            if e.get("topology")=="mechanism":
                concepts=evidence(e)
                kind="diagram"
                # The diagram's action evidence is generated only by grounded,
                # non-negated verb cues, timed independently of caption text.
                actions=[]
                for j,a in enumerate(e["mechanism"]["actions"]):
                    actions.append(dict(at=a["at"],kind=a["label"].lower(),target=a["target"],
                        object_id=a["target"],context=" ".join(w for w,_ in words)))
                if e.get("editorial"):
                    previous=None
                    for f in e["mechanism"]["focus"]:
                        if f["id"]==previous:continue
                        previous=f["id"]
                        if e["start"]+.18<=f["at"]<=e["end"]-.32 and all(not a["at"]-.31<=f["at"]<=a["at"]+1.3 for a in actions):
                            actions.append(dict(at=f["at"],kind="focus",target=f["id"],object_id=f["id"],
                                context=" ".join(w for w,_ in words)))
                            break
            elif e["shot"]=="architecture":
                from architecture import graph
                nodes,_=graph(e["topology"],e.get("props"))
                concepts=list(nodes)[:5];kind="diagram";actions=[]
            else:
                concepts=list(dict.fromkeys(m["id"] for m in mentions(words)))[:4]
                kind="physical";actions=build(words)
            # For diagrams the rendered labels are an independent subject
            # expectation, not a substitution of the narration with the plan.
            context=words
            if kind=="diagram":
                # Independent, actual neighboring narration for connective
                # clauses, not the entities requested by the storyboard.
                context=[w for neighbor in events[max(0,i-2):i+3] for w in neighbor.get("spoken",[])]
            result.append(dict(subject=("technical diagram" if kind=="diagram" else e["shot"]),
                illustrates=", ".join(concepts) if concepts else e.get("label",e["shot"]),
                first=first,stop=stop,words=words,actions=actions,
                event_id=eid,semantic_kind=kind,concepts=concepts,context_words=context,
                concept_roles={n["id"]:n["role"] for n in e.get("mechanism",{}).get("nodes",[])}))
    # Stored cuts precede Blender world compilation. Restore the same interaction clock for the encoded master.
    adaptive=[s for s in result if s.get("adaptive")]
    if adaptive:
        from entity_world import compile_world
        compile_world(adaptive,fps)
    return result

"""Narration-driven planning using local inference; never execute generated code."""
import math
from tech_scenes import GROUPS, SETS

def validate(rows, words, start, end):
    if not isinstance(rows,list) or not rows or len(rows)>len(words):
        raise ValueError("Invalid storyboard")
    result=[]
    for row in rows:
        i=row["index"]
        scene=row["scene"]
        evidence=row["evidence"].lower().strip()
        if type(i) is not int or not 0<=i<len(words) or scene not in GROUPS or scene=="reaction":
            raise ValueError("Invalid storyboard cue")
        if result and i<=result[-1]["index"]:
            raise ValueError("Unordered storyboard")
        if not evidence or evidence not in GROUPS[scene]:
            raise ValueError("Unsupported scene evidence")
        phrase=" ".join(w for w,_ in words[i:i+12])
        if " "+evidence+" " not in " "+phrase+" ":
            raise ValueError("Scene not grounded in narration")
        result.append(dict(index=i,scene=scene,evidence=evidence,at=words[i][1]))
    if result[0]["index"]!=0:
        raise ValueError("Opening not covered")
    return result

def plan(event, infer):
    words=event["spoken"]
    if not words:
        return []
    import json
    schema={"type":"object","required":["shots"],"properties":{"shots":{"type":"array","items":{
        "type":"object","required":["index","scene","evidence"],"properties":{
        "index":{"type":"integer"},"scene":{"type":"string","enum":[k for k in GROUPS if k!="reaction"]},
        "evidence":{"type":"string"}}}}}}
    prompt=("Direct a short 3D technology explainer. Choose a new scene for each meaningful change in context, "
            "not each noun. Start at index zero. Use only the listed scene families and verbatim evidence "
            "from the next twelve words. Do not invent events. Return ordered shots. "
            +json.dumps({"words":list(enumerate(w for w,_ in words)),"families":GROUPS}))
    return validate(infer(prompt,42,schema)["shots"],words,event["start"],event["end"])

def apply(events, infer):
    for event in events:
        if event["shot"]!="real_world":
            continue
        try:
            event["context_plan"]=plan(event,infer)
        except (ValueError,KeyError,TypeError,OSError) as exc:
            print("Context storyboard fallback:",type(exc).__name__)

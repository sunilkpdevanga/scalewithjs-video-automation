"""Narration-driven planning using local inference; never execute generated code."""
import math
import re
from tech_scenes import GROUPS, SETS
from narration_actions import ACTION_TYPES, classify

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

def validate_actions(rows, words):
    if not isinstance(rows, list) or len(rows) > len(words):
        raise ValueError("Invalid action storyboard")
    result=[]
    for row in rows:
        i=row["index"]
        kind=row["kind"]
        target=row["target"]
        if (type(i) is not int or not 0<=i<len(words) or kind not in ACTION_TYPES or
                classify(words[i][0]) != kind or not isinstance(target,str)):
            raise ValueError("Invalid action storyboard cue")
        target_words=re.findall(r"[a-z0-9]+",target.casefold())
        if not target_words or len(target_words)>4:
            raise ValueError("Invalid action storyboard target")
        context_words=[re.findall(r"[a-z0-9]+",w.casefold())[0]
                       if re.findall(r"[a-z0-9]+",w.casefold()) else ""
                       for w,_ in words[max(0,i-4):i+5]]
        if not any(context_words[j:j+len(target_words)]==target_words
                   for j in range(len(context_words)-len(target_words)+1)):
            raise ValueError("Action target not grounded in narration")
        if result and i<=result[-1]["index"]:
            raise ValueError("Unordered action storyboard")
        normalized_target=" ".join(target_words)
        result.append(dict(index=i,kind=kind,target=normalized_target,
                           object_id=normalized_target,at=words[i][1],
                           context=" ".join(w.casefold() for w,_ in
                                            words[max(0,i-4):i+5])))
    return result

def plan(event, infer):
    words=event["spoken"]
    if not words:
        return [],[]
    import json
    schema = {
        "type": "object",
        "required": ["shots"],
        "properties": {
            "shots": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["index", "scene", "evidence"],
                    "properties": {
                        "index": {"type": "integer"},
                        "scene": {"type": "string", "enum": [k for k in GROUPS if k != "reaction"]},
                        "evidence": {"type": "string"},
                    },
                },
            },
            "actions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["index", "kind", "target"],
                    "properties": {
                        "index": {"type": "integer"},
                        "kind": {"type": "string", "enum": sorted(ACTION_TYPES)},
                        "target": {"type": "string"},
                    },
                },
            },
        },
    }
    prompt=("Direct a short 3D technology explainer. Choose a new scene for each meaningful change in context, "
            "not each noun. Start at index zero. Use only the listed scene families and verbatim evidence "
            "from the next twelve words. Also return ordered actions for each meaningful supported action "
            "verb: use its exact word index, supported action kind, and an object phrase present within four "
            "words of that verb. Do not invent events or targets. "
            +json.dumps({"words":list(enumerate(w for w,_ in words)),"families":GROUPS}))
    response=infer(prompt,42,schema)
    scenes=validate(response["shots"],words,event["start"],event["end"])
    try:
        actions=validate_actions(response.get("actions",[]),words)
    except (ValueError,KeyError,TypeError) as exc:
        print("Action storyboard fallback:",type(exc).__name__)
        actions=[]
    return scenes,actions

def apply(events, infer):
    for event in events:
        if event["shot"]!="real_world":
            continue
        try:
            event["context_plan"],event["storyboard_actions"]=plan(event,infer)
        except (ValueError,KeyError,TypeError,OSError) as exc:
            print("Context storyboard fallback:",type(exc).__name__)

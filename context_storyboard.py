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
        parts=evidence.split()
        actual=next((j for j in range(i,min(len(words),i+12)) if
                     [w for w,_ in words[j:j+len(parts)]]==parts),None)
        if actual is None:
            raise ValueError("Scene not grounded in narration")
        # Opening can establish the subject before the first noun; all later
        # changes align to the actual evidence word rather than the AI's guess.
        index=0 if not result and i==0 else actual
        if result and index<=result[-1]["index"]:
            raise ValueError("Overlapping grounded storyboard")
        camera=row.get("camera","establish")
        if camera not in {"establish","detail","tracking"}:
            raise ValueError("Invalid camera direction")
        from entity_world import STYLES, LAYOUTS
        grounded=[]
        specs=[]
        for item in row.get("objects",[]):
            name=item["name"].casefold().strip()
            if not name or len(name.split())>4 or not any(
                    [w for w,_ in words[j:j+len(name.split())]]==name.split()
                    for j in range(max(0,index-4),min(len(words),index+16))):
                raise ValueError("Ungrounded storyboard object")
            if name not in grounded:
                grounded.append(name)
                material=item.get("material")
                if material in STYLES:
                    specs.append(dict(name=name,material=material))
        if len(grounded)>6:
            raise ValueError("Too many storyboard objects")
        result.append(dict(index=index,scene=scene,evidence=evidence,at=words[index][1],
                           camera=camera,objects=grounded,entity_specs=specs,
                           environment=row.get("environment") if row.get("environment") in LAYOUTS else scene))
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

def request_for(event):
    words=event["spoken"]
    if not words:
        return None,None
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
                        "camera": {"type": "string", "enum": ["establish","detail","tracking"]},
                        "environment": {"type": "string", "enum": ["workbench","network lab","operations center","studio"]},
                        "objects": {"type": "array", "maxItems": 6, "items": {
                            "type": "object", "required": ["name"], "properties": {
                                "name": {"type": "string"}, "material": {"type": "string", "enum": ["metal","glass","polymer","paper","fabric"]}}}},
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
            "from the next twelve words. For each scene, choose a camera composition (establish, detail or tracking), and list up to six concrete objects named in nearby narration. Choose a physical environment (workbench, network lab, operations center or studio) and a suitable material per object. Also return ordered actions for each meaningful supported action "
            "verb: use its exact word index, supported action kind, and an object phrase present within four "
            "words of that verb. Do not invent events or targets. "
            +json.dumps({"words":list(enumerate(w for w,_ in words)),"families":GROUPS}))
    return prompt,schema

def plan(event,infer):
    prompt,schema=request_for(event)
    if prompt is None:return [],[]
    print("Storyboard: requesting local model",flush=True)
    response=infer(prompt,42,schema)
    print("Storyboard: local model response received",flush=True)
    return parse_response(event,response)

def parse_response(event,response):
    words=event["spoken"]
    scenes=validate(response["shots"],words,event["start"],event["end"])
    try:
        actions=validate_actions(response.get("actions",[]),words)
    except (ValueError,KeyError,TypeError) as exc:
        print("Action storyboard fallback:",type(exc).__name__)
        actions=[]
    return scenes,actions

def apply(events, infer):
    import json
    selected=[event for event in events if event["shot"]=="real_world" and event.get("spoken")]
    if not selected:return
    requests=[request_for(event) for event in selected]
    schema={"type":"object","required":["scenes"],"properties":{"scenes":{"type":"array","items":{
        "type":"object","required":["event","plan"],"properties":{"event":{"type":"integer"},"plan":requests[0][1]}}}}}
    responses={}
    print(f"Storyboard: requesting batch of {len(selected)} scenes",flush=True)
    try:
        response=infer("Return one independent plan per numbered event, preserving each event's local word indices. "+json.dumps([{"event":i,"instruction":p} for i,(p,_) in enumerate(requests)]),42,schema)
        for item in response["scenes"]:
            i=item["event"]
            if type(i) is int and 0<=i<len(selected):responses[i]=item["plan"]
    except (ValueError,KeyError,TypeError,OSError,AttributeError) as exc:
        print("Storyboard batch fallback:",type(exc).__name__,flush=True)
    for i,event in enumerate(selected):
        try:
            event["context_plan"],event["storyboard_actions"]=parse_response(event,responses[i])
            print(f"Storyboard scene {i+1}/{len(selected)}: batch validated",flush=True)
            continue
        except (ValueError,KeyError,TypeError,AttributeError):
            pass
        print(f"Storyboard scene {i+1}/{len(selected)}: selective retry",flush=True)
        try:
            event["context_plan"],event["storyboard_actions"]=plan(event,infer)
        except (ValueError,KeyError,TypeError,OSError,AttributeError) as exc:
            print("Context storyboard fallback:",type(exc).__name__,flush=True)

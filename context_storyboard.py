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

def enrich_grounded_rows(rows, words):
    """Attach supported physical assets and environments without extra inference."""
    from entity_world import TERMS, TOKENS, MATERIAL
    tokens=[w for w,_ in words]
    for row in rows:
        index=row["index"]
        nearby=tokens[max(0,index-4):index+16]
        objects=[]
        seen=set()
        for j in range(len(nearby)):
            term=next((t for t in TERMS if nearby[j:j+len(t.split())]==t.split()),None)
            if term is None or TOKENS[term] in seen:continue
            kind=TOKENS[term]
            seen.add(kind)
            objects.append(dict(name=term,material=MATERIAL.get(kind,"metal")))
            if len(objects)>=6:break
        row["objects"]=objects
        row["environment"]=("network lab" if row["scene"] in {"network","rack","storage","inference"}
                            else "operations center" if row["scene"] in {"retail","legal","advisor"}
                            else "workbench")
    return rows


def grounded_actions(words):
    """Refine supported verb cues using nearby concrete narration entities."""
    from narration_actions import build
    from entity_world import TERMS
    tokens=[w for w,_ in words]
    rows=[]
    for cue in build(words):
        i=cue["index"]
        if classify(tokens[i])!=cue["kind"]:continue
        candidates=[]
        for j in range(max(0,i-4),min(len(tokens),i+5)):
            for term in TERMS:
                parts=term.split()
                if j+len(parts)<=i+5 and tokens[j:j+len(parts)]==parts:
                    candidates.append((abs(j-i),j<i,-len(parts),term))
        if candidates:
            rows.append(dict(index=i,kind=cue["kind"],target=min(candidates)[-1]))
    return validate_actions(rows,words)


def apply(events, infer):
    """AI chooses among pre-grounded scene cues; no inference for unsupported words."""
    import json
    import time
    selected=[]
    for event in events:
        if event["shot"]!="real_world" or not event.get("spoken") or event.get("editorial_native"):continue
        words=[w for w,_ in event["spoken"]]
        choices=[]
        for scene,terms in GROUPS.items():
            if scene=="reaction":continue
            for evidence in sorted(terms):
                parts=evidence.split()
                for i in range(len(words)):
                    if words[i:i+len(parts)]==parts:
                        choices.append(dict(index=i,scene=scene,evidence=evidence))
        choices.sort(key=lambda c:(c["index"],c["scene"],c["evidence"]))
        if not choices or choices[0]["index"]>=12:
            print("Storyboard: no grounded opening cue; using existing visual planner",flush=True)
            continue
        selected.append((event,choices[:24]))
    if not selected:return
    schema={"type":"object","required":["scenes"],"properties":{"scenes":{"type":"array","maxItems":len(selected),"items":{"type":"object","required":["event","choice","camera"],"properties":{"event":{"type":"integer"},"choice":{"type":"integer"},"camera":{"type":"string","enum":["establish","detail","tracking"]}}}}}}
    pending=set(range(len(selected)))
    started=time.monotonic()
    for attempt in range(2):
        if not pending or time.monotonic()-started>=75:break
        batch=[{"event":i,"words":[w for w,_ in selected[i][0]["spoken"]],"choices":[dict(c,choice=j) for j,c in enumerate(selected[i][1]) if c["index"]<12]} for i in sorted(pending)]
        print(f"Storyboard: compact AI batch {attempt+1}/2, {len(batch)} scenes",flush=True)
        try:
            response=infer("Choose one grounded opening cue and camera per event. Across events, establish the subject, reveal the mechanism through detail or tracking, and finish on the spoken outcome. Prefer meaningful changes over repeated objects. Return only event, choice and camera. "+json.dumps(batch),42+attempt,schema)
            for item in response["scenes"]:
                try:
                    i,j=item["event"],item["choice"]
                    if type(i) is not int or type(j) is not int or i not in pending:continue
                    event,choices=selected[i]
                    if not 0<=j<len(choices) or choices[j]["index"]>=12:continue
                    row=dict(choices[j],index=0,camera=item["camera"])
                    rows=[row]
                    last_index=choices[j]["index"]
                    for cue in choices:
                        if cue["index"]-last_index<8 or cue["scene"]==rows[-1]["scene"]:continue
                        rows.append(dict(cue,camera="detail" if len(rows)%2 else "tracking"))
                        last_index=cue["index"]
                        if len(rows)>=3:break
                    event["context_plan"]=validate(enrich_grounded_rows(rows,event["spoken"]),event["spoken"],event["start"],event["end"])
                    event["storyboard_actions"]=grounded_actions(event["spoken"])
                    pending.remove(i)
                    print(f"Storyboard scene {i+1}/{len(selected)}: validated",flush=True)
                except (ValueError,KeyError,TypeError,AttributeError) as exc:
                    print("Storyboard cue rejected:",str(exc)[:120],flush=True)
        except (ValueError,KeyError,TypeError,OSError,AttributeError) as exc:
            print("Storyboard batch fallback:",type(exc).__name__,flush=True)
            break
    ai_count=len(selected)-len(pending)
    recovered=0
    for i in sorted(pending):
        event,choices=selected[i]
        opening=choices[0]
        rows=[dict(opening,index=0,camera="establish")]
        last=opening["index"]
        for cue in choices:
            if cue["index"]-last<8 or cue["scene"]==rows[-1]["scene"]:continue
            rows.append(dict(cue,camera="detail" if len(rows)%2 else "tracking"))
            last=cue["index"]
            if len(rows)>=3:break
        try:
            event["context_plan"]=validate(enrich_grounded_rows(rows,event["spoken"]),event["spoken"],event["start"],event["end"])
            event["storyboard_actions"]=grounded_actions(event["spoken"])
            recovered+=1
        except (ValueError,KeyError,TypeError):
            continue
    print(f"Storyboard: {ai_count} AI plans, {recovered} grounded recovery plans, {len(pending)-recovered} existing visual planner fallbacks; {time.monotonic()-started:.1f}s",flush=True)

"""Evidence-based multimodal semantic audit of actual encoded frames.

CLIP is a review heuristic, not proof of technical facts. Subject, mechanism
and unrelated/empty distractor comparisons are independent; retain scores,
pixel diagnostics, absolute timestamps, and the unmodified rejection gate.
"""
import json
import math
import subprocess
from functools import lru_cache

class SemanticFailure(ValueError):
    """Shared exception identity, including when the recovery CLI is __main__."""
    def __init__(self,rows):
        self.rows=rows
        checked=[r for r in rows if not r.get("diagnostic_only")]
        super().__init__(f"Rendered narration-semantic review failed: {sum(bool(r['review_required']) for r in checked)} of {len(checked)} comparisons require review")

def action_samples(shot, offset, fps, include_after=False, include_before=False, multi=False):
    length=shot["stop"]-shot["first"]
    samples=[dict(frame=offset+length//2,action=None)]
    if (multi or shot.get("visual_backend")=="wan") and length>=4:
        samples.extend([dict(frame=offset+length//4,action=None,phase="early"),
                        dict(frame=offset+(3*length)//4,action=None,phase="late")])
    seen={(samples[0]["frame"],None)}
    for action in shot.get("actions",[]):
        frame=offset+max(0,min(length-1,math.ceil(action["at"]*fps)-shot["first"]))
        key=(frame,action["kind"],action["object_id"])
        if key in seen:continue
        seen.add(key)
        if include_before and frame>offset:
            samples.append(dict(frame=frame-1,action=action,phase="before"))
        samples.append(dict(frame=frame,action=action))
        if include_after:
            after=min(offset+length-1,frame+max(1,math.ceil(.28*fps)))
            if after!=frame:samples.append(dict(frame=after,action=action,phase="after"))
    return samples

def preview_samples(shot,fps=24):
    """Three representative frames plus a bounded representative cue pair."""
    first,stop=shot["first"],shot["stop"]
    length=stop-first
    # Sample the same representative positions as the encoded-master audit.
    positions={first+length//2:(None,"midpoint")}
    if length>=4:
        positions.update({first+length//4:(None,"early"),first+3*length//4:(None,"late")})
    for action in shot.get("actions",[]):
        onset=math.ceil(action["at"]*fps)
        after=min(stop-1,onset+math.ceil(.28*fps))
        if first<onset<after:
            positions[onset-1]=(action,"before")
            positions[after]=(action,"after")
            break
    return [(f,*positions[f]) for f in sorted(positions)]

def flags(scores):
    if len(scores)<4 or not all(math.isfinite(score) for score in scores):
        raise ValueError("Invalid visual semantic scores")
    distractor=max(scores[2:])
    return dict(subject_margin=scores[0]-distractor,narration_margin=scores[1]-distractor,
                review_required=min(scores[:2])<=distractor)

@lru_cache(maxsize=1)
def classifier():
    from subject_media import classifier as load
    return load()

def visual_crop(image):
    # Remove overlays at top/bottom that could let captions alone win CLIP.
    w,h=image.size
    return image.crop((0,round(h*.20),w,round(h*.67)))

def score_prompts(shot,narration,action=None):
    from mechanism_visual import mentions,GENERIC
    subject=shot.get("ai_subject",shot.get("illustrates",shot["subject"])).replace("_"," ")
    # Concept evidence must come from speech, not a model's guessed visual.
    spoken=shot.get("context_words",shot.get("words",[]))
    spoken_terms=list(dict.fromkeys(m["id"] for m in mentions(spoken)))
    local_terms=list(dict.fromkeys(m["id"] for m in mentions(shot.get("words",[]))))
    terms=local_terms or spoken_terms
    concepts=shot.get("concepts",[])
    diagram=shot.get("semantic_kind")=="diagram"
    if diagram:
        noun=", ".join(concepts[:4]) or subject
        # A connective clause ("your device", "what happens next") has
        # little visual meaning alone. Use actual nearby spoken entities as
        # evidence while retaining the exact local narration and negatives.
        if not local_terms or all(term in GENERIC for term in local_terms):
            terms=list(dict.fromkeys(local_terms+[term for term in spoken_terms if term not in GENERIC]))
        relation_terms=", ".join(terms[:4] or concepts[:4])
        relation=action["kind"]+" "+action["target"] if action else narration[:120]
        # Describe grounded visual geometry, not just abstract words. The
        # narration comparison remains independent and all negatives remain.
        roles=shot.get("concept_roles",{})
        descriptors={"interface":"application window with controls","sequence":"ordered list of entries",
                     "time":"clock or timer","transfer":"file transfer or network connection symbol",
                     "media":"audio media controls or microphone or headphones",
                     "state":"process state diagram with connected checkpoints"}
        shapes=list(dict.fromkeys(descriptors[roles[n]] for n in concepts if roles.get(n) in descriptors))
        intended=f"a labeled technical system diagram of {noun}"
        if shapes:intended+=" showing "+", ".join(shapes[:3])
        relevant=f"a technical infographic illustrating {relation_terms}, {relation}"
        negative=["a completely blank uniform background without any objects or diagrams",
                  "an unrelated photograph of a landscape or outdoor scenery",
                  "an unlabeled generic smartphone with an empty screen"]
    else:
        noun=", ".join(terms[:3]) or subject
        relevant=(f"3D technical illustration of {noun}, {action['kind']} {action['target']}" if action
                  else f"3D technical illustration of {noun}; {narration[:100]}")
        intended=f"a photograph or detailed 3D model of {subject}"
        if shot.get("adaptive_entities"):
            from adaptive_geometry import DESCRIPTORS
            entities=shot["adaptive_entities"]
            if action:
                target=[r for r in entities if r["id"] in {action.get("actor"),action.get("target")}]
                entities=target or entities
            shapes=[DESCRIPTORS.get(r["kind"],r["name"]) for r in entities]
            intended="a detailed three dimensional scene showing "+", ".join(shapes)
            # Independent speech relevance remains a competing prompt.
            if not terms:relevant=f"3D illustration of {narration[:140]}"
        negative=["a completely blank screen or uniform background without any visible objects",
                  "an unrelated photograph of outdoor scenery"]
        # An empty phone is a genuinely competing wrong interpretation when
        # spoken technical entities are not devices. Do not penalize phone shots
        # whose actual narration is about phone hardware or an interface.
        roles={m["role"] for m in mentions(spoken)}
        if roles-{"device","person"} and (len(roles)>1 or not roles&{"device"}) and not any(r["kind"] in {"phone","tablet","laptop","semantic_interface"} for r in shot.get("adaptive_entities",[])):
            negative.append("an unrelated generic mobile phone displaying empty rectangles")
        else:negative.append("an unrelated empty room with no technology")
    return [intended,relevant,*negative]

def evaluate_image(image,shot,narration=None,action=None,*,model=None):
    from PIL import ImageStat
    from production_quality import frame_metrics,assess
    narration=narration or " ".join(w for w,_ in shot.get("words",[]))
    crop=visual_crop(image)
    metrics=frame_metrics(crop,0)
    defect=not assess([metrics])["passed"]
    prompts=score_prompts(shot,narration,action)
    if model is None:
        import torch
        net,processor=classifier()
        with torch.inference_mode():
            scores=net(**processor(images=crop,text=prompts,padding=True,truncation=True,
                     return_tensors="pt")).logits_per_image[0].tolist()
    else:scores=model(crop,prompts)
    result=flags(scores)
    if defect:result["review_required"]=True
    result["reason"]=("blank_visual_region" if defect else
        "subject_mismatch" if result["subject_margin"]<=0 else
        "narration_mismatch" if result["narration_margin"]<=0 else "pass")
    return dict(scores=scores,prompts=prompts,visual_metrics=metrics,**result)

def audit(video,plan,fps,report,*,absolute_frames=False,include_after=True,multi=True):
    from PIL import Image,ImageChops,ImageStat
    results=[];offset=0
    for index,shot in enumerate(plan):
        length=shot["stop"]-shot["first"]
        words=" ".join(w for w,_ in shot["words"])
        if not words:
            offset+=length;continue
        subject=shot.get("ai_subject",shot.get("illustrates",shot["subject"])).replace("_"," ")
        prior={}
        for sample in action_samples(shot,shot["first"] if absolute_frames else offset,fps,
                                     include_after,include_after,multi=multi):
            action=sample["action"];narration=action["context"] if action else words
            pos=sample["frame"]/fps
            raw=subprocess.check_output(["ffmpeg","-v","error","-ss",str(pos),"-i",str(video),
                "-frames:v","1","-vf","scale=224:398","-pix_fmt","rgb24","-f","rawvideo","-"],timeout=20)
            if len(raw)!=224*398*3:raise ValueError(f"Missing encoded visual frame at {pos:.3f}s")
            image=Image.frombytes("RGB",(224,398),raw)
            verdict=evaluate_image(image,shot,narration,action)
            phase=sample.get("phase","onset" if action else "midpoint")
            key=(action["at"],action["kind"],action["object_id"]) if action else None
            change=None
            if phase=="before":
                prior[key]=visual_crop(image)
                # The future action is not yet expected, but blank frames
                # are still defects. Before evidence does not dilute gate counts.
                verdict["review_required"]=verdict["reason"]=="blank_visual_region"
                verdict["diagnostic_only"]=not verdict["review_required"]
            elif phase=="after" and key in prior:
                change=sum(ImageStat.Stat(ImageChops.difference(prior[key],visual_crop(image))).mean)/3
                if change<.35:
                    verdict.update(review_required=True,reason="no_visible_action_change")
            results.append(dict(frame=sample["frame"],time_seconds=pos,subject=subject,narration=narration,
                event_id=shot.get("event_id"),cut_first=shot["first"],cut_stop=shot["stop"],phase=phase,
                pixel_change_from_before=change,visual_backend=shot.get("visual_backend","native"),
                semantic_kind=shot.get("semantic_kind","physical"),action=action,**verdict))
        offset+=length
    if not results:raise ValueError("No narrated rendered frames to evaluate")
    report.write_text(json.dumps(results,indent=2))
    return results

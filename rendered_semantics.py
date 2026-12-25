"""Compare encoded visual frames against their own timed narration.

CLIP is a review heuristic, not proof that a causal claim is true. Record
independent subject/narration scores, distractors and the frames examined.
"""
import json
import math
import subprocess


def action_samples(shot, offset, fps, include_after=False, include_before=False):
    """Map each spoken action cue to its exact encoded frame and settled state."""
    length=shot["stop"]-shot["first"]
    samples=[dict(frame=offset+length//2,action=None)]
    if shot.get("visual_backend")=="wan" and length>=4:
        samples.extend([dict(frame=offset+length//4,action=None,phase="early"),
                        dict(frame=offset+(3*length)//4,action=None,phase="late")])
    seen={(samples[0]["frame"],None)}
    for action in shot.get("actions",[]):
        frame=offset+max(0,min(length-1,math.ceil(action["at"]*fps)-shot["first"]))
        key=(frame,action["kind"],action["object_id"])
        if key in seen:
            continue
        seen.add(key)
        if include_before and frame>offset:
            samples.append(dict(frame=frame-1,action=action,phase="before"))
        samples.append(dict(frame=frame,action=action))
        if include_after:
            after=min(offset+length-1,frame+max(1,math.ceil(.28*fps)))
            if after!=frame:
                samples.append(dict(frame=after,action=action,phase="after"))
    return samples


def flags(scores):
    """Require BOTH the intended scene and narration to beat distractors.

    No absolute magic threshold for procedural illustrations: borderline
    matches are flagged for review, not treated as verified semantic truth.
    """
    if len(scores)<4 or not all(math.isfinite(score) for score in scores):
        raise ValueError("Invalid visual semantic scores")
    distractor=max(scores[2:])
    return dict(subject_margin=scores[0]-distractor,
                narration_margin=scores[1]-distractor,
                review_required=min(scores[:2])<=distractor)


def audit(video, plan, fps, report, *, absolute_frames=False, include_after=True):
    from PIL import Image
    import torch
    from PIL import ImageChops, ImageStat
    from subject_media import classifier
    model,processor=classifier()
    results=[]
    offset=0
    for index,shot in enumerate(plan):
        length=shot["stop"]-shot["first"]
        words=" ".join(w for w,_ in shot["words"])
        if not words:
            offset+=length
            continue
        subject=shot.get("ai_subject",shot.get("illustrates",shot["subject"])).replace("_"," ")
        prior={}
        for sample in action_samples(shot,shot["first"] if absolute_frames else offset,fps,include_after,include_after):
            action=sample["action"]
            narration=action["context"] if action else words
            action_prompt=(f"an illustration of {action['target']} undergoing {action['kind']}; {narration}"
                           if action else "an illustration of "+narration[:180])
            prompts=["an illustration of "+subject, action_prompt,
                     "a blank or empty screen","unrelated outdoor landscape or scenery"]
            # A concrete contrasting subject is a stronger test than blank scenery.
            neighbor=next((s.get("illustrates",s["subject"]) for s in
                           plan[max(0,index-2):index]+plan[index+1:index+3]
                           if s["subject"]!=shot["subject"] and
                           s.get("illustrates",s["subject"]) not in narration),None)
            if neighbor:
                prompts.append("an illustration of "+neighbor.replace("_"," "))
            pos=sample["frame"]/fps
            raw=subprocess.check_output(["ffmpeg","-v","error","-ss",str(pos),"-i",str(video),
                "-frames:v","1","-vf","scale=224:398","-pix_fmt","rgb24","-f","rawvideo","-"],timeout=20)
            if len(raw)!=224*398*3:
                raise ValueError(f"Missing encoded visual frame at {pos:.3f}s")
            image=Image.frombytes("RGB",(224,398),raw)
            with torch.inference_mode():
                scores=model(**processor(images=image,text=prompts,padding=True,truncation=True,
                                         return_tensors="pt")).logits_per_image[0].tolist()
            verdict=flags(scores)
            phase=sample.get("phase","onset" if action else "midpoint")
            key=(action["at"],action["kind"],action["object_id"]) if action else None
            change=None
            if phase=="before":
                prior[key]=image
                # A before-action image is evidence, not expected to depict the future.
                verdict["review_required"]=False
            elif phase=="after" and key in prior:
                change=sum(ImageStat.Stat(ImageChops.difference(prior[key],image)).mean)/3
                if change<.35:
                    verdict["review_required"]=True
            results.append(dict(frame=sample["frame"],time_seconds=pos,subject=subject,narration=narration,
                                phase=phase,pixel_change_from_before=change,visual_backend=shot.get("visual_backend","native"),
                                action=action,scores=scores,prompts=prompts,**verdict))
        offset+=length
    if not results:
        raise ValueError("No narrated rendered frames to evaluate")
    report.write_text(json.dumps(results,indent=2))
    return results

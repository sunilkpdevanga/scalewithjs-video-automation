"""Sample actual encoded frames against their own spoken context."""
import json
import math
import subprocess


def action_samples(shot, offset, fps):
    """Map each spoken action cue to its exact encoded frame."""
    length=shot["stop"]-shot["first"]
    samples=[dict(frame=offset+length//2,action=None)]
    seen={(samples[0]["frame"],None)}
    for action in shot.get("actions",[]):
        frame=offset+max(0,min(length-1,math.ceil(action["at"]*fps)-shot["first"]))
        key=(frame,action["kind"],action["object_id"])
        if key in seen:
            continue
        seen.add(key)
        samples.append(dict(frame=frame,action=action))
    return samples


def audit(video, plan, fps, report):
    from PIL import Image
    import torch
    from subject_media import classifier
    model,processor=classifier()
    results=[]
    offset=0
    for shot in plan:
        length=shot["stop"]-shot["first"]
        words=" ".join(w for w,_ in shot["words"])
        if not words:
            offset+=length
            continue
        subject=shot.get("illustrates",shot["subject"]).replace("_"," ")
        for sample in action_samples(shot,offset,fps):
            action=sample["action"]
            narration=action["context"] if action else words
            action_prompt=(f"a 3D animation of {action['kind']} involving {action['target']}"
                           if action else "an illustration of "+narration[:180])
            prompts=["a 3D illustration of "+subject, action_prompt,
                     "a blank screen","unrelated scenery"]
            pos=sample["frame"]/fps
            raw=subprocess.check_output(["ffmpeg","-v","error","-ss",str(pos),"-i",str(video),
                "-frames:v","1","-vf","scale=224:398","-pix_fmt","rgb24","-f","rawvideo","-"],timeout=20)
            image=Image.frombytes("RGB",(224,398),raw)
            with torch.inference_mode():
                scores=model(**processor(images=image,text=prompts,padding=True,return_tensors="pt")).logits_per_image[0].tolist()
            results.append(dict(frame=sample["frame"],subject=subject,narration=narration,
                                action=action,scores=scores,
                                review_required=max(scores[:2])<=max(scores[2:])))
        offset+=length
    report.write_text(json.dumps(results,indent=2))
    return results

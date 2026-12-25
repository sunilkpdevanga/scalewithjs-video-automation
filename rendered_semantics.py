"""Sample actual encoded frames against their own spoken context."""
import json
import subprocess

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
        pos=(offset+(length-1)/2)/fps
        raw=subprocess.check_output(["ffmpeg","-v","error","-ss",str(pos),"-i",str(video),
            "-frames:v","1","-vf","scale=224:398","-pix_fmt","rgb24","-f","rawvideo","-"],timeout=20)
        image=Image.frombytes("RGB",(224,398),raw)
        prompts=["a 3D illustration of "+subject, "an illustration of "+words[:180],
                 "a blank screen","unrelated scenery"]
        with torch.inference_mode():
            scores=model(**processor(images=image,text=prompts,padding=True,return_tensors="pt")).logits_per_image[0].tolist()
        results.append(dict(frame=offset+length//2,subject=subject,narration=words,
                            scores=scores,review_required=max(scores[:2])<=max(scores[2:])))
        offset+=length
    report.write_text(json.dumps(results,indent=2))
    return results

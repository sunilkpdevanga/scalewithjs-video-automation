"""Conservative visual defect checks; not a subjective cinematic quality score."""
import json
import subprocess
from PIL import Image, ImageStat
from io import BytesIO

def measure(video,events):
    samples=[]
    for event in events:
        at=(event["start"]+event["end"])/2
        data=subprocess.check_output(["ffmpeg","-v","error","-ss",str(at),"-i",str(video),"-frames:v","1","-vf","scale=180:320","-f","image2pipe","-vcodec","png","-"])
        with Image.open(BytesIO(data)) as image:
            gray=image.convert("L")
            stats=ImageStat.Stat(gray)
            hist=gray.histogram()
            total=sum(hist)
            samples.append(dict(seconds=at,contrast=stats.stddev[0],brightness=stats.mean[0],black_fraction=sum(hist[:5])/total,white_fraction=sum(hist[251:])/total))
    if not samples:raise ValueError("No production quality samples")
    defects=[s for s in samples if s["black_fraction"]>.99 or s["white_fraction"]>.99 or s["contrast"]<1]
    return dict(samples=samples,defects=defects,passed=not defects)

def gate(out,events):
    report=measure(out/"short.mp4",events)
    (out/"production-quality.json").write_text(json.dumps(report,indent=2))
    if not report["passed"]:raise ValueError("Master contains blank or nearly uniform scene samples")
    print("Production quality: sampled visual defect checks passed",flush=True)

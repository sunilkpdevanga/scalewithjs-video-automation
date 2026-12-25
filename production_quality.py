"""Conservative master defect checks and transparent technical quality indicators."""
import json
import subprocess
from PIL import Image, ImageStat, ImageFilter
from io import BytesIO

def frame_metrics(image,at):
    gray=image.convert("L")
    stats=ImageStat.Stat(gray)
    hist=gray.histogram()
    total=sum(hist)
    edges=gray.filter(ImageFilter.FIND_EDGES).crop((1,1,gray.width-1,gray.height-1))
    return dict(seconds=at,contrast=stats.stddev[0],brightness=stats.mean[0],
                black_fraction=sum(hist[:5])/total,white_fraction=sum(hist[251:])/total,
                edge_strength=ImageStat.Stat(edges).mean[0])

def assess(samples):
    if not samples:raise ValueError("No production quality samples")
    defects=[s for s in samples if s["black_fraction"]>.99 or s["white_fraction"]>.99 or s["contrast"]<1]
    warnings=[s for s in samples if s["contrast"]<8 or s["edge_strength"]<1 or s["brightness"]<12 or s["brightness"]>243]
    return dict(samples=samples,defects=defects,warnings=warnings,passed=not defects,
                technical_sample_pass_percent=round(100*(len(samples)-len(defects))/len(samples),2),
                scope="Sampled frame defects only; not a cinematic, factual or originality score")

def measure(video,events):
    samples=[]
    times=[]
    for event in events:
        start,end=event["start"],event["end"]
        if end<=start:raise ValueError("Invalid production quality scene duration")
        times.extend(start+(end-start)*fraction for fraction in (.2,.5,.8))
    for at in times:
        data=subprocess.check_output(["ffmpeg","-v","error","-ss",str(at),"-i",str(video),"-frames:v","1","-vf","scale=180:320","-f","image2pipe","-vcodec","png","-"],timeout=30)
        with Image.open(BytesIO(data)) as image:
            samples.append(frame_metrics(image,at))
    return assess(samples)

def gate(out,events):
    report=measure(out/"short.mp4",events)
    durations=[e["end"]-e["start"] for e in events]
    report["editorial_pacing"]={
        "arm":events[0].get("edit_arm"),
        "first_shot_seconds":round(durations[0],3),
        "median_shot_seconds":round(__import__("statistics").median(durations),3),
        "shots_over_four_seconds":sum(t>4 for t in durations),
        "native_scenes":sum(e["shot"]=="real_world" for e in events),
        "mechanism_scenes":sum(e.get("topology")=="mechanism" for e in events),
        "scope":"Measured editing characteristics, not audience retention or a cinematic quality rating."
    }
    (out/"production-quality.json").write_text(json.dumps(report,indent=2))
    if not report["passed"]:raise ValueError("Master contains blank or nearly uniform scene samples")
    print(f"Production quality: sampled visual defect checks passed; {len(report['warnings'])} advisory visual warnings",flush=True)

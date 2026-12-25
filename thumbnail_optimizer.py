"""Select a representative cover preview from actual video frames, without altering narration."""
import json
import subprocess
from pathlib import Path

def select(out):
    from PIL import Image,ImageStat,ImageFilter
    video=out/"short.mp4"
    duration=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(video)]))
    candidates=[]
    for i,fraction in enumerate((.06,.12,.20,.32,.45,.60)):
        path=out/f"cover-candidate-{i}.jpg"
        at=duration*fraction
        subprocess.run(["ffmpeg","-v","error","-y","-ss",str(at),"-i",str(video),"-frames:v","1",str(path)],check=True)
        with Image.open(path) as im:
            gray=im.convert("L").resize((180,320))
            contrast=ImageStat.Stat(gray).stddev[0]
            edges=ImageStat.Stat(gray.filter(ImageFilter.FIND_EDGES)).mean[0]
            brightness=ImageStat.Stat(gray).mean[0]
            score=contrast+min(edges,25)-abs(brightness-115)*.15
        candidates.append(dict(file=path.name,seconds=at,score=score))
    best=max(candidates,key=lambda x:x["score"])
    from shutil import copyfile
    copyfile(out/best["file"],out/"thumbnail.jpg")
    (out/"thumbnail-report.json").write_text(json.dumps(dict(selected=best,candidates=candidates),indent=2))
    print("Cover preview selected:",best,flush=True)

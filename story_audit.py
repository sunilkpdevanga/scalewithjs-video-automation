"""Inspect the visible action area, excluding subtitles, watermark and end card."""
import json
import subprocess
from rendered_semantics import SemanticFailure


class StoryFailure(SemanticFailure):
    """Only measured repeats can request a native camera repair."""
    def __init__(self, rows):
        self.rows = rows
        ValueError.__init__(self, "Repetitive or idle story footage; retain for review only")


def inspect_video(path,seconds,events=()):
    import numpy as np
    data=subprocess.check_output(["ffmpeg","-v","error","-threads","2","-i",str(path),
        "-t",str(seconds),"-vf","fps=4,crop=iw*0.88:ih*0.46:iw*0.06:ih*0.235,scale=32:32:flags=area",
        "-pix_fmt","rgb24","-f","rawvideo","-"],timeout=180)
    frames=np.frombuffer(data,np.uint8).reshape(-1,32,32,3).astype("float32")
    if len(frames)<int(seconds*4)-1 or len(frames)<2:
        raise ValueError("Incomplete story samples")
    # Spatial colour layout, insensitive to compression noise and small pans.
    layout=frames.reshape(-1,4,8,4,8,3).mean(axis=(2,4))
    spans=[(i,min(i+2,seconds)) for i in range(0,int(seconds),2)]
    shots=[]
    for start,end in spans:
        i,j=round(4*start),round(4*end)
        j=min(j,len(frames))
        if j-i<3:continue
        motion=float(np.mean(np.abs(np.diff(frames[i:j],axis=0))))
        shots.append(dict(start=start,end=end,motion=round(motion,2),mid=(i+j)//2))
    repeated=0
    for i,s in enumerate(shots):
        earlier=[p for p in shots[:i] if s["start"]-p["start"]>=1.5]
        if not earlier:continue
        best=min(earlier,key=lambda p:np.abs(layout[p["mid"]]-layout[s["mid"]]).mean())
        distance=float(np.abs(layout[best["mid"]]-layout[s["mid"]]).mean())
        s["distance"]=round(distance,2)
        if distance<12:
            s["repeat_of"]=best["start"]
            repeated+=1
    idle=sum(s["end"]-s["start"] for s in shots if s["motion"]<1.1)
    return dict(shots=shots,repeated=repeated,idle_seconds=round(idle,2),
                rejected=bool(idle>max(3,seconds*.32) or (len(shots)>=6 and repeated>=len(shots)*.55)))


def gate(out,events):
    result=inspect_video(out/"short.mp4",events[-1]["end"],events)
    (out/"story-audit.json").write_text(json.dumps(result,indent=2))
    print("Visible story audit",result["repeated"],"repeats,",result["idle_seconds"],"idle seconds")
    if result["rejected"] and result["idle_seconds"] == 0:
        rows = []
        for shot in result["shots"]:
            if "repeat_of" not in shot:
                continue
            # mid indexes the 4 Hz sample used for the actual comparison.
            at = shot["mid"] / 4
            event = next((e for e in events if e["start"] <= at < e["end"]), None)
            if event and event.get("scene_id"):
                rows.append(dict(event_id=event["scene_id"], frame=shot["mid"] * 6,
                                 review_required=True, reason="repeated_story_layout",
                                 repeat_of=shot["repeat_of"]))
        if rows:
            raise StoryFailure(rows)
    if result["rejected"]:
        raise ValueError("Repetitive or idle story footage; retain for review only")

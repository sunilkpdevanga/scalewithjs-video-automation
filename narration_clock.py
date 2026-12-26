"""Independent decoded-audio clock gate for the complete delivered episode.

Reference windows come from the actual pre-mix narration WAV (not estimated
word durations or rendered captions). The release audit independently decodes
the AAC master and measures waveform alignment, including every action
and scene. No speech API, paid dependencies or manual approval.
"""
import base64
import hashlib
import json
import math
import subprocess
from pathlib import Path

POLICY="decoded-narration-clock-v1"
RATE=4000
WINDOW=1760
SEARCH=round(.30*RATE)
MAX_SHIFT=round(.065*RATE)
MIN_CORRELATION=.70

def decode(path):
    import numpy as np
    raw=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(path),
        "-map","0:a:0","-af","highpass=f=170","-ac","1","-ar",str(RATE),
        "-c:a","pcm_s16le","-f","s16le","pipe:1"],timeout=180)
    return np.frombuffer(raw,dtype="<i2").astype(np.float32)/32768.

def anchors(events):
    """All adaptive actions and up to three spoken neighborhoods per scene."""
    result=[]
    for e in events:
        words=e.get("spoken",[]);scene=e["scene_id"]
        if not words:raise ValueError("Scene missing spoken word clock")
        for i in sorted({0,len(words)//2,len(words)-1}):
            w,t=words[i];result.append(dict(scene=scene,kind="word",word=w,at=float(t)))
        for a in e.get("adaptive_actions",[]):
            if not any(w==a["word"] and abs(t-a["at"])<1e-7 for w,t in words):
                raise ValueError("Unaligned narrated action")
            result.append(dict(scene=scene,kind="action",word=a["word"],at=float(a["at"])))
    if not result or len(result)>3000:raise ValueError("Invalid narration anchor count")
    return result

def position(at,n):
    if not 0<=at<n/RATE+.01 or n<WINDOW:raise ValueError("Anchor outside recorded narration")
    return max(0,min(n-WINDOW,round(at*RATE)-round(.11*RATE)))

def build(out,events,cues):
    import numpy as np
    from editorial_sync import spoken
    out=Path(out);actual=decode(out/"voice.wav")
    expected=spoken(cues)
    scene_words=[(w,float(t)) for e in events for w,t in e["spoken"]]
    if expected!=scene_words:raise ValueError("Scene words differ from synthesized narration clock")
    if abs(len(actual)/RATE-events[-1]["end"])>.12:raise ValueError("Narration waveform length differs from scene clock")
    rows=[]
    for anchor in anchors(events):
        start=position(anchor["at"],len(actual));signal=actual[start:start+WINDOW]
        peak=float(np.max(abs(signal)))
        if peak<.004 or float(np.std(signal))<.001:raise ValueError("No speech energy near narration anchor")
        quantized=np.rint(signal/peak*127).clip(-127,127).astype("int8").tobytes()
        rows.append(dict(anchor,start_sample=start,pcm=base64.b64encode(quantized).decode("ascii")))
    from director import tokens
    captions=[dict(start_ms=round(a*1000),stop_ms=round(b*1000),
                   words=[word for _,_,text in group for word in tokens(text)]) for a,b,group in cues]
    report=dict(policy=POLICY,rate=RATE,window_samples=WINDOW,source_samples=len(actual),caption_cues=captions,
                word_count=len(expected),reference_sha256=hashlib.sha256((out/"voice.wav").read_bytes()).hexdigest(),anchors=rows)
    (out/"narration-clock.json").write_text(json.dumps(report,separators=(",",":")))
    return report

def estimate(ref,master,start):
    import numpy as np
    left=max(0,start-SEARCH);right=min(len(master),start+WINDOW+SEARCH)
    observed=master[left:right]
    if len(observed)<WINDOW:raise ValueError("Missing decoded master audio")
    x=ref.astype(np.float64);x-=x.mean()
    if np.linalg.norm(x)<1:raise ValueError("Silent reference window")
    y=observed.astype(np.float64)
    ones=np.ones(WINDOW,dtype=np.float64)
    sums=np.convolve(y,ones,"valid");ss=np.convolve(y*y,ones,"valid")
    denominator=np.linalg.norm(x)*np.sqrt(np.maximum(ss-sums*sums/WINDOW,1e-14))
    scores=np.correlate(y,x,"valid")/denominator
    j=int(np.argmax(scores))
    return left+j-start,float(scores[j])

def verify_captions(out,report,events):
    """Check actual delivery SRT text and phrase times against recorded cues.
    A fixed CTA block is separate from the body narration/animation clock."""
    from director import tokens
    from outro import CTA
    p=Path(out)/"captions.srt"
    if not p.is_file():return
    def ms(value):
        h,m,s=value.split(":");ss,frac=s.split(",")
        return ((int(h)*60+int(m))*60+int(ss))*1000+int(frac)
    actual=[]
    for block in p.read_text().strip().split("\n\n"):
        parts=block.splitlines()
        if len(parts)<3:raise ValueError("Invalid delivered caption")
        text=" ".join(parts[2:])
        if text==CTA:continue
        start,stop=parts[1].split(" --> ")
        actual.append(dict(start_ms=ms(start),stop_ms=ms(stop),words=tokens(text)))
    expected=report.get("caption_cues",[])
    if ([w for c in expected for w in c["words"]]!=[w for e in events for w,_ in e["spoken"]]
            or actual!=expected):
        raise ValueError("Delivered caption text or timestamps differ from narration")

def verify(out,events,video=None):
    import numpy as np
    out=Path(out);report=json.loads((out/"narration-clock.json").read_text())
    expected=anchors(events)
    n=report.get("source_samples",0)
    if (report.get("policy")!=POLICY or report.get("rate")!=RATE or report.get("window_samples")!=WINDOW
            or not isinstance(n,int) or abs(n/RATE-events[-1]["end"])>.12
            or report.get("word_count")!=sum(len(e["spoken"]) for e in events)
            or len(report.get("anchors",[]))!=len(expected)):
        raise ValueError("Missing or inconsistent decoded narration evidence")
    verify_captions(out,report,events)
    source=out/"voice.wav"
    if source.is_file() and hashlib.sha256(source.read_bytes()).hexdigest()!=report["reference_sha256"]:
        raise ValueError("Source narration recording changed")
    master=decode(video or out/"short.mp4")
    rows=[]
    for spec,row in zip(expected,report["anchors"]):
        start=position(spec["at"],n)
        if any(row.get(k)!=v for k,v in spec.items()) or row.get("start_sample")!=start:
            raise ValueError("Narration anchor clock changed")
        encoded=row.get("pcm","")
        if not isinstance(encoded,str) or len(encoded)!=4*math.ceil(WINDOW/3):
            raise ValueError("Invalid narration reference waveform")
        raw=base64.b64decode(encoded,validate=True)
        if len(raw)!=WINDOW:raise ValueError("Invalid reference waveform size")
        ref=np.frombuffer(raw,dtype=np.int8)
        delta,score=estimate(ref,master,start)
        if score<MIN_CORRELATION or abs(delta)>MAX_SHIFT:
            raise ValueError(f"Decoded narration mismatch: {spec['scene']} {spec['word']} at {spec['at']:.3f}s; correlation {score:.3f}, shift {delta/RATE*1000:.1f}ms")
        rows.append(dict(spec,offset_ms=round(delta/RATE*1000,2),correlation=round(score,4)))
    result=dict(policy=POLICY,checked_anchors=len(rows),scenes=len(events),
        word_count=report["word_count"],max_abs_offset_ms=max(abs(r["offset_ms"]) for r in rows),
        min_correlation=min(r["correlation"] for r in rows),passed=True)
    print("Decoded narration sync:",json.dumps(result),flush=True)
    return result

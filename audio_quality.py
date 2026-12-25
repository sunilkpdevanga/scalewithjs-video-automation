"""Measure the encoded master, without altering narration or caption timing."""
import json
import math
import re
import subprocess

def parse(log):
    matches=re.findall(r'\{\s*"input_i"\s*:[\s\S]*?\}',log)
    if not matches:raise ValueError("Missing loudness measurement")
    raw=json.loads(matches[-1])
    values={k:float(raw[k]) for k in ("input_i","input_tp","input_lra")}
    if not all(math.isfinite(v) for v in values.values()):
        raise ValueError("Non-finite master audio measurement")
    return dict(integrated_lufs=values["input_i"],true_peak_dbtp=values["input_tp"],
                loudness_range_lu=values["input_lra"],
                warnings=[label for condition,label in (
                    (not -20<=values["input_i"]<=-12,"Integrated loudness outside advisory range"),
                    (values["input_tp"]>-1,"True peak above advisory ceiling"),
                    (values["input_lra"]>12,"Wide loudness range")) if condition])

def measure(video):
    result=subprocess.run(["ffmpeg","-hide_banner","-nostats","-i",str(video),"-vn",
        "-af","loudnorm=I=-16:TP=-2:LRA=7:print_format=json","-f","null","-"],
        capture_output=True,text=True,check=True,timeout=120)
    return parse(result.stderr)

def report(out):
    data=measure(out/"short.mp4")
    (out/"audio-quality.json").write_text(json.dumps(data,indent=2))
    print("Master audio:",json.dumps(data),flush=True)
    return data

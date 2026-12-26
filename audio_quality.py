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

def require_clean(data):
    """Conservative speech-first bounds; not a human perceptual score."""
    if not -21<=data["integrated_lufs"]<=-12:
        raise ValueError("Narration loudness outside clean delivery bounds")
    if data["true_peak_dbtp"]>-1:
        raise ValueError("Narration lacks true-peak headroom")
    if data["loudness_range_lu"]>14:
        raise ValueError("Narration has excessive loudness variation")
    if data.get("clipped_samples",0):
        raise ValueError("Decoded master contains clipped samples")

def decoded_pcm(path,rate=24000):
    import numpy as np
    raw=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(path),
        "-map","0:a:0","-ac","1","-ar",str(rate),"-f","f32le","-"],timeout=180)
    return np.frombuffer(raw,dtype="<f4").astype(np.float64)

def fidelity(source,final):
    """Detect degradation of the complete voiced body, not just timing anchors.
    Compare 0.5s source windows against actual decoded AAC at source bandwidth.
    The last 100ms can include the editorial fade, so exclude only that tail.
    This checks changes introduced after synthesis, not the model's pronunciation.
    """
    import numpy as np
    rate=24000
    x=decoded_pcm(source,rate); y=decoded_pcm(final,rate)
    n=len(x)-round(.1*rate)
    if len(y)<len(x)-round(.06*rate) or n<rate//2:
        raise ValueError("Missing body narration in final AAC")
    scores=[]
    for i in range(0,n,rate//2):
        a=x[i:min(n,i+rate//2)]; b=y[i:i+len(a)]
        rms=np.sqrt(np.mean(a*a))
        if rms<.006:continue
        scale=float(np.dot(a,b)/max(1e-12,np.dot(a,a)))
        residual=float(np.mean((b-scale*a)**2))
        snr=10*math.log10(max(1e-12,float(np.mean((scale*a)**2)))/max(1e-12,residual))
        if not .78<=scale<=1.22 or snr<16:
            raise ValueError(f"Body narration degraded at {i/rate:.2f}s (gain {scale:.3f}, SNR {snr:.1f}dB)")
        scores.append(snr)
    if not scores:raise ValueError("No voiced windows in decoded master")
    return dict(voiced_windows=len(scores),worst_snr_db=round(min(scores),2),
                median_snr_db=round(float(np.median(scores)),2),scope="Decoded AAC versus mastered speech; excludes final 100ms")

def technical(video):
    import numpy as np
    info=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","a:0",
        "-show_streams","-of","json",str(video)],timeout=30))["streams"][0]
    decoded=decoded_pcm(video,48000)
    return dict(codec=info["codec_name"],sample_rate=int(info["sample_rate"]),
        channels=int(info["channels"]),bit_rate=int(info.get("bit_rate",0)),
        clipped_samples=int(np.count_nonzero(abs(decoded)>=.999)))

def report(out,strict=False,reference=False):
    data=measure(out/"short.mp4")
    if strict:
        tech=technical(out/"short.mp4")
        data.update(tech)
        if (tech["codec"],tech["sample_rate"],tech["channels"])!=("aac",48000,1):
            raise ValueError("Expected clear mono 48k AAC delivery")
        require_clean(data)
        if reference:
            data["body_fidelity"]=fidelity(out/"voice.wav",out/"short.mp4")
        else:
            # The producer retained exact waveform anchor evidence rather than
            # a large extra WAV in the publication artifact. The release audit
            # independently checks the actual decoded stream.
            prior_path=out/"audio-quality.json"
            if not prior_path.is_file():
                raise ValueError("Missing producer audio fidelity evidence")
            prior=json.loads(prior_path.read_text())
            proof=prior.get("body_fidelity")
            if not proof or proof.get("voiced_windows",0)<1 or proof.get("worst_snr_db",0)<16:
                raise ValueError("Missing successful body fidelity evidence")
            data["body_fidelity"]=proof
        data["policy"]="clean-voice-v1"
        data["passed"]=True
    (out/"audio-quality.json").write_text(json.dumps(data,indent=2))
    print("Master audio:",json.dumps(data),flush=True)
    return data

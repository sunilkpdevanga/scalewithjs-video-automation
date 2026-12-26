"""No-publish validation of the actual CPU Kokoro production voice path.

Exercise a complete episode-length narration, mastered closing, production
AAC concatenation, waveform fidelity and word clocks. No fake video or
substitute TTS. Native visual validation runs independently.
"""
import json
from pathlib import Path
import subprocess
import time
from render import narrate, EXPORT_RATE, VOICE_BITRATE
from outro import voice, CARD
from audio_quality import measure,technical,require_clean,fidelity
from soundtrack import mix

SCENES=[
    ("The request","The starting point","The engineer opens a laptop and requests a web page. The device needs to locate the server that hosts the content."),
    ("Name resolution","A coordinated lookup","The resolver checks its cache for a matching address. If the entry has expired, it asks other name servers for an updated answer."),
    ("The response","Return the address","The resolver returns the address to the device, which can establish a connection with the server and fetch the requested information."),
    ("The benefit","Why caching matters","Caching reduces repeated lookups and shortens the time between opening an application and receiving useful information.")
]

def run(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    start=time.monotonic()
    edges,cues=narrate(out,SCENES,short=True,whole_sentences=True)
    (out/"speech-clock.json").write_text(json.dumps(dict(edges=edges,cues=cues),indent=2))
    voice(out)
    mix(out,edges)
    end=edges[-1]
    # All input is mastered PCM; exactly the same concat audio filters used
    # by outro.close, including tiny final boundary fade and lead-in silence.
    from outro import audio_filters
    af=audio_filters("0:a","1:a",end)
    result=out/"ScaleWithJS-production-voice.m4a"
    subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-i",str(out/"mix.wav"),"-i",str(out/"closing.wav"),
                    "-filter_complex",af+";[a][speech]concat=n=2:v=0:a=1[master]",
                    "-map","[master]","-c:a","aac","-ar",str(EXPORT_RATE),"-b:a",VOICE_BITRATE,
                    "-movflags","+faststart",str(result)],timeout=90,check=True)
    quality=measure(result);quality.update(technical(result));require_clean(quality)
    quality["body_fidelity"]=fidelity(out/"voice.wav",result)
    duration=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration",
        "-of","default=nk=1:nw=1",str(result)],text=True))
    if abs(duration-(end+CARD))>.08:raise ValueError("Complete voice duration mismatch")
    words=[(a,b,w) for _,_,group in cues for a,b,w in group]
    if not all(0<=a<b<=end for a,b,w in words):raise ValueError("Narration clock outside body")
    report=dict(policy="clean-voice-v1",model="Kokoro-82M / af_heart",production_neural_voice=True,
                body_seconds=round(end,3),duration_seconds=round(duration,3),words=len(words),
                scenes=len(SCENES),quality=quality,seconds=round(time.monotonic()-start,2),
                full_length_audio=True,full_length_video=False,published=False)
    (out/"voice-validation.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2),flush=True)
    return report

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    run(p.parse_args().out)

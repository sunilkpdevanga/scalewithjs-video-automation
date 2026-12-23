import json, subprocess, pathlib, sys, wave
from cinematic import frames, W, H
from PIL import Image, ImageDraw, ImageFont
from kokoro import KPipeline
import numpy as np
import soundfile as sf
pipeline = KPipeline(lang_code='a', repo_id='hexgrad/Kokoro-82M')
P=pathlib.Path
out=P("output"); out.mkdir(exist_ok=True)
topic=json.loads(P(sys.argv[1] if len(sys.argv)>1 else "content/stampede.json").read_text())
def run(*args): subprocess.run(args,check=True)
def font(n): return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",n)
def wrap(draw,s,f,width):
    lines=[]; line=""
    for word in s.split():
        test=(line+" "+word).strip()
        if draw.textlength(test,font=f)>width and line: lines.append(line); line=word
        else: line=test
    return lines+[line]
def center(draw,s,y,f,color):
    for line in wrap(draw,s,f,940):
        draw.text((540,y),line,font=f,fill=color,anchor="mt"); y+=f.size+12
    return y
segments=[]; elapsed=0; captions=[]
for i,(title,subtitle,narration) in enumerate(topic["scenes"]):
    wav=out/f"{i}.wav"
    chunks=[audio for _,_,audio in pipeline(narration, voice="af_heart", speed=1.08)]
    if not chunks: raise RuntimeError("Neural narration returned no audio")
    raw=out/f"{i}-raw.wav"
    sf.write(str(raw),np.concatenate(chunks),24000,subtype="PCM_16")
    run("ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(raw),"-af","loudnorm=I=-16:TP=-2:LRA=7","-ar","48000","-ac","1","-c:a","pcm_s16le",str(wav))
    with wave.open(str(wav)) as w: duration=w.getnframes()/w.getframerate()
    mp4=out/f"{i}.mp4"
    proc=subprocess.Popen(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r","30","-i","pipe:0","-i",str(wav),"-vf","scale=1080:1920","-t",str(duration),"-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p","-c:a","aac","-ar","48000",str(mp4)],stdin=subprocess.PIPE)
    try:
        for frame in frames(i,title,subtitle,duration): proc.stdin.write(frame)
    finally:
        proc.stdin.close()
        if proc.wait(): raise RuntimeError("Cinematic encode failed")
    segments.append("file '"+mp4.name+"'")
    captions.append((elapsed,elapsed+duration,narration)); elapsed+=duration
(out/"concat.txt").write_text("\n".join(segments))
run("ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(out/"concat.txt"),"-c","copy",str(out/"short.mp4"))
def stamp(t):
    ms=round(t*1000); return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"
(out/"captions.srt").write_text("\n\n".join(f"{i+1}\n{stamp(a)} --> {stamp(b)}\n{s}" for i,(a,b,s) in enumerate(captions))+"\n")
print("Narration seconds:",elapsed)

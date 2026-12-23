import json, subprocess, pathlib, sys, wave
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
    im=Image.new("RGB",(1080,1920),"#0b1220"); d=ImageDraw.Draw(im)
    center(d,"SCALEWITHJS  /  BEYOND THE STACK",100,font(34),"#60a5fa")
    center(d,title,240,font(78),"white"); center(d,subtitle,480,font(48),"#cbd5e1")
    for x in (180,420,660,900):
        d.rounded_rectangle((x-90,650,x+90,750),20,fill="#243449",outline="#64748b",width=4)
        d.text((x,700),"CLIENT",font=font(25),anchor="mm",fill="white")
        d.line((x,750,540,900),fill="#fbbf24",width=6)
    d.rounded_rectangle((340,900,740,1040),24,fill="#7f1d1d",outline="#f87171",width=5)
    d.text((540,970),"REDIS",font=font(52),anchor="mm",fill="white")
    if i>=2:
        for x in ([420,480,540,600,660] if i in (2,3) else [540]):
            d.line((x,1040,x,1190),fill="#f87171" if i<4 else "#34d399",width=10)
    d.rounded_rectangle((310,1190,770,1330),24,fill="#243449",outline="#64748b",width=4)
    d.text((540,1260),"DATABASE",font=font(46),anchor="mm",fill="white")
    center(d,narration,1410,font(40),"white")
    center(d,"@scalewithjs",1800,font(36),"#60a5fa")
    png=out/f"{i}.png"; im.save(png)
    mp4=out/f"{i}.mp4"
    run("ffmpeg","-hide_banner","-loglevel","error","-y","-loop","1","-i",str(png),"-i",str(wav),"-vf","scale=2160:3840,zoompan=z='min(zoom+0.0003,1.04)':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=1080x1920:fps=30","-t",str(duration),"-c:v","libx264","-preset","ultrafast","-pix_fmt","yuv420p","-c:a","aac","-ar","48000",str(mp4))
    segments.append("file '"+mp4.name+"'")
    captions.append((elapsed,elapsed+duration,narration)); elapsed+=duration
(out/"concat.txt").write_text("\n".join(segments))
run("ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(out/"concat.txt"),"-c","copy",str(out/"short.mp4"))
def stamp(t):
    ms=round(t*1000); return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"
(out/"captions.srt").write_text("\n\n".join(f"{i+1}\n{stamp(a)} --> {stamp(b)}\n{s}" for i,(a,b,s) in enumerate(captions))+"\n")
print("Narration seconds:",elapsed)

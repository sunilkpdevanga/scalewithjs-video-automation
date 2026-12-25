"""Curated illustrations. Never search for arbitrary footage during publication."""
from hashlib import sha256
import math
import subprocess
import urllib.request

# Each source was reviewed for its framing, rights and usable interval.
# No source audio is decoded or included.
SOURCES = {
    "lab": ("Video_laboratorio.webm",
            "3c1bfb97616cc6b65c793aa2b1fda567eb53238fd1664c2360d7832ecf719e9d",
            "Experienciausuario, CC0", "Illustrative laboratory footage"),
    "mistletoe": ("Viscum_album_fruit.jpg",
            "4d1e41993d4d71d10ba9342b2b6cd48048edc24fc7b08abd7036ba60f144d3a3",
            "Nova, https://creativecommons.org/licenses/by/2.5/", "European mistletoe"),
    "seedling": ("Plants_and_Humans_-_Timelapse_Video.webm",
            "8c46442ba442eca9199e8276ac81ee2def1dd6436642429658f328cdb4bed43d",
            "Survival Gardener, https://creativecommons.org/licenses/by/3.0/", "Bean seedling time-lapse"),
}
WORDS = {
    "lab": "scientist scientists researcher researchers botanist botanists laboratory lab",
    "seedling": "plant plants seed seeds seedling seedlings sprout sprouts germination",
    "mistletoe": "mistletoe",
    "helix": "genome genomes dna gene genes genetic genetics",
}
LOOKUP = {w:key for key,line in WORDS.items() for w in line.split()}


def subject(words, index):
    word = words[index][0]
    context={w for w,_ in words}
    if word=="home" and index+1<len(words) and words[index+1][0] in {"network","networking","wifi","router"}:
        return "network"
    if word=="traffic" and context & {"service","network","networking","request","requests","router","server","cache","internet","application","balancer"} and not context & {"car","cars","road","roads","vehicle","vehicles","bridge","driving"}:
        return "network"
    if word in ("plant","plants") and index and words[index-1][0] in (
            "power","nuclear","treatment","chemical","manufacturing","industrial","mistletoe"):
        return None
    return LOOKUP.get(word)


def cut_plan(event, fallback, fps, subjects=None):
    """Keep the subject across function words. Cut at the next concrete noun."""
    words = event["spoken"]
    first,stop = [math.ceil(event[k]*fps) for k in ("start","end")]
    if stop <= first:
        return
    from subject_media import matches
    exact = matches(words,event.get("subjects",[]))
    cuts = [(first, fallback, event["at"])]
    for i, (word, time) in enumerate(words):
        if i in exact and exact[i] is None:
            continue
        kind = exact.get(i) or subject(words,i)
        if not kind and word not in LOOKUP and subjects and fallback!="bridge":
            kind=subjects.get(word.rstrip("s"))
        if i not in exact and kind and kind not in LOOKUP.values() and time-cuts[-1][0]/fps < .85:
            continue
        if not kind or kind==cuts[-1][1]:
            continue
        frame = max(first,math.ceil(time*fps))
        if frame>=stop:
            continue
        if frame-cuts[-1][0]<round(.28*fps):
            cuts[-1] = (cuts[-1][0],kind,time)
        else:
            cuts.append((frame,kind,time))
    for i,(start,kind,at) in enumerate(cuts):
        end = cuts[i+1][0] if i+1<len(cuts) else stop
        yield dict(subject=kind,first=start,stop=end,at=at,
                   words=[[w,t] for w,t in words if start<=math.ceil(t*fps)<end])


def credits(plan):
    result=[]
    for key in sorted({s["subject"] for s in plan} & SOURCES.keys()):
        file,_,license,label=SOURCES[key]
        result.append(f"{label} — {license} https://commons.wikimedia.org/wiki/File:{file}")
    if not result:
        return ""
    return "\n\nIllustrative visuals (cropped, annotated or retimed). People shown are not identified as the study authors.\n"+"\n".join(result)


def source(folder, kind):
    name,digest,_,_=SOURCES[kind]
    path=folder/name
    if not path.exists():
        # Wikimedia's canonical CDN shard for each reviewed asset.
        shard={"lab":"d/d4","mistletoe":"c/cb","seedling":"8/88"}[kind]
        url=f"https://upload.wikimedia.org/wikipedia/commons/{shard}/{name}"
        req=urllib.request.Request(url,headers={"User-Agent":"ScaleWithJS/1.0 (https://github.com/sunilkpdevanga)"})
        with urllib.request.urlopen(req,timeout=35) as response:
            data=response.read(20_000_001)
        if sha256(data).hexdigest()!=digest:
            raise ValueError("Unreviewed source change: "+name)
        path.write_bytes(data)
    if sha256(path.read_bytes()).hexdigest()!=digest:
        raise ValueError("Source verification failed: "+name)
    return path


def film(folder,kind,count,fps,pipe):
    path=source(folder,kind)
    seconds=count/fps
    args=[]
    if kind=="mistletoe":
        args=["-loop","1","-framerate",str(fps)]
        # The specimen stays fixed while a moving magnifier resolves berry detail.
        plate="crop=1080:1080:370:70"
    else:
        start,span=(.12,6.6) if kind=="lab" else (35.35,3.1)
        args=["-ss",str(start),"-t",str(span)]
        rate=seconds/span if kind=="seedling" else max(1,seconds/span)
        plate=f"setpts=(PTS-STARTPTS)*{rate:.8f},fps={fps},tpad=stop_mode=clone:stop_duration=0.1,"
        plate+=("crop=1080:1080:420:0" if kind=="lab" else "crop=704:704:288:8,scale=1080:1080:flags=lanczos")
    graph=plate+",setsar=1,pad=1080:1920:0:420:color=0x06101C"
    if kind=="mistletoe":
        graph=(
            plate+",split=2[base][magnify];"
            f"[magnify]crop=332:244:x='220+320*min(1,t/{seconds:.5f})':y=465,scale=540:396:flags=lanczos,"
            "drawbox=x=0:y=0:w=iw:h=ih:color=0x79F4D8:t=5,"
            "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
            "text='FRUIT DETAIL':x=18:y=18:fontsize=24:fontcolor=white:box=1:boxcolor=black@0.76:boxborderw=8[lens];"
            "[base][lens]overlay=x='510+570*max(0,1-t/0.55)':y=16,"
            "pad=1080:1920:0:420:color=0x06101C"
        )
    subprocess.run(["ffmpeg","-nostdin","-v","error","-filter_threads","2",*args,"-i",path,
                    "-map","0:v:0","-an","-vf",graph,"-frames:v",str(count),"-pix_fmt","rgb24",
                    "-f","rawvideo","pipe:1"],stdout=pipe,check=True)

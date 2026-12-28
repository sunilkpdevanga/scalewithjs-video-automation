"""Grounded cover artwork: real audited frames, editorial typography, no paid assets."""
import hashlib
import io
import json
import math
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

POLICY = "grounded-cover-v2"
MAX_BYTES = 2_000_000
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024*1024), b""):
            digest.update(block)
    return digest.hexdigest()


def metadata(topic,digest=None):
    from content_optimization import upload_description
    title=topic["title"]
    if not 0<len(title)<=100 or any(c in title for c in "<>\n"):
        raise ValueError("Invalid upload title")
    result=dict(title=title, description=upload_description(topic),
                seo_keywords=topic.get("seo_keywords",[]))
    if topic.get("narration_policy")=="concept-qa-v1" and digest:
        from content_optimization import public_upload_tags
        result["tags"]=public_upload_tags(topic,digest)
    return result


def size_for(topic):
    return (1280,720) if topic.get("format")=="video" else (1080,1920)


def topic_copy(topic):
    if topic.get("catalog_id"):
        from catalog_index import by_id
        row=by_id(topic["catalog_id"])
        return row["product"],row["feature"]
    return "ScaleWithJS",topic["title"]


def sample_times(events,duration):
    """Sample early, mechanism and payoff cuts, not outro or arbitrary timestamps."""
    rows=[]
    for e in events:
        start,end=float(e.get("start",0)),float(e.get("end",0))
        if 0<=start<end<=duration+.1:
            rows.append(dict(seconds=round(start+.80*(end-start),3),scene_id=e.get("scene_id"),
                        subject=str(e.get("native_primary") or e.get("prop") or ""),
                        entities=[str(x.get("id","")) for x in e.get("adaptive_entities",[])],
                        text=" ".join(str(x[0]) for x in e.get("spoken",[]) if x)
                        or str(e.get("phrase","")),start=start,end=end))
    if rows:
        rows.sort(key=lambda r:r["seconds"])
        if len(rows)>18:
            rows=[rows[round(i*(len(rows)-1)/17)] for i in range(18)]
        return rows
    # Legacy/manual artifact with no direction metadata: avoid the closing card.
    return [dict(seconds=round(duration*f,3),scene_id=None,text="") for f in (.06,.16,.28,.43,.58,.70)]


def extract(video,row,search):
    from PIL import Image,ImageOps,ImageFilter,ImageStat
    from content_optimization import words
    raw=subprocess.check_output(["ffmpeg","-v","error","-threads","1","-ss",
        str(row["seconds"]),"-i",str(video),"-frames:v","1","-an","-c:v","png",
        "-threads","1","-f","image2pipe","-"],timeout=18)
    with Image.open(io.BytesIO(raw)) as source:
        im=source.convert("RGB")
    w,h=im.size
    # The mastered vertical layout reserves the lower third for captions and
    # the very top for branding. Preserve the large central scene subject.
    if h>w:
        im=im.crop((0,round(.17*h),w,round(.68*h)))
    gray=im.convert("L").resize((128,96))
    contrast=ImageStat.Stat(gray).stddev[0]
    brightness=ImageStat.Stat(gray).mean[0]
    edges=ImageStat.Stat(gray.filter(ImageFilter.FIND_EDGES)).mean[0]
    overlap=len(search & set(words(row["text"])))
    primary_overlap=len(search & set(words(row.get("subject",""))))
    score=contrast+min(edges,30)*.8-abs(brightness-120)*.20+min(3,overlap)*3+min(2,primary_overlap)*35
    return dict(row,score=round(score,3),contrast=round(contrast,3),image=im,
                usable=contrast>=12 and 24<=brightness<=232)


def choose(candidates):
    from PIL import ImageChops,ImageStat,ImageOps
    valid=[c for c in candidates if c["usable"]]
    if not valid:
        raise ValueError("No usable cover frame")
    first,last=min(c["seconds"] for c in valid),max(c["seconds"] for c in valid)
    span=last-first
    early=max((c for c in valid if c["seconds"]<=first+span*.23),key=lambda c:c["score"])
    def distance(c):
        a=ImageOps.fit(early["image"],(64,64)).convert("RGB")
        b=ImageOps.fit(c["image"],(64,64)).convert("RGB")
        return sum(ImageStat.Stat(ImageChops.difference(a,b)).mean)/(3*255)
    late=[c for c in valid if c["seconds"]>=first+span*.73 and c is not early]
    different=[c for c in late if distance(c)>=.065]
    if different:
        def payoff_score(c):
            shared=set(early.get("entities",[])) & set(c.get("entities",[]))
            from content_optimization import words
            action_words={"shows","displays","opens","returns","receives","resumes","completes","confirms","decodes","delivers","reaches","activates","restores","plays","accepts","connects"}
            action=bool(set(words(c.get("text",""))) & action_words)
            return c["score"]+20*distance(c)+55*bool(shared)+30*action+10*(c["seconds"]-first)/max(span,1)
        second=max(different,key=payoff_score)
        return [early,second]
    return [max(valid,key=lambda c:c["score"])]


def palette(topic):
    import colorsys
    seed=hashlib.sha256(str(topic.get("theme") or topic.get("id") or topic["title"]).encode()).digest()
    hue=int.from_bytes(seed[:2],"big")/65536
    def rgb(h,s,v):
        return tuple(round(255*x) for x in colorsys.hsv_to_rgb(h%1,s,v))
    return rgb(hue,.68,.98),rgb(hue+.47,.60,.96)


def fit_text(draw,text,width,height,maxsize,*,maxlines=3):
    from PIL import ImageFont
    # Do not silently cut words from factual copy. Wrap and shrink as needed.
    text=" ".join(text.split())
    for scale in range(maxsize,15,-2):
        font=ImageFont.truetype(FONT,scale)
        lines=[];line=""
        for word in text.split():
            trial=f"{line} {word}".strip()
            if line and draw.textlength(trial,font=font)>width:
                lines.append(line);line=word
            else:line=trial
        if line:lines.append(line)
        spacing=round(scale*.12)
        box=draw.multiline_textbbox((0,0),"\n".join(lines),font=font,spacing=spacing)
        if len(lines)<=maxlines and box[2]-box[0]<=width and box[3]-box[1]<=height:
            return "\n".join(lines),font,spacing
    raise ValueError("Cover text does not fit")


def artwork(topic,selected):
    from PIL import Image,ImageDraw,ImageOps,ImageEnhance,ImageFilter
    w,h=size_for(topic); accent,other=palette(topic)
    # Soft dramatic gradients, clean framing and a distinct warm/cool palette
    # based on the episode theme. All hero imagery comes from the actual master.
    tiny=Image.new("RGB",(96,96))
    pixels=tiny.load()
    for y in range(96):
        for x in range(96):
            a=max(0,1-math.hypot(x/96-.05,y/96-.28))**2*.38
            b=max(0,1-math.hypot(x/96-.95,y/96-.72))**2*.32
            pixels[x,y]=tuple(min(255,round(10+a*accent[i]+b*other[i])) for i in range(3))
    canvas=tiny.resize((w,h),Image.Resampling.BICUBIC)
    draw=ImageDraw.Draw(canvas)
    product,feature=topic_copy(topic)
    margin=round(w*.061)
    def text(value,x,y,width,height,maxsize,color,maxlines=3):
        lines,font,spacing=fit_text(draw,value,width,height,maxsize,maxlines=maxlines)
        draw.multiline_text((x,y),lines,font=font,fill=color,spacing=spacing,
                            stroke_width=1,stroke_fill=(8,12,21))
    def panel(candidate,x,y,pw,ph,color):
        draw.rounded_rectangle((x-5,y-5,x+pw+5,y+ph+5),radius=34,fill=color)
        shot=ImageOps.fit(candidate["image"],(pw,ph),method=Image.Resampling.LANCZOS,centering=(.5,.72))
        shot=ImageEnhance.Contrast(shot).enhance(1.09)
        shot=ImageEnhance.Color(shot).enhance(1.08).filter(ImageFilter.UnsharpMask(radius=1.25,percent=100,threshold=4))
        mask=Image.new("L",(pw,ph));ImageDraw.Draw(mask).rounded_rectangle((0,0,pw-1,ph-1),radius=29,fill=255)
        canvas.paste(shot,(x,y),mask)
    text(product,margin,round(h*.04),w-2*margin,round(h*.075),round(w*.052),accent,maxlines=2)
    text(feature.upper(),margin,round(h*.115),w-2*margin,round(h*.155),round(w*.113),(255,255,255))
    if h>w:
        if len(selected)==2:
            pw=w-2*margin;ph=round(h*.276)
            panel(selected[0],margin,round(h*.31),pw,ph,accent)
            panel(selected[1],margin,round(h*.64),pw,ph,other)
            # Simple motion direction, not a claim that the second state fixes anything.
            cx=w//2;cy=round(h*.614)
            draw.line((cx,cy-21,cx,cy+21),fill=(255,255,255),width=9)
            draw.polygon([(cx,cy+26),(cx-20,cy+2),(cx+20,cy+2)],fill=(255,255,255))
        else:
            panel(selected[0],margin,round(h*.31),w-2*margin,round(h*.60),accent)
    else:
        y=round(h*.33);ph=round(h*.57)
        pw=(w-2*margin-30)//2 if len(selected)==2 else w-2*margin
        for i,c in enumerate(selected):
            panel(c,margin+i*(pw+30),y,pw,ph,(accent,other)[i])
    text("ScaleWithJS",margin,round(h*.94),w-2*margin,round(h*.055),round(w*.033),(236,239,250),maxlines=1)
    return canvas


def select(out,topic=None,events=None):
    from content_optimization import words
    out=Path(out);video=out/"short.mp4"
    if topic is None:topic=json.loads((out/"review.json").read_text())["topic"]
    if events is None:
        events=json.loads((out/"direction.json").read_text()) if (out/"direction.json").is_file() else []
    duration=float(subprocess.check_output(["ffprobe","-v","error","-show_entries",
        "format=duration","-of","csv=p=0",str(video)],timeout=12))
    if not math.isfinite(duration) or duration<=0:raise ValueError("Invalid cover source duration")
    search=set(words(" ".join(topic_copy(topic))))
    samples=sample_times(events,duration)
    candidates=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures=[pool.submit(extract,video,row,search) for row in samples]
        for future in futures:
            try:candidates.append(future.result())
            except (OSError,ValueError,subprocess.SubprocessError):continue
    selected=choose(candidates)
    canvas=artwork(topic,selected)
    tmp=out/"thumbnail.tmp"
    for quality in (94,88,78,65):
        canvas.save(tmp,format="JPEG",quality=quality,optimize=True,subsampling=0)
        if tmp.stat().st_size<=MAX_BYTES:break
    if tmp.stat().st_size>MAX_BYTES:raise ValueError("Cover exceeds size limit")
    tmp.replace(out/"thumbnail.jpg")
    safe=lambda c:{k:v for k,v in c.items() if k!="image"}
    digest=sha(video)
    report=dict(policy=POLICY,video_sha256=digest,thumbnail_sha256=sha(out/"thumbnail.jpg"),
                size=list(canvas.size),layout="story-pair" if len(selected)==2 else "hero",
                selected=[safe(c) for c in selected],candidates=[safe(c) for c in candidates],
                metadata=metadata(topic,digest),source="actual-master-frames")
    (out/"thumbnail-report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False))
    (out/"upload-metadata.json").write_text(json.dumps(report["metadata"],indent=2,ensure_ascii=False))
    print("Custom cover:",report["layout"],report["size"],[c["seconds"] for c in selected],flush=True)
    return verify(out,topic,report["video_sha256"])


def verify(out,topic,digest):
    from PIL import Image
    out=Path(out);path=out/"thumbnail.jpg"
    report=json.loads((out/"thumbnail-report.json").read_text())
    if (report.get("policy")!=POLICY or report.get("video_sha256")!=digest
        or report.get("thumbnail_sha256")!=sha(path) or report.get("metadata")!=metadata(topic,digest)
        or json.loads((out/"upload-metadata.json").read_text())!=report["metadata"]
        or not 0<path.stat().st_size<=MAX_BYTES):
        raise ValueError("Missing or inconsistent cover evidence")
    with Image.open(path) as im:
        if im.format!="JPEG" or im.size!=size_for(topic) or list(im.size)!=report.get("size"):
            raise ValueError("Invalid cover image format")
        im.verify()
    return path


def ensure(out,topic=None,digest=None):
    out=Path(out)
    if topic is None:topic=json.loads((out/"review.json").read_text())["topic"]
    actual=sha(out/"short.mp4")
    if digest is not None and actual!=digest:raise ValueError("Cover source differs from reviewed video")
    try:return verify(out,topic,actual)
    except (ValueError,OSError,KeyError):return select(out,topic)


if __name__=="__main__":
    ensure(Path(sys.argv[1]))

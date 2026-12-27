"""Resolve only concrete spoken noun phrases to checked documentary inserts."""
import hashlib
import html
import json
import math
import re
import subprocess
import time
import urllib.parse
import urllib.request
from functools import lru_cache
from pathlib import Path

PREFIX="media:"
AGENT="ScaleWithJS/1.0 (https://github.com/sunilkpdevanga)"
BLOCKED=re.compile(r"\b(nude|nudity|porn|naked|sexual|gore|corpse|blood|dead|injury|suicide|execution|logo|cartoon|animation|rendering|diagram|map|screenshot|illustration|painting|poster|drawing|music|concert|song|children|child|portrait|selfie|celebrity|watermark)\b",re.I)


def phrase(value):
    value=" ".join(value.lower().split())
    if (not re.fullmatch(r"[a-z]{2,18}(?: [a-z]{2,18}){0,2}",value)
            or len(value)>25 or BLOCKED.search(value)):
        raise ValueError("Choose a safe concrete noun phrase of up to three words")
    return value


def read(url,limit):
    req=urllib.request.Request(url,headers={"User-Agent":AGENT})
    with urllib.request.urlopen(req,timeout=18) as resp:
        if urllib.parse.urlsplit(resp.url).netloc!=urllib.parse.urlsplit(url).netloc:
            raise ValueError("Unexpected redirect")
        data=resp.read(limit+1)
        if len(data)>limit:
            raise ValueError("Over media limit")
        return data


_search_resume = 0.0


def query(subject,mode):
    global _search_resume
    # Only full-text search uses Cirrus. Direct page and category APIs remain usable.
    search = mode in ("video","bitmap")
    if search and time.monotonic() < _search_resume:
        return []
    params=dict(action="query",format="json",prop="imageinfo",iiprop="url|size|mime|extmetadata",
                iiextmetadatafilter="LicenseShortName|LicenseUrl|Artist|Restrictions|ImageDescription")
    if mode=="article":
        host="en.wikipedia.org"
        params.update(generator="images",titles=subject,redirects=1,gimlimit=32)
    elif mode=="category":
        host="commons.wikimedia.org"
        plural=subject if subject.endswith("s") else subject+("es" if subject.endswith(("o","ch","sh","x")) else "s")
        params.update(generator="categorymembers",gcmtitle="Category:"+plural.capitalize(),
                      gcmtype="file",gcmlimit=45)
    else:
        host="commons.wikimedia.org"
        params.update(generator="search",gsrnamespace=6,gsrlimit=18,
                      gsrsearch=subject+' filetype:'+mode)
    url="https://"+host+"/w/api.php?"+urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            payload=json.loads(read(url,2_000_000))
            if "error" not in payload:
                return payload.get("query",{}).get("pages",{}).values()
            code = payload["error"].get("code")
            print("Visual search",mode,code,flush=True)
            if search and code == "cirrussearch-too-busy-error":
                _search_resume = time.monotonic()+120
                return []
        except (OSError,ValueError) as exc:
            print("Visual search retry",mode,type(exc).__name__,flush=True)
        if attempt<2:
            time.sleep(2**attempt)
    return []


def clean(value):
    return " ".join(re.sub("<[^>]*>"," ",html.unescape(value)).split())


def candidate(row,term):
    info=row["imageinfo"][0]
    url=info["url"].partition("?")[0]
    if not re.fullmatch(r"https://upload\.wikimedia\.org/wikipedia/commons/[a-f0-9]/[a-f0-9]{2}/[^/?#]+",url):
        return
    video=info["mime"]=="video/webm"
    if (not video and info["mime"]!="image/jpeg" or min(info["width"],info["height"])<(720 if video else 1080)
            or info["size"]>(28_000_000 if video else 12_000_000)
            or info["width"]*info["height"]>(9_000_000 if video else 42_000_000)):
        return
    meta=info["extmetadata"]
    def field(key):
        return clean(meta.get(key,{}).get("value",""))
    name=row["title"].removeprefix("File:")
    author=field("Artist")
    lic=field("LicenseShortName")
    if (field("Restrictions") or not 1<=len(author)<=100 or re.search(r"[<>@]|https?://",author)
            or BLOCKED.search(re.sub(r"[_-]"," ",name+" "+field("ImageDescription")))):
        return
    if lic=="CC0":
        license_url="https://creativecommons.org/publicdomain/zero/1.0/"
    elif re.fullmatch(r"CC BY (?:2\.0|2\.5|3\.0|4\.0)",lic):
        license_url="https://creativecommons.org/licenses/by/"+lic.split()[-1]+"/"
        if field("LicenseUrl").replace("http:","https:").rstrip("/")!=license_url.rstrip("/"):
            return
    else:
        return
    tokens=lambda s:{(w[:-2] if w.endswith("oes") else w.rstrip("s")) for w in re.findall("[a-z]+",s.lower())}
    if not tokens(term)<=tokens(name+" "+field("ImageDescription")[:300]):
        return
    return dict(url=url,author=author,license=license_url,video=video,
                page="https://commons.wikimedia.org/wiki/File:"+urllib.parse.quote(name.replace(" ","_"),safe=""),
                title_match=tokens(term)<=tokens(name))


@lru_cache(maxsize=1)
def classifier():
    import torch
    from transformers import CLIPModel,CLIPProcessor
    from runner_resources import cpu_threads
    torch.set_num_threads(cpu_threads())
    name="openai/clip-vit-base-patch32"
    return CLIPModel.from_pretrained(name).eval(),CLIPProcessor.from_pretrained(name,use_fast=False)


def verify_pixels(images,term):
    import torch
    model,processor=classifier()
    prompts=["a documentary photograph of "+term, "a different object", "a drawing or text or logo",
             "a nude person","a disturbing violent scene","a portrait of a person"]
    data=processor(images=images,text=prompts,padding=True,return_tensors="pt")
    with torch.inference_mode():
        scores=model(**data).logits_per_image
    # Require the target to win on every sampled crop as well as an absolute floor.
    if not bool(((scores[:,0]>=21)&(scores[:,0]>scores[:,1:].max(dim=1).values+1)).all()):
        raise ValueError("Visual does not clearly depict "+term)
    return round(scores[:,0].min().item(),2)


def inspect(path,video,term):
    from PIL import Image
    if video:
        info=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format",
                        "-of","json",path],timeout=10))
        if len(info["streams"])!=1 or info["streams"][0]["codec_name"] not in ("vp8","vp9","av1"):
            raise ValueError("Use silent video only")
        duration=float(info["format"]["duration"])
        if not 3<=duration<=300:
            raise ValueError("Unsupported clip length")
        span=min(8,duration-.4)
        images=[]
        for pos in (.05,.5,.95):
            pixels=subprocess.check_output(["ffmpeg","-loglevel","error","-ss",str(.1+pos*span),
                "-i",path,"-an","-frames:v","1","-vf","scale=336:336:force_original_aspect_ratio=increase,crop=336:336",
                "-pix_fmt","rgb24","-f","rawvideo","-"],timeout=15)
            images.append(Image.frombytes("RGB",(336,336),pixels))
    else:
        span=0
        with Image.open(path,formats=["JPEG"]) as im:
            if im.width*im.height>42_000_000 or min(im.size)<1080:
                raise ValueError("Unsafe or undersized photograph")
            from PIL import ImageOps
            images=[ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"),(336,336))]
    return span,verify_pixels(images,term)



def openverse_options(term):
    """Independent search index; accept only explicit CC0/CC BY records."""
    url="https://api.openverse.org/v1/images/?"+urllib.parse.urlencode(
        dict(q=term,license="cc0,by",page_size=20,mature="false"))
    payload=json.loads(read(url,2_000_000))
    for row in payload.get("results",[]):
        asset=row.get("url") or ""
        page=row.get("foreign_landing_url") or ""
        author=row.get("creator") or ""
        title=row.get("title") or ""
        lic=row.get("license_url") or ""
        # Restrict downloads to known institutional hosts, not arbitrary URLs.
        if urllib.parse.urlsplit(asset).hostname not in ("live.staticflickr.com","farm1.staticflickr.com","images.metmuseum.org","ids.si.edu"):
            continue
        if not asset.startswith("https://") or not page.startswith("https://"):
            continue
        if not re.fullmatch(r"https://creativecommons.org/(?:licenses/by/(?:2\.0|2\.5|3\.0|4\.0)|publicdomain/zero/1\.0)/",lic):
            continue
        if not 1<=len(author)<=100 or BLOCKED.search(title+" "+author):
            continue
        if not set(term.split())<=set(re.findall("[a-z]+",title.lower())):
            continue
        yield dict(url=asset,author=author,license=lic,video=False,page=page,
                   title_match=True,provider="openverse")


def resolve(term,folder):
    term=phrase(term)
    folder.mkdir(parents=True,exist_ok=True)
    seen=set()
    for mode in ("video","article","bitmap","category"):
        try:
            rows=query(term,mode)
        except (OSError,ValueError):
            continue
        options=[]
        for row in rows:
            try:
                entry=candidate(row,term)
            except (KeyError,TypeError,IndexError):
                continue
            if entry and entry["url"] not in seen:
                options.append(entry)
        for entry in sorted(options,key=lambda e:(e["video"],e["title_match"]),reverse=True)[:8]:
            seen.add(entry["url"])
            try:
                data=read(entry["url"],28_000_000 if entry["video"] else 12_000_000)
                digest=hashlib.sha256(data).hexdigest()
                path=folder/(digest+(".webm" if entry["video"] else ".jpg"))
                path.write_bytes(data)
                span,score=inspect(path,entry["video"],term)
                print("Verified",term,entry["page"],score,flush=True)
                return dict(entry,sha256=digest,file=path.name,term=term,span=span,score=score)
            except (OSError,ValueError,subprocess.SubprocessError) as exc:
                print("Rejected",term,type(exc).__name__,str(exc)[:100],flush=True)
        if time.monotonic() >= _search_resume:
            time.sleep(1)
    try:
        for entry in openverse_options(term):
            try:
                data=read(entry["url"],12_000_000)
                digest=hashlib.sha256(data).hexdigest()
                path=folder/(digest+".jpg")
                path.write_bytes(data)
                span,score=inspect(path,False,term)
                return dict(entry,sha256=digest,file=path.name,term=term,span=span,score=score)
            except (OSError,ValueError,subprocess.SubprocessError):
                continue
    except (OSError,ValueError,TypeError) as exc:
        print("Openverse unavailable",term,type(exc).__name__,str(exc)[:120],flush=True)
    raise ValueError("No eligible verified visual for "+term)


def matches(words, terms):
    """Longest exact noun phrase wins. Never split 'wind turbine' at 'wind'."""
    tokens=[w for w,_ in words]
    result={}
    for term in sorted(set(terms),key=lambda x:-len(x.split())):
        parts=phrase(term).split()
        for i in range(len(tokens)-len(parts)+1):
            if tokens[i:i+len(parts)]==parts and not any(j in result for j in range(i,i+len(parts))):
                result[i]=PREFIX+term
                for j in range(i+1,i+len(parts)):
                    result[j]=None
    return result


def prepare(plan,folder):
    subjects=sorted({s["subject"] for s in plan if s["subject"].startswith(PREFIX)})
    if len(subjects)>6:
        raise ValueError("Limit each Short to six external subjects")
    from assembly import create,PRESETS
    # Leave room in the runner's 40-minute job for narration and final encoding.
    deadline=time.monotonic()+240
    records={}
    for key in subjects:
        term=key[len(PREFIX):]
        shots=[s for s in plan if s["subject"]==key]
        within_budget=term in PRESETS or time.monotonic()<deadline
        if within_budget and folder is not None and not re.search(r"\b(person|people|scientists?|researchers?|patients?|doctors?|children|workers?|women|men|plants?)\b",term):
            try:
                records[key]=create(term,shots,folder)
                print("Verified Blender model",term,records[key]["score"],flush=True)
                continue
            except (OSError,ValueError,KeyError,TypeError,IndexError,subprocess.SubprocessError) as exc:
                print("Using documentary search for",term,type(exc).__name__,flush=True)
        records[key]=resolve(term,folder)
    return records


def attribution(records):
    models=[r["term"] for r in records.values() if "recipe" in r]
    note=("\n\nIllustrative 3D models by ScaleWithJS: "+", ".join(models)) if models else ""
    records={k:r for k,r in records.items() if "recipe" not in r}
    if not records:
        return note
    return note+"\n\nIllustrative footage and photos (cropped, retimed or annotated):\n"+"\n".join(
        f"{r['term']} — {r['author']} {r['license']} {r['page']}" for r in records.values())


def detail_center(path):
    from PIL import Image,ImageOps,ImageStat
    with Image.open(path,formats=["JPEG"]) as source:
        small=ImageOps.fit(ImageOps.exif_transpose(source).convert("L"),(270,270))
    def contrast(point):
        x,y=point
        region=small.crop((x-30,y-20,x+30,y+20))
        return ImageStat.Stat(region).stddev[0]/(1+math.hypot(x-135,y-135)/190)
    return max(((x,y) for x in range(55,220,10) for y in range(35,240,10)),key=contrast)


def render_insert(folder,record,count,fps,pipe):
    path=folder/record["file"]
    if hashlib.sha256(path.read_bytes()).hexdigest()!=record["sha256"]:
        raise ValueError("Asset changed after verification")
    duration=count/fps
    if record["video"]:
        rate=max(1,duration/record["span"])
        args=["-ss","0.1","-t",str(record["span"])]
        graph=(f"setpts=(PTS-STARTPTS)*{rate},fps={fps},tpad=stop_mode=clone:stop_duration=0.12,"
               "scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080")
    else:
        # Keep the complete square subject in view, reveal a separate macro detail.
        x,y=detail_center(path)
        args=["-loop","1","-framerate",str(fps)]
        graph=("scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080,"
               "split=2[base][detail];"
               f"[detail]crop=292:188:x='{4*x-166}+40*min(1,t/{duration})':y={4*y-94},"
               "scale=420:270:flags=lanczos,drawbox=x=0:y=0:w=iw:h=ih:t=4:color=0x79F4D8[zoom];"
               "[base][zoom]overlay=x='630+470*max(0,1-t/0.45)':y=20")
    graph+=",setsar=1,pad=1080:1920:0:420:color=0x06101C"
    subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-filter_threads","2",*args,"-i",path,
                    "-an","-map","0:v:0","-vf",graph,"-frames:v",str(count),"-pix_fmt","rgb24",
                    "-f","rawvideo","pipe:1"],stdout=pipe,check=True,timeout=120)


def audit_sources(topic,events):
    records=topic.get("visual_sources",{})
    used={cut["subject"] for event in events for cut in event.get("cuts",[])
          if cut["subject"].startswith(PREFIX)}
    if used!=set(records):
        raise ValueError("Missing or unused documentary source")
    for key,record in records.items():
        if (key!=PREFIX+phrase(record["term"]) or not re.fullmatch("[a-f0-9]{64}",record["sha256"])
                or not math.isfinite(record["score"]) or record["score"]<21
                ):
            raise ValueError("Unverified visual")
        if "recipe" in record:
            from assembly import validate
            validate(record["recipe"])
            count=sum(c["stop"]-c["first"] for event in events for c in event.get("cuts",[]) if c["subject"]==key)
            if count!=record["frames"] or count<2:
                raise ValueError("Incomplete model timeline")
            continue
        if (not (record["page"].startswith("https://commons.wikimedia.org/wiki/File:") or (record.get("provider")=="openverse" and record["page"].startswith("https://") and urllib.parse.urlsplit(record["url"]).hostname in ("live.staticflickr.com","farm1.staticflickr.com","images.metmuseum.org","ids.si.edu")))
                or not re.fullmatch(r"https://creativecommons.org/(?:licenses/by/(?:2\.0|2\.5|3\.0|4\.0)|publicdomain/zero/1\.0)/",record["license"])):
            raise ValueError("Unverified documentary asset")
    if records and attribution(records) not in topic["description"]:
        raise ValueError("Missing documentary credits")

"""Self-hosted, silent Wan2.2 generative B-roll, with bounded GPU work.

The model never controls the narration clock. Precision action/continuity
shots stay native Blender; generated footage is explicitly an illustration.
"""
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

MODEL = "Wan-AI/Wan2.2-TI2V-5B"
MODEL_FPS = 24
# Visual subjects for concept B-roll, not news reconstruction or UI tutorials.
SUBJECTS = {
    "handset": "modern unbranded smartphone",
    "notebook": "modern unbranded laptop",
    "tablet": "unbranded digital tablet",
    "silicon": "precision fabricated microprocessor and printed circuit board",
    "storage": "enterprise data storage equipment",
    "network": "computer networking equipment and optical fiber",
    "rack": "enterprise server racks in a professional data center",
    "inference": "abstract three-dimensional neural network in a computer laboratory",
    "optics": "precision optical camera equipment",
    "wearable": "unbranded wearable computing glasses",
    "workspace": "professional computer workstation",
    "retail": "generic retail inventory and unbranded products",
}
# Exact UI, numbers, claims, security or other sensitive facts must remain
# deterministic, not model-generated re-enactments.
EXACT = re.compile(r"\b(?:percent|percentage|milliseconds?|seconds?|minutes?|bytes?|gigabytes?|"
                   r"million|billion|steps?|first|second|third|button|screen|password|"
                   r"breach|attack|attacker|court|lawsuit|claim|banned|"
                   r"click|tap|\d+\w*)\b", re.I)
STYLE = ("Original high-end technology documentary B-roll. Photoreal physically plausible materials, "
         "intentional depth, elegant editorial composition, soft motivated key light, natural shadows, "
         "cool graphite and restrained cyan accent palette. Smooth purposeful camera movement, "
         "visible environmental motion and parallax, not a static slideshow. Portrait 9:16, "
         "hero subject centered in the middle two thirds, leave lower fifth clear for captions. "
         "Generic illustrative visual, not footage of an actual event. No branding, logos, "
         "readable interface text, titles, captions, watermarks, speech, music or audio. "
         "Do not add facts, people, activities or outcomes not described in the narration.")


def sha(path):
    digest=hashlib.sha256()
    with Path(path).open("rb") as src:
        for chunk in iter(lambda:src.read(1024*1024),b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_json(path, data):
    path=Path(path)
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(data,indent=2))
    temp.replace(path)


def route(plan, fps):
    """Return independently reproducible routing decisions, without GPU work.

    Any shot overlapping a spoken action including its native settling range
    stays Blender. A generated cut never claims deterministic object identity.
    """
    actions=[(a["at"],s.get("continuity_id","episode"))
             for s in plan for a in s.get("actions",[])]
    result=[]
    for shot in plan:
        first,stop=shot["first"],shot["stop"]
        length=(stop-first)/fps
        subject=SUBJECTS.get(shot["subject"])
        text=" ".join(w for w,_ in shot["words"])
        scope=shot.get("continuity_id","episode")
        # Protect native action onset and its .48s continuation across cuts.
        overlap=any(s==scope and math.ceil(t*fps)<stop and
                    math.ceil(t*fps)+max(2,round(.48*fps))>=first for t,s in actions)
        reason=("unsupported-or-precise-subject" if subject is None else
                "word-action-or-continuity" if overlap else
                "precise-narration" if EXACT.search(text) else
                "short-or-empty-cut" if length<1.2 or length>5 or len(text.split())<3 else None)
        row=dict(first=first,stop=stop,scope=scope,subject=shot["subject"],
                 backend="native" if reason else "wan",reason=reason)
        if reason is None:
            # Prompt is built only from the current narration; no URLs or
            # executable model-produced instructions ever enter the provider.
            composition=shot.get("composition","establish")
            camera={"establish":"Slow cinematic establishing dolly revealing the environment.",
                    "detail":"Macro tracking close-up revealing believable fine material detail.",
                    "tracking":"Smooth lateral tracking move, keeping the subject sharp.",
                    "medium":"Controlled medium-scale camera orbit around the subject."}.get(composition,
                        "Measured cinematic push-in with natural parallax.")
            prompt=(f"{STYLE} Subject: {subject}. {camera} "
                    f"Illustrate only this narration: {text[:300]}")
            duration=max(2,math.ceil(length))
            seed=int(hashlib.sha256(f"{scope}:{shot['subject']}:{text}".encode()).hexdigest()[:8],16)
            row.update(duration=duration,prompt=prompt[:995],seed=seed,
                       ai_subject=subject,model=MODEL)
        result.append(row)
    return result


def decorate(plan, fps):
    """Used by both the director and renderer so labels and manifest agree."""
    routes=route(plan,fps)
    for shot,row in zip(plan,routes):
        if row["backend"]=="wan":
            shot["visual_backend"]="wan"
            shot["ai_subject"]=row["ai_subject"]
    return routes


@dataclass(frozen=True)
class Budget:
    seconds: int
    jobs: int

    @classmethod
    def configured(cls):
        try:
            budget=cls(int(os.environ["SCALEWORLD_AI_MAX_SECONDS"]),
                       int(os.environ["SCALEWORLD_AI_MAX_JOBS"]))
        except (KeyError,ValueError):
            raise ValueError("Set explicit local GPU generation-second and job limits") from None
        if not 1<=budget.seconds<=600 or not 1<=budget.jobs<=100:
            raise ValueError("Invalid generation budget")
        return budget

    def check(self, routes):
        generated=[r for r in routes if r["backend"]=="wan"]
        if not generated:
            raise ValueError("Hybrid profile has no eligible generative B-roll; not silently falling back")
        seconds=sum(r["duration"] for r in generated)
        if len(generated)>self.jobs or seconds>self.seconds:
            raise ValueError(f"Plan exceeds GPU work budget: {len(generated)} jobs / {seconds} seconds")
        return seconds


def generation_frames(seconds):
    # Wan latent temporal compression requires 4n+1 frames, including the first frame.
    return 4*math.ceil(seconds*MODEL_FPS/4)+1


class Wan:
    """Run the operator-installed official Wan2.2 CLI, never a paid API.

    A separate Python environment is supported to avoid PyTorch/CUDA version
    conflicts with the existing Kokoro and CLIP stack. No shell or model-
    generated code is executed, and no model files are fetched by this module.
    """
    def __init__(self):
        try:
            self.repo=Path(os.environ["SCALEWORLD_WAN_REPO"]).expanduser().resolve(strict=True)
            self.ckpt=Path(os.environ["SCALEWORLD_WAN_CHECKPOINT"]).expanduser().resolve(strict=True)
        except (KeyError,FileNotFoundError):
            raise ValueError("Configure local Wan2.2 checkout and 5B checkpoint directories") from None
        self.python=os.environ.get("SCALEWORLD_WAN_PYTHON") or sys.executable
        self.steps=int(os.environ.get("SCALEWORLD_WAN_STEPS","40"))
        self.timeout=int(os.environ.get("SCALEWORLD_WAN_TIMEOUT","1800"))
        if not 30<=self.steps<=80 or not 60<=self.timeout<=7200:
            raise ValueError("Invalid Wan sampling steps or timeout")
        if not (self.repo/"generate.py").is_file() or not (self.ckpt/"config.json").is_file():
            raise ValueError("Wan CLI or checkpoint configuration missing")
        try:
            revision=subprocess.check_output(["git","-C",str(self.repo),"rev-parse","HEAD"],text=True,timeout=10).strip()
            # Test the exact generation environment and visible CUDA device.
            gpu=json.loads(subprocess.check_output([self.python,"-c",
                "import json,torch; assert torch.cuda.is_available(), 'CUDA unavailable'; "
                "p=torch.cuda.get_device_properties(0); print(json.dumps(dict(name=p.name,bytes=p.total_memory)))"],
                text=True,timeout=45))
        except (subprocess.SubprocessError,OSError,ValueError):
            raise RuntimeError("Wan preflight failed: install the official checkout and CUDA PyTorch in the configured Python environment") from None
        if gpu["bytes"]<23*1024**3:
            raise RuntimeError("Wan2.2 TI2V-5B premium path needs a supported approximately 24 GB CUDA GPU")
        checkpoint_files=[(str(p.relative_to(self.ckpt)),p.stat().st_size)
                          for p in sorted(self.ckpt.rglob("*")) if p.is_file()]
        if sum(size for _,size in checkpoint_files)<8*1024**3:
            raise ValueError("Wan checkpoint appears incomplete; provide the complete official model weights")
        self.provenance=dict(model=MODEL,code_revision=revision,config_sha256=sha(self.ckpt/"config.json"),
             checkpoint_layout_sha256=hashlib.sha256(json.dumps(checkpoint_files).encode()).hexdigest(),
             device=gpu["name"],vram_bytes=gpu["bytes"],steps=self.steps)

    def generate(self, request, path, *, reference=None):
        args=[self.python,str(self.repo/"generate.py"),"--task","ti2v-5B",
              "--size","704*1280","--ckpt_dir",str(self.ckpt),
              "--offload_model","True","--convert_model_dtype","--t5_cpu",
              "--frame_num",str(request["frames"]),"--base_seed",str(request["seed"]),
              "--sample_steps",str(self.steps),"--save_file",str(path),
              "--prompt",request["prompt"]]
        if reference:
            args.extend(["--image",str(reference)])
        subprocess.run(args,cwd=self.repo,check=True,timeout=self.timeout)


def video_info(path):
    info=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams",
             "-show_format","-of","json",str(path)],timeout=30))
    videos=[s for s in info["streams"] if s["codec_type"]=="video"]
    if len(videos)!=1 or any(s["codec_type"]=="audio" for s in info["streams"]):
        raise ValueError("Expected a silent generated video with exactly one video stream")
    v=videos[0]
    if v.get("width",0)<360 or v.get("height",0)<640 or abs(v["width"]/v["height"]-9/16)>.035:
        raise ValueError("Generated output is not usable portrait video")
    duration=float(v.get("duration") or info["format"]["duration"])
    if not math.isfinite(duration) or duration<=0: raise ValueError("Bad generated duration")
    return dict(width=v["width"],height=v["height"],seconds=duration)


def normalize(source, target, frames, fps):
    """Decode and trim to the exact narration frame count. Never loop footage."""
    info=video_info(source)
    if info["seconds"]+1/fps<frames/fps:
        raise ValueError("Generated video is shorter than narrated shot")
    subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-i",source,
        "-map","0:v:0","-an","-sn","-dn","-vf",
        f"fps={fps},scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,setsar=1",
        "-frames:v",str(frames),"-c:v","libx264","-preset","fast","-crf","16",
        "-pix_fmt","yuv420p","-threads","2",target],check=True,timeout=180)
    checked=json.loads(subprocess.check_output(["ffprobe","-v","error","-count_frames",
        "-show_entries","stream=codec_type,width,height,nb_read_frames","-of","json",target],timeout=60))["streams"]
    if len(checked)!=1 or checked[0].get("codec_type")!="video" or int(checked[0].get("nb_read_frames",0))!=frames:
        raise ValueError("Generated shot failed exact frame count or audio exclusion")
    return info


def payload(row):
    return dict(model=MODEL,prompt=row["prompt"],width=704,height=1280,
                frames=generation_frames(row["duration"]),fps=MODEL_FPS,seed=row["seed"])


class Session:
    """Per-episode GPU budget, local clip cache and generated-frame evidence."""
    def __init__(self, folder, routes, fps, *, transport=None, budget=None):
        self.folder=Path(folder).resolve()
        self.folder.mkdir(parents=True,exist_ok=True)
        self.routes=routes
        self.fps=fps
        self.budget=budget or Budget.configured()
        seconds=self.budget.check(routes)
        self.transport=transport or Wan()
        self.provenance=self.transport.provenance
        self.manifest=self.folder/"manifest.json"
        self.records=[]
        # Keep caches separated when the narration, model revision, or budget changes.
        if self.manifest.exists():
            previous=json.loads(self.manifest.read_text())
            if (previous["routes"]!=routes or
                previous["budget"]!=dict(seconds=self.budget.seconds,jobs=self.budget.jobs) or
                previous["provenance"]!=self.provenance):
                raise ValueError("Existing generation ledger belongs to a different plan, budget or model")
        atomic_json(self.manifest,dict(model=MODEL,planned_seconds=seconds,
            planned_jobs=sum(r["backend"]=="wan" for r in routes),
            budget=dict(seconds=self.budget.seconds,jobs=self.budget.jobs),
            provenance=self.provenance,routes=routes,clips=self.records,complete=False))

    def render(self, row):
        body=payload(row)
        # For immediately consecutive same-subject B-roll, the exact last frame
        # of the previous clip becomes a visual reference. Never propagate
        # invented state over an intervening deterministic action scene.
        previous=next((r for r in reversed(self.records) if r["stop"]==row["first"]
                       and r["scope"]==row["scope"] and r["subject"]==row["subject"]),None)
        reference=None
        if previous:
            ref=self.folder/("reference-"+previous["sha256"][:20]+".png")
            if not ref.exists():
                subprocess.run(["ffmpeg","-v","error","-y","-i",self.folder/previous["file"],
                    "-vf",f"select=eq(n\\,{previous['frame_count']-1}),scale=704:1280",
                    "-frames:v","1",ref],check=True,timeout=30)
            if not ref.is_file(): raise ValueError("Missing final-frame reference")
            reference=ref
            body["reference_sha256"]=sha(ref)
        key=hashlib.sha256(json.dumps([body,self.provenance],sort_keys=True).encode()).hexdigest()
        ledger=self.folder/(key+".json")
        source=self.folder/(key+"-source.mp4")
        final=self.folder/(key+f"-{row['stop']-row['first']}-{self.fps}.mp4")
        job=json.loads(ledger.read_text()) if ledger.exists() else {}
        if source.is_file() and job.get("source_sha256")==sha(source):
            info=video_info(source)
        else:
            partial=self.folder/(key+"-partial.mp4")
            partial.unlink(missing_ok=True)
            atomic_json(ledger,dict(request=body,state="generating",provenance=self.provenance))
            self.transport.generate(body,partial,reference=reference)
            info=video_info(partial)
            partial.replace(source)
            job=dict(request=body,state="generated",source_sha256=sha(source),provenance=self.provenance)
            atomic_json(ledger,job)
        normalize(source,final,row["stop"]-row["first"],self.fps)
        self.records.append(dict(first=row["first"],stop=row["stop"],scope=row["scope"],
            subject=row["subject"],model=MODEL,source_sha256=job["source_sha256"],
            sha256=sha(final),file=final.name,source=info,illustrative=True,
            reference_sha256=body.get("reference_sha256"),frame_count=row["stop"]-row["first"]))
        self.save(False)
        return final

    def save(self, complete):
        info=json.loads(self.manifest.read_text())
        info.update(clips=self.records,complete=complete)
        atomic_json(self.manifest,info)

    def finish(self):
        expected={(r["first"],r["stop"],r["scope"]) for r in self.routes if r["backend"]=="wan"}
        seen={(r["first"],r["stop"],r["scope"]) for r in self.records}
        if expected!=seen: raise ValueError("Incomplete generated shot manifest")
        self.save(True)


def verify_manifest(folder, cuts):
    folder=Path(folder)
    doc=json.loads((folder/"manifest.json").read_text())
    expected={(s["first"],s["stop"],s.get("continuity_id","episode")) for s in cuts
              if s.get("visual_backend")=="wan"}
    observed={(s["first"],s["stop"],s["scope"]) for s in doc["clips"]}
    if not doc["complete"] or not expected or expected!=observed or len(observed)!=len(doc["clips"]):
        raise ValueError("Generated B-roll provenance does not match storyboard")
    for row in doc["clips"]:
        name=row["file"]
        if Path(name).name!=name or not row["illustrative"] or row["model"]!=MODEL or sha(folder/name)!=row["sha256"]:
            raise ValueError("Generated clip provenance failed")
    return doc

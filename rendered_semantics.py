"""Evidence-based multimodal semantic audit of actual encoded frames.

OpenCLIP is a review heuristic, not proof of technical facts. Subject, mechanism
and unrelated/empty distractor comparisons are independent; retain scores,
pixel diagnostics, absolute timestamps, and the unmodified rejection gate.
"""
import json
import math
import subprocess
from functools import lru_cache

class SemanticFailure(ValueError):
    """Shared exception identity, including when the recovery CLI is __main__."""
    def __init__(self,rows):
        self.rows=rows
        checked=[r for r in rows if not r.get("diagnostic_only")]
        super().__init__(f"Rendered narration-semantic review failed: {sum(bool(r['review_required']) for r in checked)} of {len(checked)} comparisons require review")

def action_samples(shot, offset, fps, include_after=False, include_before=False, multi=False):
    length=shot["stop"]-shot["first"]
    samples=[dict(frame=offset+length//2,action=None)]
    if (multi or shot.get("visual_backend")=="wan") and length>=4:
        samples.extend([dict(frame=offset+length//4,action=None,phase="early"),
                        dict(frame=offset+(3*length)//4,action=None,phase="late")])
    seen={(samples[0]["frame"],None)}
    for action in shot.get("actions",[]):
        frame=offset+max(0,min(length-1,math.ceil(action["at"]*fps)-shot["first"]))
        key=(frame,action["kind"],action["object_id"])
        if key in seen:continue
        seen.add(key)
        if include_before and frame>offset:
            samples.append(dict(frame=frame-1,action=action,phase="before"))
        samples.append(dict(frame=frame,action=action))
        if include_after:
            after=min(offset+length-1,frame+max(1,math.ceil(.28*fps)))
            if after!=frame:samples.append(dict(frame=after,action=action,phase="after"))
    if shot.get("display_cue"):
        from native_screen import checkpoints
        covered={s["frame"] for s in samples}
        for onset in checkpoints(shot):
            for delta in (0,math.ceil(.20*fps)):
                f=offset+min(length-1,onset-shot["first"]+delta)
                if f not in covered:
                    samples.append(dict(frame=f,action=None,phase="display"))
                    covered.add(f)
    return samples

def sample_phase(sample):
    return sample.get("phase","onset" if sample["action"] else "midpoint")


def preview_samples(shot,fps=24):
    """Render unique frames but evaluate every comparison used by the master."""
    samples=action_samples(shot,shot["first"],fps,include_after=True,include_before=True,multi=True)
    # Multiple checks can share a frame but have different spoken contexts.
    return sorted(((s["frame"],s["action"],sample_phase(s)) for s in samples),
                  key=lambda item:item[0])


def check_motion(image,action,phase,prior,verdict):
    """Before frames are diagnostic unless blank. Require visible motion after a cue."""
    from PIL import ImageChops,ImageStat
    if phase not in {"before","after"}:
        return None
    key=(action["at"],action["kind"],action["object_id"])
    if phase=="before":
        prior[key]=visual_crop(image)
        verdict["review_required"]=verdict["reason"]=="blank_visual_region"
        verdict["diagnostic_only"]=not verdict["review_required"]
    elif key in prior:
        change=sum(ImageStat.Stat(ImageChops.difference(prior[key],visual_crop(image))).mean)/3
        if change<.35:
            verdict.update(review_required=True,reason="no_visible_action_change")
        return change


def flags(scores):
    if len(scores)<4 or not all(math.isfinite(score) for score in scores):
        raise ValueError("Invalid visual semantic scores")
    distractor=max(scores[2:])
    return dict(subject_margin=scores[0]-distractor,narration_margin=scores[1]-distractor,
                review_required=min(scores[:2])<=distractor)

ARCHITECTURE="ViT-B-32-quickgelu"
WEIGHTS="openai"
VISUAL_MODEL=f"open_clip:{ARCHITECTURE}/{WEIGHTS}"


@lru_cache(maxsize=1)
def classifier():
    """OpenCLIP for rendered frames only. Source-media screening has its own calibration."""
    import open_clip
    import torch
    from runner_resources import cpu_threads
    torch.set_num_threads(cpu_threads())
    model,_,preprocess=open_clip.create_model_and_transforms(
        ARCHITECTURE,pretrained=WEIGHTS,device="cpu")
    tokenizer=open_clip.get_tokenizer(ARCHITECTURE)
    model.eval()
    print(f"Rendered-frame verifier: OpenCLIP {VISUAL_MODEL} on CPU",flush=True)
    return model,preprocess,tokenizer


@lru_cache(maxsize=256)
def text_features(prompts):
    model,_,tokenizer=classifier()
    return model.encode_text(tokenizer(list(prompts),context_length=model.context_length),normalize=True)


def score_frame(crop,prompts):
    import torch
    model,preprocess,_=classifier()
    with torch.inference_mode():
        image=model.encode_image(preprocess(crop).unsqueeze(0),normalize=True)
        text=text_features(tuple(prompts))
        # Compare all prompts on the same scale without probability rounding.
        logits=(image @ text.T)*model.logit_scale.exp()
        scores=logits[0].tolist()
        if len(scores)!=len(prompts):
            raise ValueError("Missing OpenCLIP comparison")
        return scores


def visual_crop(image):
    # Remove overlays at top/bottom that could let captions alone win the comparison.
    w,h=image.size
    return image.crop((0,round(h*.20),w,round(h*.67)))

def spoken_scene(words,narration,at,mentions):
    """Ground the narration check independently of the planned mesh and camera."""
    local=[(word,t) for word,t in words if at is None or abs(t-at)<=1.15]
    terms=mentions(local) or mentions(words)
    if at is not None:
        terms.sort(key=lambda m:abs(m["at"]-at))
    # Describe visible referents of spoken words. Never import nouns from
    # neighboring scenes, which can refer to unrelated actors or devices.
    labels={"user":"person using technology", "users":"people using technology",
            "server":"computer server rack","api server":"computer server rack",
            "security camera":"surveillance camera","security cameras":"surveillance cameras",
            "audio":"sound waveform","audio codec":"encoded audio waveform"}
    evidence=list(dict.fromkeys(labels.get(m["evidence"],m["evidence"]) for m in terms))
    clause=" ".join(w for w,_ in words) or narration
    # A concrete subject can precede a multi-word request by more than the
    # local 1.15 second window. Derive it exclusively from spoken words.
    sender=clause.lower().partition(" sends ")
    if sender[1] and "request" in sender[2].split():
        subject=sender[0].removeprefix("the ").strip()
        physical={"smartphone":"smartphone with an illuminated app screen",
                  "laptop":"open laptop computer with a keyboard",
                  "tablet":"touchscreen tablet computer","router":"wireless network router with antennas",
                  "processor":"computer processor microchip on a circuit board",
                  "database":"database storage disks","ai model":"artificial intelligence neural network of linked nodes",
                  "camera":"digital camera lens","server rack":"rack of computer servers",
                  "smart glasses":"smart eyeglasses"}
        if subject in physical:
            return f"3D close up of a {physical[subject]} sending a network request. {clause[:140]}"
    # Describe independently observable referents of the actual spoken
    # networking relationship, not the chosen scene's proposed geometry.
    # Preserve the full clause and existing negative comparisons.
    tokens=set(clause.lower().split())
    if "delivery" in tokens and tokens & {"checkmark","checkmarks"}:
        return "3D chat conversation with message delivery status ticks. "+clause[:140]
    if {"http","caching"} <= tokens and tokens & {"stores","saves"}:
        return "3D illustration of a computer storing web data in a cache. "+clause[:140]
    if {"browser","request","server"} <= tokens and tokens & {"send","sends"}:
        return "3D illustration of a web browser sending a request to a computer server. "+clause[:140]
    if tokens=={"network","transfers"}:
        return "3D illustration of computer network connections for data transfer. "+clause[:140]
    if tokens & {"packet","packets"} and tokens & {"routes","route","routing","addresses","address","network"}:
        return "3D illustration of connected computer network nodes with data packets travelling along links. "+clause[:140]
    if "browser" in tokens and tokens & {"resolver","dns"}:
        return "3D illustration of a web browser display exchanging a DNS lookup with a computer server. "+clause[:140]
    if "browser" in tokens and tokens & {"address","addresses"}:
        return "3D illustration of a web browser connecting to a computer network address. "+clause[:140]
    # Request processing is an observable application interaction, not an
    # illustration of a neural net's internal architecture. Derive these
    # descriptions from the spoken clause alone, not the rendered assets.
    if tokens & {"queue","queues"} and tokens & {"backs","processing","overwhelmed","saturated","bottleneck"}:
        return "3D animation of a computer processing queue with pending work accumulating. "+clause[:140]
    if tokens & {"requests","request"} and tokens & {"surge","prioritize","prioritizes","manage","more","concurrent"}:
        return "3D animation of multiple pending computer requests being queued and processed. "+clause[:140]
    if tokens & {"responses","response"} and "delayed" in tokens:
        return "3D animation of pending computer responses waiting to be processed. "+clause[:140]
    if "streaming" in tokens and tokens & {"response","responses"}:
        return "3D animation of a computer chat interface displaying a streamed response. "+clause[:140]
    if tokens & {"chatbot","chatbots"}:
        return "3D animation of an AI chat application with conversational messages. "+clause[:140]
    anchor=", ".join(evidence[:3])
    return "3D animation of "+(anchor+" illustrating " if anchor else "")+clause[:180]


def score_prompts(shot,narration,action=None,frame=None):
    from mechanism_visual import mentions,GENERIC
    subject=shot.get("ai_subject",shot.get("illustrates",shot["subject"])).replace("_"," ")
    # Concept evidence must come from speech, not a model's guessed visual.
    spoken=shot.get("context_words",shot.get("words",[]))
    spoken_terms=list(dict.fromkeys(m["id"] for m in mentions(spoken)))
    local_terms=list(dict.fromkeys(m["id"] for m in mentions(shot.get("words",[]))))
    terms=local_terms or spoken_terms
    concepts=shot.get("concepts",[])
    diagram=shot.get("semantic_kind")=="diagram"
    if diagram:
        noun=", ".join(concepts[:4]) or subject
        # A connective clause ("your device", "what happens next") has
        # little visual meaning alone. Use actual nearby spoken entities as
        # evidence while retaining the exact local narration and negatives.
        if not local_terms or all(term in GENERIC for term in local_terms):
            terms=list(dict.fromkeys(local_terms+[term for term in spoken_terms if term not in GENERIC]))
        relation_terms=", ".join(terms[:4] or concepts[:4])
        relation=action["kind"]+" "+action["target"] if action else narration[:120]
        # Describe grounded visual geometry, not just abstract words. The
        # narration comparison remains independent and all negatives remain.
        roles=shot.get("concept_roles",{})
        descriptors={"interface":"application window with controls","sequence":"ordered list of entries",
                     "time":"clock or timer","transfer":"file transfer or network connection symbol",
                     "media":"audio media controls or microphone or headphones",
                     "state":"process state diagram with connected checkpoints"}
        shapes=list(dict.fromkeys(descriptors[roles[n]] for n in concepts if roles.get(n) in descriptors))
        intended=f"a labeled technical system diagram of {noun}"
        if shapes:intended+=" showing "+", ".join(shapes[:3])
        relevant=f"a technical infographic illustrating {relation_terms}, {relation}"
        negative=["a completely blank uniform background without any objects or diagrams",
                  "an unrelated photograph of a landscape or outdoor scenery",
                  "an unlabeled generic smartphone with an empty screen"]
    else:
        noun=", ".join(terms[:3]) or subject
        relevant=(f"3D technical illustration of {noun}, {action['kind']} {action['target']}" if action
                  else f"3D technical illustration of {noun}; {narration[:100]}")
        intended=f"a photograph or detailed 3D model of {subject}"
        if shot.get("adaptive_entities"):
            from adaptive_geometry import DESCRIPTORS,service_descriptor
            entities=shot["adaptive_entities"]
            # The camera follows the spoken subject rather than showing all
            # episode nouns throughout each cut. Evaluate the expected current
            # subject while retaining an independent speech-derived prompt.
            focal=action
            if focal is None and frame is not None:
                focal=next((a for a in reversed(shot.get("actions",[]))
                    if math.ceil(a["at"]*24)<=frame<=math.ceil(a["at"]*24)+15),None)
            ids=set()
            if shot.get("native_variant")=="relationship" and any(service_descriptor(r) for r in entities):
                ids={r["id"] for r in entities}
            elif focal:
                if focal["kind"] in {"send","confirm","compare","sync"}:
                    ids={focal.get("actor"),focal.get("target")}
                else:
                    ids={focal.get("actor") if focal["kind"] in {"process","record","verify","scan"} else focal.get("target")}
            elif shot.get("native_variant")=="relationship":
                ids={r["id"] for r in entities}
            else:
                mentions_now=[r for r in entities if frame is not None and shot["first"]+12<=math.ceil(r["at"]*24)<=frame]
                ids={mentions_now[-1]["id"] if mentions_now and shot.get("native_variant")!="hero" else shot.get("native_primary")}
            gesture=shot.get("gesture")
            if gesture and frame is not None and shot.get("native_variant","auto")=="auto":
                if gesture.get("contact") and gesture.get("onset",shot["first"])<frame<(gesture["end"]+1 if gesture.get("grasp") else gesture["cut"]):
                    ids={gesture["actor"],gesture["target"]}
                elif gesture["cut"]-shot["first"]>=14 and frame<gesture["cut"]:
                    ids={gesture["actor"]}
                elif gesture["cut"]<=frame<=gesture["end"]+2:
                    ids={gesture["target"]}
            wc=shot.get("walk_cue")
            if wc and frame is not None and shot.get("native_variant","auto")=="auto" and (not gesture or frame<gesture["onset"]):
                ids={wc["actor"]}
            chosen=[r for r in entities if r["id"] in ids] or entities
            physical={"person":"a human figure","server":"computer server rack",
                      "chip":"computer processor chip on a circuit board","router":"wireless internet router with antennas",
                      "database":"stack of database storage disks","cache":"cache server hardware",
                      "laptop":"open laptop with keyboard","tablet":"touchscreen tablet","phone":"smartphone with app icons",
                      "camera":"camera with a lens","resolver":"computer DNS server rack",
                      "address":"network address record","hostname":"host name record"}
            packet_shapes={"isolation":"two network server racks divided by a firewall with blocked data packets",
                           "transport":"data packets travelling on links between two server racks"}
            views=shot.get("player_views",{})
            screens={"monitor":"video player displaying a boat on the water with playback controls",
                     "ladder":"screen comparing rows of video segments at three quality levels",
                     "rack":"a server rack displaying rows of high medium and low bitrate video segments",
                     "meter":"a network throughput display with changing vertical bars and a threshold line",
                     "phone":"smartphone showing a video with a playback progress bar"}
            shapes=[screens.get(views.get(r["id"])) or packet_shapes.get(r.get("packet_view")) or service_descriptor(r) or DESCRIPTORS.get(r["kind"],r["name"]+" ("+physical[r["kind"]]+")" if r["kind"] in physical else r["name"]) for r in chosen]
            intended="a cinematic three dimensional technical scene showing "+", ".join(shapes)
            local_words={w for w,_ in shot.get("words",[])}
            if (local_words & {"checkmark","checkmarks"} and "delivery" in local_words
                    and any(r["name"]=="delivery" and r["kind"]=="semantic_commerce" for r in chosen)):
                intended="a chat display with conversation bubbles and a delivery status area"
            if any(r.get("chat_receipt") for r in chosen):
                intended="a chat display with conversation bubbles and a delivery status area"
            if shot.get("transfer_view"):
                intended=("a computer browser connected to local cache storage beside a server rack"
                          if shot["transfer_view"]["reuse"] or shot["transfer_view"].get("store") else
                          "a computer monitor linked to a network server rack with data packets")
            # Exact literal spoken evidence, not a proposed asset label or
            # planned geometry, must support the second independent positive.
            at=frame/24 if frame is not None else None
            relevant=spoken_scene(shot.get("words",[]),narration,at,mentions)
        negative=["a completely blank screen or uniform background without any visible objects",
                  "an unrelated photograph of outdoor scenery"]
        # An empty phone is a genuinely competing wrong interpretation when
        # spoken technical entities are not devices. Do not penalize phone shots
        # whose actual narration is about phone hardware or an interface.
        roles={m["role"] for m in mentions(spoken)}
        if roles-{"device","person"} and (len(roles)>1 or not roles&{"device"}) and not any(r["kind"] in {"phone","tablet","laptop","semantic_interface"} for r in shot.get("adaptive_entities",[])):
            negative.append("an unrelated generic mobile phone displaying empty rectangles")
        else:negative.append("an unrelated empty room with no technology")
    if shot.get("operation_focus") and shot.get("native_variant","auto")=="auto":
        intended=("three server racks with a visible network path and a packet status indicator"
                  if shot["operation_view"]=="route" else
                  "smartphone showing transaction status, progress bar and attempt number")
    elif shot.get("display_cue") and frame is not None and (
            shot.get("native_variant","auto")=="auto" or
            (shot.get("display_id")==shot.get("native_primary") and len(shot.get("adaptive_entities",[]))==1)):
        # A reframed single handset still shows the authored interface.
        from native_screen import prompt
        g=shot.get("gesture")
        if not g or frame>=g["cut"] or g["cut"]-shot["first"]<14:
            intended=prompt(shot,frame)
        negative[-1]="a device with a blank screen and no visible interaction"
    return [intended,relevant,*negative]

def evaluate_image(image,shot,narration=None,action=None,*,model=None,frame=None):
    from PIL import ImageStat
    from production_quality import frame_metrics,assess
    narration=narration or " ".join(w for w,_ in shot.get("words",[]))
    crop=visual_crop(image)
    metrics=frame_metrics(crop,0)
    defect=not assess([metrics])["passed"]
    prompts=score_prompts(shot,narration,action,frame)
    scores=(score_frame if model is None else model)(crop,prompts)
    result=flags(scores)
    if defect:result["review_required"]=True
    result["reason"]=("blank_visual_region" if defect else
        "subject_mismatch" if result["subject_margin"]<=0 else
        "narration_mismatch" if result["narration_margin"]<=0 else "pass")
    return dict(scores=scores,prompts=prompts,visual_metrics=metrics,
                visual_model=VISUAL_MODEL if model is None else "injected",**result)

def extract_frames(video,frames,*,timeout=180):
    """Decode only requested absolute frame indices, preserving exact order."""
    from PIL import Image
    from runner_resources import cpu_threads
    unique=sorted(set(frames))
    if not unique or unique[0]<0 or len(unique)>2500:raise ValueError("Invalid semantic sample inventory")
    # Keep the compressed image buffer bounded (224*398*3 bytes per frame).
    result={};size=224*398*3
    for start in range(0,len(unique),256):
        group=unique[start:start+256]
        expression="+".join(f"eq(n\\,{i})" for i in group)
        raw=subprocess.check_output(["ffmpeg","-v","error","-threads",str(cpu_threads()),"-i",str(video),"-an",
            "-vf","select="+expression+",scale=224:398","-fps_mode","passthrough","-frames:v",str(len(group)),"-pix_fmt","rgb24",
            "-f","rawvideo","-"],timeout=timeout)
        if len(raw)!=size*len(group):raise ValueError("Missing exact encoded semantic sample(s)")
        for index,n in enumerate(group):result[n]=Image.frombytes("RGB",(224,398),raw[index*size:(index+1)*size])
    return result

def audit(video,plan,fps,report,*,absolute_frames=False,include_after=True,multi=True):
    results=[];offset=0
    jobs=[]
    for shot in plan:
        length=shot["stop"]-shot["first"]
        if shot.get("words"):
            jobs.append((shot,shot["first"] if absolute_frames else offset,
                action_samples(shot,shot["first"] if absolute_frames else offset,fps,include_after,include_after,multi=multi)))
        offset+=length
    if not jobs:raise ValueError("No narrated rendered frames to evaluate")
    images=extract_frames(video,[x["frame"] for _,_,samples in jobs for x in samples])
    for shot,source_offset,samples in jobs:
        length=shot["stop"]-shot["first"]
        words=" ".join(w for w,_ in shot["words"])
        subject=shot.get("ai_subject",shot.get("illustrates",shot["subject"])).replace("_"," ")
        prior={}
        for sample in samples:
            action=sample["action"];narration=action["context"] if action else words
            pos=sample["frame"]/fps
            image=images[sample["frame"]]
            absolute=shot.get("original_midpoint",shot["first"]+sample["frame"]-source_offset)
            verdict=evaluate_image(image,shot,narration,action,frame=absolute)
            phase=sample_phase(sample)
            change=check_motion(image,action,phase,prior,verdict)
            results.append(dict(frame=sample["frame"],time_seconds=pos,subject=subject,narration=narration,
                event_id=shot.get("event_id"),cut_first=shot["first"],cut_stop=shot["stop"],phase=phase,
                pixel_change_from_before=change,visual_backend=shot.get("visual_backend","native"),
                semantic_kind=shot.get("semantic_kind","physical"),action=action,**verdict))
    if not results:raise ValueError("No narrated rendered frames to evaluate")
    report.write_text(json.dumps(results,indent=2))
    return results


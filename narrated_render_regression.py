"""Opt-in real, locally spoken, every-frame native animation regression.
No publishing, no internet and no claim that Flite is the production voice.
Production uses Kokoro; this fixture uses Flite's actual segment/word relation
timestamps to exercise identical storyboard, choreography and decoded AAC gate.
"""
import argparse
import ctypes as C
import ctypes.util
import json
import math
from pathlib import Path
import subprocess
import time
import wave

LINES=("The engineer walks to the phone.","The engineer lifts the phone.",
       "The engineer places the phone.")

def narrate_fixture(out,lines):
    import numpy as np
    from director import tokens
    def bind(lib,name,result,*args):
        f=getattr(lib,name);f.restype=result;f.argtypes=args;return f
    lib=C.CDLL(ctypes.util.find_library("flite"),mode=C.RTLD_GLOBAL)
    voice_lib=C.CDLL(ctypes.util.find_library("flite_cmu_us_slt"))
    P,S,F=C.c_void_p,C.c_char_p,C.c_float
    bind(lib,"flite_init",C.c_int)()
    voice=bind(voice_lib,"register_cmu_us_slt",P,S)(None)
    synth=bind(lib,"flite_synth_text",P,S,P)
    relation=bind(lib,"utt_relation",P,P,S)
    head=bind(lib,"relation_head",P,P)
    name=bind(lib,"item_feat_string",S,P,S)
    feat=bind(lib,"ffeature_float",F,P,S)
    advance=bind(lib,"item_next",P,P)
    wav=bind(lib,"utt_wave",P,P)
    save=bind(lib,"cst_wave_save_riff",C.c_int,P,S)
    delete=bind(lib,"delete_utterance",None,P)
    all_audio=[];cues=[];edges=[0.];count=0
    for i,line in enumerate(lines):
        utt=synth(line.encode(),voice)
        if not utt:raise ValueError("Flite synthesis failed")
        try:
            item=head(relation(utt,b"Word"));words=[]
            while item:
                words.append((float(feat(item,b"R:SylStructure.daughter.daughter.R:Segment.p.end")),
                    float(feat(item,b"R:SylStructure.daughtern.daughtern.R:Segment.end")),
                    name(item,b"name").decode()))
                item=advance(item)
            if [w for _,_,w in words]!=tokens(line):raise ValueError("Flite word relation differs from script")
            p=out/f"utterance-{i}.wav"
            if save(wav(utt),str(p).encode())<0:raise ValueError("Could not write recorded utterance")
        finally:delete(utt)
        audio=subprocess.check_output(["ffmpeg","-v","error","-i",str(p),"-ac","1","-ar","48000","-f","s16le","-"])
        part=np.frombuffer(audio,dtype="<i2")
        # Remove only leading/trailing silence outside the actual model segment
        # timestamps; keep the word-to-sample relation exact.
        left=max(0,round((words[0][0]-.05)*48000));right=min(len(part),round((words[-1][1]+.10)*48000))
        shift=(count-left)/48000.
        timed=[(a+shift,b+shift,w) for a,b,w in words]
        start=count/48000;part=part[left:right];count+=len(part);end=count/48000
        cues.append((start,end,timed));edges.append(end);all_audio.append(part)
    with wave.open(str(out/"voice.wav"),"wb") as w:
        w.setparams((1,2,48000,0,"NONE",""));w.writeframes(np.concatenate(all_audio).tobytes())
    return edges,cues

def run(out,width=1080,samples=16,engine="EEVEE",threads=4,full=True):
    from adaptive_storyboard import compile_episode
    from visual_recovery import assign_cuts
    from entity_world import compile_world
    from test_visual_recovery import event
    from world_plates import verify_motion
    from narration_clock import build,verify
    from master import graphics
    out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False)
    start=time.monotonic();edges,cues=narrate_fixture(out,LINES)
    events=[]
    for i,line in enumerate(LINES):
        a,b,words=cues[i];e=event(line,i,a)
        e.update(start=a,end=b,at=a,spoken=[[w,x] for x,y,w in words],editorial=True,continuity_id="episode")
        events.append(e)
    events=compile_episode(events,{"title":"Engineering phone demonstration"})
    plan=assign_cuts(events);world=compile_world(plan,24)["episode"]
    n=plan[-1]["stop"];frames=list(range(n)) if full else sorted({0,n-1,*[a["frame"] for a in world["actions"]],*[min(n-1,a["end"]) for a in world["actions"]]})
    config=dict(profile="diagnostic",width=width,height=width*16//9,engine=engine,samples=samples,device="CPU",denoise=False)
    track=out/"track.json";bake=out/"world.bin";trace=out/"trace.json"
    track.write_text(json.dumps(dict(shots=plan,plan=plan,fps=24,actions=[],theme="midnight teal",native_preview=False,
        entity_world=world,entity_trace=str(trace),native_render=dict(config,directory=str(out),sample_indices=frames))))
    (out/"direction.json").write_text(json.dumps(events,indent=2))
    (out/"speech-clock.json").write_text(json.dumps(dict(source="Flite segment relation",edges=edges,cues=cues),indent=2))
    build(out,events,cues)
    print(f"Actual narration: {edges[-1]:.3f}s, {len(frames)} native frames at {width}x{width*16//9}",flush=True)
    with (out/"blender.log").open("w") as log:
        subprocess.run(["blender","-b","-t",str(threads),"--python-exit-code","1","--python",
            str(Path(__file__).resolve().parent/"real_world_scene.py"),"--","entity_world",str(track),str(bake)],
            stdout=log,stderr=subprocess.STDOUT,timeout=1500,check=True)
    verify_motion(bake,plan,entity_world=True);bake.unlink()
    from PIL import Image
    rendered=sorted(out.glob("frame-*.png"))
    if [p.name for p in rendered]!=[f"frame-{f:06d}.png" for f in frames]:raise ValueError("Native frame inventory mismatch")
    for p in rendered:
        with Image.open(p) as im:
            if im.size!=(width,width*16//9):raise ValueError("Wrong native frame dimensions")
            im.verify()
    if full:
        graphics(out,edges,cues,events)
        # Native frame size is retained; no upscaling to disguise diagnostics.
        subprocess.run(["ffmpeg","-v","error","-y","-framerate","24","-i",str(out/"frame-%06d.png"),
            "-i",str(out/"voice.wav"),"-vf",f"ass={out/'master.ass'}","-c:v","libx264","-preset","fast","-crf","14",
            "-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-af",f"apad,atrim=end={n/24}","-frames:v",str(n),
            "-movflags","+faststart",str(out/"short.mp4")],check=True)
        sync=verify(out,events)
    else:sync=None
    report=dict(renderer=engine,dimensions=[width,width*16//9],frames=len(frames),fps=24,
        speech_seconds=edges[-1],source="local Flite voice, actual word timings",decoded_sync=sync,
        seconds=round(time.monotonic()-start,2),published=False,production_voice=False)
    (out/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",required=True,type=Path)
    p.add_argument("--width",type=int,choices=[540,720,1080],default=1080)
    p.add_argument("--samples",type=int,default=16);p.add_argument("--engine",choices=["EEVEE","CYCLES"],default="EEVEE")
    p.add_argument("--threads",type=int,default=4);p.add_argument("--samples-only",action="store_true")
    a=p.parse_args();run(a.out,a.width,a.samples,a.engine,a.threads,not a.samples_only)

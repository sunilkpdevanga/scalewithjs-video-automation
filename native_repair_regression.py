"""Opt-in, local CPU regression of real native rendering and selective repair.

Requires Blender, Pillow, FFmpeg with Flite, and a new output path.
This short fixture deliberately uses local test speech and a controlled
scene rejection. It does not test actual CLIP scores, Kokoro alignment,
complete episode duration or commercial-quality video. No upload/network.
"""

def main():
    import argparse,sys,os,json,time,subprocess,shutil
    from pathlib import Path
    from unittest.mock import patch

    os.environ.update(SCALEWORLD_LOCAL_DIAGNOSTIC="1",SCALEWORLD_RENDER_PROFILE="hosted",SCALEWORLD_NATIVE_WIDTH="180",SCALEWORLD_NATIVE_SAMPLES="4",SCALEWORLD_NATIVE_ENGINE="CYCLES",SCALEWORLD_CYCLES_DENOISE="0")
    from test_visual_recovery import event,row
    from adaptive_storyboard import compile_episode
    from visual_recovery import assign_cuts,repair_plan,patch_master,media_clock
    from cinematic_policy import POLICY,require
    from parallel_render import render_partition,stage_partition,merge,configuration
    from world_plates import _render_groups, motion_plan
    from hosted_render import verify_evidence
    from native_repair import audio_hash
    from master import graphics
    from branding import SIGNATURE
    from render import verify
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True,help="New directory for non-publishing native evidence")
    args=parser.parse_args()
    out=args.out.resolve();out.mkdir();(out/"shards").mkdir();src=Path(__file__).resolve().parent;start=time.monotonic()
    # Two 24fps fixture shots plus closing hold. Speech rendered as local test TTS,
    # not a quality claim about Kokoro. Controlled rejection, no CLIP score fabricated.
    lines=["Battery charges","Motor rotates"]
    events=[]
    for i,line in enumerate(lines):
        e=event(line,i,i*1.0);e.update(end=(i+1)*1.,editorial=True,continuity_id="episode")
        events.append(e)
    events=compile_episode(events,{"title":"Energy and motion"});assign_cuts(events);require(events)
    state=dict(events=events,records={},visual_backend="native",cinematic_policy=POLICY)
    (out/"prepared-state.json").write_text(json.dumps(state));(out/"direction.json").write_text(json.dumps(events))
    for i in range(4):
        worker=out/f"worker-{i}";worker.mkdir();shutil.copy(out/"prepared-state.json",worker)
        report=render_partition(worker,i,4);stage_partition(worker,report,out/"shards"/str(i))
    stats=merge(out,out/"shards",4);folder=out/"world-plates";plan=list(motion_plan(events));config=configuration(out)["native"]
    (folder/"motion.json").write_text(json.dumps(plan));(folder/"renderer.json").write_text(json.dumps(dict(renderer="native",native=config,preview_only=False,visual_backend="native")))
    with subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","1080x1920","-r","24","-i","pipe:0","-an","-c:v","libx264","-preset","ultrafast","-crf","14","-pix_fmt","yuv420p","-threads","2",str(out/"real-world.mp4")],stdin=subprocess.PIPE) as enc:
        _render_groups(plan,folder,src,folder/"world",24,{},enc,False,config,pre_rendered=True);enc.stdin.close();assert enc.wait()==0
    verify_evidence(folder)
    cues=[(e["start"],e["end"],[(t,min(e["end"],t+.25),w) for w,t in e["spoken"]]) for e in events]
    graphics(out,[0,1,2],cues,events)
    for i,line in enumerate(lines):
        subprocess.run(["ffmpeg","-y","-v","error","-f","lavfi","-i",f"flite=text='{line}':voice=slt","-af","apad,atrim=duration=1","-ar","24000",str(out/f"speech{i}.wav")],check=True)
    subprocess.run(["ffmpeg","-y","-v","error","-i",str(out/"real-world.mp4"),"-i",str(out/"speech0.wav"),"-i",str(out/"speech1.wav"),"-filter_complex",f"[0:v]tpad=stop_mode=clone:stop_duration=0.5,ass={out/'master.ass'},{SIGNATURE}[v];[1:a][2:a]concat=n=2:v=0:a=1,apad,atrim=duration=2.5[a]","-map","[v]","-map","[a]","-c:v","libx264","-threads","2","-preset","veryfast","-crf","15","-pix_fmt","yuv420p","-c:a","aac","-b:a","128k","-t","2.5",str(out/"short.mp4")],check=True)
    digest=verify(out,short=False);(out/"review.json").write_text(json.dumps(dict(sha256=digest,cinematic_policy=POLICY)))
    deadline=time.monotonic()+480;old_clock=media_clock(out/"short.mp4",deadline);old_audio=audio_hash(out/"short.mp4",deadline)
    shutil.copy(out/"short.mp4",out/"before.mp4")
    corrected,changed=repair_plan(events,[row(events[0])],1,native_first=True);assign_cuts(corrected)
    assert len(changed)==1
    with patch("render.verify",lambda root:verify(root,short=False)):
        patch_master(out,state,corrected,changed,deadline)
    assert old_clock==media_clock(out/"short.mp4",deadline)
    assert old_audio==audio_hash(out/"short.mp4",deadline)
    verify_evidence(folder)
    from cinematic_policy import verify_folder
    verify_folder(out)
    ledger=json.loads((folder/"native-repairs.json").read_text());print("NATIVE REGRESSION SUCCESS",json.dumps(dict(seconds=round(time.monotonic()-start,2),stats=stats,original_clock=old_clock,repaired_frames=ledger["attempts"][0]["scenes"][0]["native_frames"],audio_packet_sha256=old_audio,unchanged_scene=corrected[1]==events[1])),flush=True)

if __name__=="__main__":main()

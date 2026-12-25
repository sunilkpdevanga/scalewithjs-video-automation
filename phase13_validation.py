"""Small, nonpublishing integration rehearsal with genuine CLIP and Blender."""
import json
from pathlib import Path
import subprocess
import time
from PIL import Image
from test_visual_recovery import event
from mechanism_visual import build,apply
from rendered_semantics import audit,evaluate_image
from semantic_plan import cuts_for
from visual_recovery import assign_cuts,preflight,rejected,SemanticFailure
from architecture import event_frame

def main():
    out=Path("phase13-evidence");out.mkdir(exist_ok=True)
    now=time.monotonic()
    # First verify actual native outputs and persist all evidence independently
    # of whether the installed semantic model accepts the sample.
    native=event("the user sends a request to the server",prop="handset")
    native["editorial"]=True
    from mechanism_visual import select
    select([native],{})
    state=dict(events=[native],records={})
    assign_cuts(state["events"])
    from visual_recovery import preview_frames
    native_rows=preview_frames(out,state,time.monotonic()+180)
    (out/"native-semantic.json").write_text(json.dumps(native_rows,indent=2))
    from human_actor import motion_report
    motion=motion_report(json.loads((out/"human-motion.json").read_text()))
    (out/"human-motion-report.json").write_text(json.dumps(motion,indent=2))
    if not motion["passed"]:raise ValueError("Native human movement or planted-foot verification failed")
    # Deliberately wrong preview, then production correction from the same words.
    wrong=event("the dns resolver maps ip address to host name")
    wrong["editorial"]=True
    candidate=dict(events=[wrong],records={})
    assign_cuts(candidate["events"])
    initial=True
    def injected(out,state,deadline):
        nonlocal initial
        if initial:
            initial=False
            shot=cuts_for(state["events"])[0]
            image=Image.new("RGB",(224,398),"gray")
            image.save(out/"intentionally-blank.png")
            verdict=evaluate_image(image,shot)
            return [dict(event_id=wrong["scene_id"],frame=0,**verdict)]
        return preview_frames(out,state,deadline)
    start=time.monotonic()
    preflight(out,candidate,preview=injected,seconds=180)
    # Encode and revalidate actual frames (not a mocked scorer).
    e=candidate["events"][0];fps=24
    path=out/"corrected-demo.mp4"
    size=(360,640)
    with subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24",
        "-s","360x640","-r","24","-i","pipe:0","-an","-c:v","libx264","-pix_fmt","yuv420p",str(path)],
        stdin=subprocess.PIPE) as proc:
        for i in range(__import__("math").ceil(e["end"]*fps)):
            proc.stdin.write(event_frame(e,i/fps,size).tobytes())
        proc.stdin.close()
        if proc.wait(timeout=60):raise RuntimeError("Demo media encode failed")
    rows=audit(path,cuts_for(candidate["events"]),fps,out/"semantic-master.json",absolute_frames=True)
    from soundtrack import mix
    from editorial_sync import verify
    import numpy as np,wave
    with wave.open(str(out/"voice.wav"),"wb") as w:
        w.setparams((1,2,48000,0,"NONE",""))
        w.writeframes((np.sin(np.arange(round(e["end"]*48000))*.04)*1200).astype("<i2").tobytes())
    mix(out,[0,e["end"]],candidate["events"])
    timing=verify(out,candidate["events"])
    # Replay the actual recurring failure pattern with synthetic timing only.
    # This is a real preflight on all 25 clauses, and no publication is possible.
    from test_semantic_context import fixture
    replay=out/"podcast-regression";replay.mkdir(exist_ok=True)
    replay_state=dict(events=fixture(),records={})
    replay_start=time.monotonic()
    assign_cuts(replay_state["events"])
    try:
        preflight(replay,replay_state,seconds=180)
        replay_passed=True
    except SemanticFailure:
        replay_passed=False
    replay_rows=json.loads((replay/"semantic-preview.json").read_text())
    result=dict(podcast_replay=dict(passed=replay_passed,comparisons=len(replay_rows),
                 review_required=sum(bool(r["review_required"]) for r in replay_rows),
                 seconds=round(time.monotonic()-replay_start,2)),
        human_motion=motion,editorial_sound_cues=len(timing["sound_cues"]),max_clock_quantization_ms=timing["max_audio_to_frame_ms"],
        audio_fixture="synthetic tone tests clock; not production narration",native_comparisons=len(native_rows),native_gate=not rejected(native_rows),
        corrected_comparisons=len(rows),corrected_gate=not rejected(rows),
        recovery_seconds=round(time.monotonic()-start,2),total_seconds=round(time.monotonic()-now,2),
        publication=False,scope="nonpublishing preview/encode/semantic rehearsal, not complete narrated production workflow")
    (out/"result.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2),flush=True)
    if rejected(rows) or rejected(native_rows) or not replay_passed:
        raise SemanticFailure(rows if rejected(rows) else native_rows if rejected(native_rows) else replay_rows)

if __name__=="__main__":main()

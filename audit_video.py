"""Gate GitHub's downloadable video on the exact master and scene timeline."""
import hashlib
import json
from pathlib import Path
import subprocess
from outro import CTA, CARD
from render import EXPORT_RATE

def audit(out):
    from branding import verify_signature
    video=out/'short.mp4'
    review=json.loads((out/'review.json').read_text())
    events=json.loads((out/'direction.json').read_text())
    if review.get("cinematic_policy"):
        from cinematic_policy import verify_folder
        print("Final native cinematic coverage:",json.dumps(verify_folder(out)),flush=True)
    from subject_media import audit_sources
    audit_sources(review["topic"],events)
    captions=(out/'captions.srt').read_text()
    streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',video]))['streams']
    v,a=streams
    if review['sha256']!=hashlib.sha256(video.read_bytes()).hexdigest() or review['proof']:
        raise ValueError('Missing final render or digest mismatch')
    if (v['width'],v['height'],v['r_frame_rate'],v['codec_name'],a['codec_name'])!=(1080,1920,'24/1','h264','aac'):
        raise ValueError('Full HD video or audio parameters do not match')
    verify_signature(video)
    duration=float(v['duration'])
    from episode_policy import video_format
    kind=video_format(duration)
    if review["topic"].get("format","short")!=kind:
        raise ValueError("Video format differs from measured length")
    if abs(duration-float(a['duration']))>.1:
        raise ValueError('Check length and audio sync')
    if not captions.strip().endswith(CTA) or captions.count(CTA)!=1:
        raise ValueError('Expected one closing subscription line')
    last=0
    for event in events:
        if event['start']!=last or event['end']<=last:
            raise ValueError('Timeline gap or overlap')
        last=event['end']
    if abs(last+CARD-duration)>.15:
        raise ValueError('Scene clock does not match video')
    if review['topic'].get('slot'):
        if int(a['sample_rate']) != EXPORT_RATE:
            raise ValueError('Expected 48 kHz narration audio')
        silence = subprocess.run(['ffmpeg','-v','info','-i',video,'-vn',
            '-af',f'atrim=end={last},silencedetect=n=-43dB:d=0.65','-f','null','-'],
            capture_output=True,text=True,check=True).stderr
        if 'silence_start:' in silence:
            raise ValueError('Narration has an extended quiet section')
    # Recheck the actual assembled master at absolute scene timestamps.
    # Never infer semantic correctness from source geometry or captions alone.
    from semantic_plan import cuts_for
    from visual_recovery import rejected,POLICY
    from rendered_semantics import SemanticFailure
    cuts=cuts_for(events)
    if review.get("semantic_policy")==POLICY:
        if not cuts or {c["event_id"] for c in cuts}!={e["scene_id"] for e in events}:
            raise ValueError("Missing narration-semantic coverage for an episode scene")
        preview=json.loads((out/"semantic-preview.json").read_text())
        if rejected(preview):raise ValueError("Missing successful pre-render semantic validation")
    if review.get("editorial_policy")=="editorial-sync-v1":
        from editorial_sync import verify as verify_clock
        clock_report=verify_clock(out,events)
        print(f"Editorial sync: {clock_report['word_count']} words, {len(clock_report['sound_cues'])} timed accents; maximum quantization {clock_report['max_audio_to_frame_ms']} ms",flush=True)
    if review["topic"].get("slot") and review.get("cinematic_policy"):
        from narration_clock import verify as verify_decoded,POLICY as clock_policy
        if review.get("narration_clock_policy")!=clock_policy:
            raise ValueError("Missing decoded narration clock policy")
        verify_decoded(out,events)
    if review["topic"].get("visual_backend")=="hybrid":
        from video_ai import verify_manifest
        verify_manifest(out/"world-plates"/"generated",cuts)
    if (out/"world-plates"/"renderer.json").exists():
        from hosted_render import verify_evidence
        verify_evidence(out/"world-plates")
    semantic_note="No real-world scene cuts."
    if cuts:
        from rendered_semantics import audit as compare_frames
        report=compare_frames(video,cuts,24,out/"semantic-master.json",absolute_frames=True)
        for row in report:
            if row["review_required"]:
                print("Semantic mismatch:", json.dumps({k:row.get(k) for k in
                    ("event_id","time_seconds","subject","narration","phase","reason","subject_margin",
                     "narration_margin","pixel_change_from_before","prompts","scores")}),
                    flush=True)
        checked=[row for row in report if not row.get("diagnostic_only")]
        flagged=sum(row["review_required"] for row in checked)
        semantic_note=f"{len(checked)} independent rendered-frame comparisons; {flagged} require review."
        if rejected(report):
            raise SemanticFailure(report)
    if review['topic'].get('slot'):
        if review.get("cinematic_policy"):
            from story_audit import gate as check_story
            check_story(out,events)
        from production_quality import gate
        gate(out,events)
        from audio_quality import report as audio_report
        audio_report(out,strict=review.get("audio_policy")=="clean-voice-v1",reference=(out/"voice.wav").is_file())
    designs=[e['topology'] for e in events if e.get('topology')]
    (out/'summary.md').write_text(f"""## ScaleWithJS private review

{duration:.2f} seconds • 1080 × 1920 • 24 fps • {len(events)} shots

Kokoro speed requested {review['topic'].get('narration_speed','default')}×. Architecture shots {len(designs)} ({', '.join(designs)}).

Visual review: {semantic_note}

SHA-256 `{review['sha256']}`

Technical checks passed. Publication requires the separate artifact and release checks.
""")

if __name__=='__main__':
    audit(Path('output'))

"""Gate GitHub's downloadable video on the exact master and scene timeline."""
import hashlib
import json
from pathlib import Path
import subprocess
from outro import CTA

def audit(out):
    video=out/'short.mp4'
    review=json.loads((out/'review.json').read_text())
    events=json.loads((out/'direction.json').read_text())
    captions=(out/'captions.srt').read_text()
    streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',video]))['streams']
    v,a=streams
    if review['sha256']!=hashlib.sha256(video.read_bytes()).hexdigest() or review['proof']:
        raise ValueError('Missing final render or digest mismatch')
    if (v['width'],v['height'],v['r_frame_rate'],v['codec_name'],a['codec_name'])!=(1080,1920,'24/1','h264','aac'):
        raise ValueError('Full HD video or audio parameters do not match')
    duration=float(v['duration'])
    if not 45<=duration<=60 or abs(duration-float(a['duration']))>.1:
        raise ValueError('Check length and audio sync')
    if not captions.strip().endswith(CTA) or captions.count(CTA)!=1:
        raise ValueError('Expected one closing subscription line')
    last=0
    for event in events:
        if event['start']!=last or event['end']<=last:
            raise ValueError('Timeline gap or overlap')
        last=event['end']
    if abs(last+4-duration)>.15:
        raise ValueError('Scene clock does not match video')
    designs=[e['topology'] for e in events if e.get('topology')]
    (out/'summary.md').write_text(f"""## ScaleWithJS private review

{duration:.2f} seconds • 1080 × 1920 • 24 fps • {len(events)} shots

Kokoro speed requested {review['topic'].get('narration_speed','default')}×. Architecture shots {len(designs)} ({', '.join(designs)}).

SHA-256 `{review['sha256']}`

Technical checks passed. Watch the artifact before approval. This workflow does not upload to YouTube.
""")

if __name__=='__main__':
    audit(Path('output'))

"""Render one episode with a single audio clock and a single AAC encode."""
import argparse
from soundtrack import mix
import shutil
import sys
import hashlib
import json
import math
from pathlib import Path
import subprocess
import textwrap
import wave

from voice_master import SOURCE_RATE, EXPORT_RATE, VOICE_BITRATE, VOICE_ID, VOICE_LANGUAGE, VOICE_SPEED
VOICE_FILTER = 'highpass=f=45'

def run(*args):
    subprocess.run(list(map(str,args)),check=True)

def phrases(text):
    # Keep punctuation with its clause and avoid very short trailing cues.
    words = text.split()
    while words:
        n = math.ceil(len(words)/math.ceil(len(words)/9))
        cut = next((i for i in range(4,min(len(words)-2,10))
                    if words[i-1].endswith(('.',',','?','!'))),n)
        yield ' '.join(words[:cut])
        words = words[cut:]

def aligned_words(phrase,results,offset):
    # Preserve script spelling and punctuation. Abort on an unmatched model token.
    words = phrase.split()
    normalize = lambda x: ''.join(c for c in x.casefold() if c.isalnum())
    times = []
    pending = ''
    for result in results:
        for token in result.tokens or []:
            letters = normalize(token.text)
            if not letters:
                continue
            if not pending:
                if token.start_ts is None or len(times)>=len(words):
                    raise ValueError('Missing word start')
                start = offset+round(24000*token.start_ts)
            pending += letters
            if pending==normalize(words[len(times)]):
                if token.end_ts is None:
                    raise ValueError('Missing word end')
                end = offset+round(24000*token.end_ts)
                times.append((start,end,words[len(times)]))
                pending = ''
        offset += len(result.audio)
    if pending or len(times)!=len(words):
        raise ValueError('Kokoro token mismatch')
    return times

def highlights(cues):
    for a,b,words in cues:
        for i,(start,end,_) in enumerate(words):
            stop = words[i+1][0] if i+1<len(words) else b
            if not a<=start<stop<=b:
                raise ValueError('Invalid word timing')
            text = ' '.join(w for _,_,w in words)
            rows = textwrap.wrap(text,26)
            n = 0
            for j,row in enumerate(rows):
                parts = row.split()
                if n<=i<n+len(parts):
                    parts[i-n] = r'{\c&HFFDE59&}'+parts[i-n]+r'{\c&HFFFFFF&}'
                rows[j] = ' '.join(parts)
                n += len(parts)
            yield start,stop,r'\N'.join(rows)

def episode_tempo(seconds):
    from episode_policy import MAX_SECONDS, video_format
    from outro import CARD
    # Reserve the narrated closing card and half a second of encoder headroom.
    tempo=max(1.0,seconds/(MAX_SECONDS-CARD-.5))
    if tempo>1.15:
        raise ValueError("Narration exceeds four minutes at natural speed")
    video_format(seconds/tempo+CARD)
    return tempo


def tempo_for(seconds,short):
    from outro import CARD
    # Keep natural speech when it fits in the original 45.5–59.5s delivery window.
    if not short:
        return 1.0
    return seconds/min(59.5-CARD,max(45.5-CARD,seconds))

def sentences(script):
    import re
    for line in re.split(r'(?<=[.!?])\s+',script.strip()):
        if len(line.split())<=25:
            yield line
        else:
            yield from phrases(line)


def compact_silence(audio, rate):
    """Shorten only sustained near-silence; leave voiced samples intact."""
    import numpy as np
    quiet = np.abs(audio) <= .001
    edges = np.flatnonzero(np.diff(np.r_[False, quiet, False]))
    cuts = []
    for start,end in zip(edges[::2],edges[1::2]):
        if end-start > round(.30*rate):
            pad=round(.08*rate)
            cuts.append((start+pad,end-pad))
    parts=[]
    cursor=0
    for start,end in cuts:
        parts.append(audio[cursor:start])
        cursor=end
    parts.append(audio[cursor:])
    return np.concatenate(parts)

def tighten_phrase(audio, words, *, first=False):
    """Remove measured silence and remap the spoken-word timings."""
    import numpy as np

    if not words or any(not 0 <= a < b <= len(audio) for a,b,_ in words):
        raise ValueError('Invalid phrase timing')
    audible = np.flatnonzero(abs(audio) > .004)
    if not audible.size:
        raise ValueError('Silent narration phrase')
    keep_start = max(0,min(words[0][0],int(audible[0]))-round(.04*SOURCE_RATE))
    keep_end = min(len(audio),max(words[-1][1],int(audible[-1])+1)+round(.05*SOURCE_RATE))
    cuts = [(0,keep_start)]
    pad = round(.12*SOURCE_RATE)
    for (_,end,_),(start,_,_) in zip(words,words[1:]):
        left,right = end+pad,start-pad
        if right-left > .15*SOURCE_RATE and np.max(abs(audio[left:right])) <= .004:
            cuts.append((left,right))
    cuts.append((keep_end,len(audio)))
    parts = [audio[previous_end:start] for (_,previous_end),(start,_) in zip(cuts,cuts[1:])]
    gap = 0 if first else round(.065*SOURCE_RATE)
    if gap:
        parts.insert(0,np.zeros(gap,dtype=audio.dtype))

    def translate(sample):
        return sample + gap - sum(end-start for start,end in cuts if end <= sample)

    return np.concatenate(parts),[(translate(a),translate(b),word) for a,b,word in words]

def prepare_phrase(audio, words, *, first=False, previous=None):
    """Preserve natural pauses, avoid chopping consonants at sentence seams.
    Only trim the exterior silence; carry exact word samples forward."""
    import numpy as np
    if not words or any(not 0<=a<b<=len(audio) for a,b,_ in words):
        raise ValueError("Invalid phrase timing")
    audible=np.flatnonzero(abs(audio)>.001)
    if not audible.size:raise ValueError("Silent narration phrase")
    left=max(0,min(words[0][0],int(audible[0]))-round(.04*SOURCE_RATE))
    right=min(len(audio),max(words[-1][1],int(audible[-1])+1)+round(.04*SOURCE_RATE))
    # Join only at low energy, never taper a voiced phoneme.
    # The publication guard rejects sustained quiet. Remove only confirmed
    # near-zero samples in very long inter-word gaps, not breaths or phonemes.
    cuts=[]
    pad=round(.24*SOURCE_RATE)
    for (_,b,_),(a,_,_) in zip(words,words[1:]):
        lo,hi=b+pad,a-pad
        if a-b>round(.65*SOURCE_RATE) and hi>lo and np.max(abs(audio[lo:hi]))<=.001:
            cuts.append((lo,hi))
    section=np.concatenate([audio[b:a] for (_,b),(a,_) in zip([(0,left),*cuts],[*cuts,(right,len(audio))])]).copy()
    n=min(round(.004*SOURCE_RATE),len(section)//2)
    if n and np.max(abs(section[:n]))<.004:section[:n]*=np.linspace(0,1,n)
    if n and np.max(abs(section[-n:]))<.004:section[-n:]*=np.linspace(1,0,n)
    # Kokoro word timestamps can extend well into the trailing quiet.
    # Count both natural tails toward one pause, preserving all word samples.
    gap=0
    if not first:
        target=round(.32*SOURCE_RATE)
        tail=0
        if previous is not None:
            active=np.flatnonzero(abs(previous[-target:])>.001)
            tail=len(previous[-target:])-1-int(active[-1]) if active.size else target
        gap=max(0,target-tail-(int(audible[0])-left))
    section=np.concatenate((np.zeros(gap,dtype=section.dtype),section))
    def mapped(t):return t-left+gap-sum(b-a for a,b in cuts if b<=t)
    return section,[(mapped(a),mapped(b),w) for a,b,w in words]


def ordered_prefetch(items, produce, process, workers=2):
    """Single producer, bounded concurrent processing, original output order."""
    from concurrent.futures import ThreadPoolExecutor
    from collections import deque
    if workers <= 1:
        for item in items:
            yield process(item,produce(item))
        return
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending=deque()
        for item in items:
            pending.append(pool.submit(process,item,produce(item)))
            if len(pending)>=workers:
                yield pending.popleft().result()
        while pending:
            yield pending.popleft().result()


def tempo_aligned(parts,cues,edges,tempo):
    """Preserve local measured utterance boundaries under pitch-preserving tempo.
    Avoid assuming ffmpeg atempo changes every sentence by the same ratio."""
    import numpy as np
    if abs(tempo-1)<1e-6:return parts,cues,edges
    revised=[];new_cues=[];mapping={0:0};count=0
    for audio,(a,b,words) in zip(parts,cues):
        if b-a!=len(audio):raise ValueError("Narration phrase length mismatch")
        raw=np.clip(audio,-1,1).astype("<f4").tobytes()
        changed=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-f","f32le",
            "-ar",str(SOURCE_RATE),"-ac","1","-i","pipe:0","-af",f"atempo={tempo}",
            "-f","f32le","pipe:1"],input=raw,timeout=45)
        new=np.frombuffer(changed,dtype="<f4").copy()
        if len(new)<.5*len(audio) or len(new)>1.5*len(audio):raise ValueError("Invalid phrase tempo result")
        # The interval is measured from the resulting samples, not global length.
        scale=len(new)/len(audio)
        mapping[a]=count;mapping[b]=count+len(new)
        timed=[(count+round((x-a)*scale),count+round((y-a)*scale),w) for x,y,w in words]
        if any(not count<=x<y<=count+len(new) for x,y,_ in timed):raise ValueError("Invalid tempo-remapped word")
        new_cues.append((count,count+len(new),timed));revised.append(new);count+=len(new)
    if any(edge not in mapping for edge in edges):raise ValueError("Scene boundary absent from narration phrases")
    return revised,new_cues,[mapping[t] for t in edges]


def narrate(out,scenes,short=True,speed=VOICE_SPEED,whole_sentences=False):
    from kokoro import KPipeline
    import numpy as np
    import time,torch
    from runner_resources import cpu_threads
    threads=cpu_threads()
    torch.set_num_threads(threads)
    start=time.monotonic()
    pipeline = KPipeline(lang_code=VOICE_LANGUAGE,repo_id='hexgrad/Kokoro-82M')
    print(f"Kokoro initialization: {time.monotonic()-start:.1f}s",flush=True)
    cues,edges,parts = [],[0],[]
    count = 0
    workers=min(2,threads)
    jobs=[(i,phrase) for i,(_,_,script) in enumerate(scenes) for phrase in sentences(script)]
    def produce(job):
        phrase=job[1]
        return list(pipeline(phrase,voice=VOICE_ID,speed=speed))
    def process(job,results):
        audio=np.concatenate([np.asarray(r.audio) for r in results])
        from voice_master import validate_source
        audio=validate_source(audio)
        return job[0],audio,aligned_words(job[1],results,0)
    scene=0
    for i,audio,words in ordered_prefetch(jobs,produce,process,workers):
        while scene<i:
            edges.append(count)
            scene+=1
        audio,words=prepare_phrase(audio,words,first=count==0,previous=parts[-1] if parts else None)
        words=[(a+count,b+count,word) for a,b,word in words]
        parts.append(audio)
        cues.append((count,count+len(audio),words))
        count+=len(audio)
    while scene<len(scenes):
        edges.append(count)
        scene+=1
    print(f"Narration synthesis and alignment: {time.monotonic()-start:.1f}s; {len(jobs)} phrases; {threads} CPU inference threads; {workers} alignment workers",flush=True)
    encode_start=time.monotonic()
    # The native scheduled episode supports the measured 25–240 second
    # format. Never time-stretch the production take just to meet a window.
    if short and whole_sentences:
        from episode_policy import video_format
        from outro import CARD
        video_format(count/SOURCE_RATE+CARD)
    elif short:
        tempo=tempo_for(count/SOURCE_RATE,short)
        if not .95<=tempo<=1.05:
            raise ValueError("Revise script for natural narration speed")
        parts,cues,edges=tempo_aligned(parts,cues,edges,tempo)
        count=sum(len(p) for p in parts)
    from voice_master import write_raw, master
    write_raw(out/'raw.wav',np.concatenate(parts))
    evidence=master(out/'raw.wav',out/'voice.wav',expected_samples=count*2)
    (out/'voice-master.json').write_text(json.dumps(evidence,indent=2))
    if whole_sentences:
        from voice_master import check_narration_pauses
        check_narration_pauses(out/'voice.wav',count/SOURCE_RATE)
    scale=1/SOURCE_RATE
    print(f'Narration audio encoding: {time.monotonic()-encode_start:.1f}s',flush=True)
    return [t*scale for t in edges],[(a*scale,b*scale,[(x*scale,y*scale,w) for x,y,w in p]) for a,b,p in cues]

def clock(t,srt=False):
    k = 1000 if srt else 100
    sec,frac = divmod(round(t*k),k)
    base = f'{sec//3600:02}:{sec//60%60:02}:{sec%60:02}'
    return base+(f',{frac:03}' if srt else f'.{frac:02}')

def compose(out,scenes,edges,cues,fps):
    (out/'captions.srt').write_text('\n\n'.join(
        f'{i}\n{clock(a,True)} --> {clock(b,True)}\n{p}'
        for i,(a,b,p) in enumerate((word for _,_,group in cues for word in group),1))+'\n')
    ass = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,DejaVu Sans,57,&H00FFFFFF,&H0,&H00150D05,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,5,40,40,20,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def line(a,b,y,size,color,p):
        if any(c in p for c in '{}'):
            raise ValueError('Invalid subtitle')
        return (f'Dialogue: 0,{clock(a)},{clock(b)},Main,,0,0,0,,'
                rf'{{\pos(507,{y})\fs{size}\c&H{color}&\fad(80,90)}}'+p+'\n')
    for i,(title,detail,_) in enumerate(scenes):
        a,b = edges[i:i+2]
        ass += line(a,b,209,33,'FFDE59',f'SCALEWITHJS    /    {i+1:02}   —   06')
        ass += line(a,b,302,66,'FFFFFF',title)
        ass += line(a,b,385,42,'FFDE59',detail)
    for a,b,p in highlights(cues):
        ass += (f'Dialogue: 1,{clock(a)},{clock(b)},Main,,0,0,0,,'
                rf'{{\pos(507,1430)\fs54}}'+p+'\n')
    mix(out,edges)
    (out/'overlay.ass').write_text(ass)
    fades = ""
    for t in edges[1:-1]:
        fades += f",eq=brightness='0.15*max(0,1-abs(t-{t})/0.10)':eval=frame"
    vf = (f'hqdn3d=9:7:4:4,fps={24 if fps==24 else 30},scale=1080:1920:flags=lanczos'+fades+
          f',ass={out}/overlay.ass,format=yuv420p')
    run('ffmpeg','-v','error','-y','-framerate',fps,'-i',out/'%05d.png',
        '-i',out/'mix.wav','-vf',vf,'-t',edges[-1],'-c:v','libx264',
        '-preset','veryfast','-crf',17,'-c:a','aac','-b:a','160k',
        '-movflags','+faststart',out/'short.mp4')

def verify(out,short=True):
    video = out/'short.mp4'
    info = json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams',
                                               '-of','json',video]))['streams']
    v,a = info
    if (v['width'],v['height'],v['codec_name'],a['codec_name'])!=(1080,1920,'h264','aac'):
        raise ValueError('Wrong media format')
    if short:
        from episode_policy import video_format
        video_format(float(v["duration"]))
    if abs(float(v['duration'])-float(a['duration']))>.1:
        raise ValueError('Duration or sync outside tolerance')
    log = subprocess.run(['ffmpeg','-v','info','-xerror','-i',video,'-vf',
        'blackdetect=d=0.6,freezedetect=d=1.5','-af','silencedetect=n=-45dB:d=1.5',
        '-f','null','-'],capture_output=True,text=True,check=True).stderr
    if any(k in log for k in ['black_start:', 'freeze_start:', 'silence_start:']):
        raise ValueError('Possible blank, frozen or silent section')
    return hashlib.sha256(video.read_bytes()).hexdigest()

if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--proof',action='store_true')
    args = parser.parse_args()
    out = Path('output')
    out.mkdir(exist_ok=False)
    topic = json.loads(Path('content/stampede.json').read_text())
    scenes = topic['scenes']
    edges,cues = narrate(out,scenes)
    fps,width,samples = (4,288,4) if args.proof else (24,720,16)
    frames = []
    for n in range(math.ceil(edges[-1]*fps)):
        t = n/fps
        i = max(j for j,x in enumerate(edges) if x<=t)
        frames.append([n,i,(t-edges[i])/(edges[i+1]-edges[i]),t])
    (out/'shots.json').write_text(json.dumps(dict(width=width,samples=samples,frames=frames)))
    if shutil.which('blender'):
        run('blender','-b','--factory-startup','--python-exit-code',1,'-P','cinematic.py','--',out)
    else:
        run(sys.executable,'cinematic.py',out)
    compose(out,scenes,edges,cues,fps)
    from outro import finalize
    finalize(out,cues)
    digest = verify(out)
    (out/'review.json').write_text(json.dumps(dict(sha256=digest,proof=args.proof,
        topic=topic,edges=edges),indent=2))

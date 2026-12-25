"""Full HD delivery path. Requires Blender, g++, FFmpeg and a Kokoro recording."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from render import clock, narrate, run, verify
from soundtrack import mix

def reference_track(out,scenes):
    # These editorial timings apply only to the original Kokoro take.
    if hashlib.sha256((out/'voice.wav').read_bytes()).hexdigest()!='197d9c9703cfd53b96e217e1fc411aa04f4ce9dbc0447a16932a243a91ff7f4e':
        raise ValueError('Reference recording mismatch')
    words = ' '.join(row[2] for row in scenes).split()
    cues = []
    for times in json.loads(Path('timing.json').read_text()):
        cues.append((times[0],times[-1],[(a,b,words.pop(0)) for a,b in zip(times,times[1:])]))
    if words:
        raise ValueError('Incomplete captions')
    return [0,7.896,15.029,22.404,31.171,40.838,52.30],cues

def graphics(out,edges,cues,events=None):
    import os,re
    hosted=os.environ.get("SCALEWORLD_RENDER_PROFILE")=="hosted"
    ass = r"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
WrapStyle: 2
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: M,DejaVu Sans,56,&H00FFFFFF,&H00FFFFFF,&H00110A03,&H90090000,-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def add(a,b,style,text,layer=1):
        nonlocal ass
        ass+=f'Dialogue: {layer},{clock(a)},{clock(b)},M,,0,0,0,,{{{style}}}{text}\n'
    def bar(a,b,x,y,w,h,color,alpha='00',layer=0):
        add(a,b,rf'\an7\pos({x},{y})\p1\1c&H{color}&\alpha&H{alpha}&',
            f'm 0 0 l {w} 0 {w} {h} 0 {h}',layer)
    editorial=bool(events and all(e.get("editorial") for e in events))
    for y in range(0,1920,8):
        darkness=max((.38 if editorial else .80)*min(1,(655-y)/380),(.45 if editorial else .68)*min(1,(y-1080)/480))
        if darkness>0:
            bar(0,edges[-1],0,y,1080,8,'100802',f'{round(255*(1-darkness)):02X}')
    titles=['Cache stampede','Cache hit','Key expired','Database overload','One shared fetch','Plan for failure']
    subs=['One product. Thousands of requests.','Redis returns the cached value.',
          'Requests arrive before the refill.','Identical queries compete for connections.',
          'Other requests wait for the result.','Limit waits and stagger expirations.']
    colors=['FFE363']*2+['6686FF']*2+['C9FF63']*2
    if events is None:
        events=[dict(start=a,end=b,label=titles[i],detail=subs[i],color=colors[i])
                for i,(a,b) in enumerate(zip(edges,edges[1:]))]
    for i,event in enumerate(events):
        a,b=event['start'],event['end']
        col=event['color']
        title=event['label']
        first_cut=next(iter(event.get("cuts",[])),{})
        if first_cut.get("subject")=="reaction":
            from reaction import caption
            title=caption(first_cut)
        detail=event['detail']
        if any(c in title+detail for c in '{}\\\n\r'):
            raise ValueError('Invalid on-screen text')
        for cut in event.get("cuts",[]):
            from documentary import SOURCES
            label = "DNA  /  3D MODEL" if cut["subject"]=="helix" else (
                SOURCES[cut["subject"]][3].upper() if cut["subject"] in SOURCES else "")
            if cut.get("visual_backend")=="wan":
                label="AI-GENERATED ILLUSTRATION"
            elif cut["subject"].startswith("media:"):
                label=("3D MODEL  /  " if cut.get("model") else "ILLUSTRATION  /  ")+cut["subject"][6:].upper()
            if label:
                add(cut["first"]/24,cut["stop"]/24,
                    r'\an4\pos(72,1418)\fs29\fsp2\shad2\c&HFAEDE0&',label)
            if hosted:
                action_names={"send":"TRANSFER","confirm":"RESPONSE","record":"DATA RECORD",
                              "scan":"SCAN","verify":"VERIFICATION","compare":"COMPARISON",
                              "block":"ACCESS BLOCK","fail":"FAILED ACTION","remove":"REMOVAL",
                              "restore":"RESTORE","process":"PROCESS","open":"OPEN","tap":"INPUT"}
                actions=sorted(cut.get("actions",[]),key=lambda action:action["at"])
                for j,action in enumerate(actions):
                    title_action=action_names.get(action["kind"])
                    if not title_action: continue
                    start=max(cut["first"]/24,action["at"])
                    end=min(cut["stop"]/24,start+.9,actions[j+1]["at"] if j+1<len(actions) else start+.9)
                    if end-start<.16: continue
                    target=re.sub(r"[^A-Za-z0-9 -]","",str(action.get("target",""))).upper()[:24]
                    bar(start,end,72,220,6,49,"FFE363","00")
                    add(start,end,r'\an4\pos(92,245)\fs36\fad(45,70)\shad2\c&HFFE363&',
                        title_action+(" / "+target if target and target!="SCENE" else ""))
        size=min(85,round(1480/max(1,len(title))))
        bar(a,b,76,169,42,8,col)
        add(a,b,rf'\an4\pos(141,173)\fs32\fsp3\1c&H{col}&','BEYOND THE STACK')
        if event.get("editorial") and event.get("topology")=="mechanism":
            # The renderer carries the actual key concept, action and focus.
            # Remove generic chapter numbers/headings and preserve subtitles.
            bar(a,b,77,405,863,5,'756452','47')
            bar(a,b,77,405,int(863*b/edges[-1]),5,col)
        elif event.get('shot')!="real_world":
            add(a,b,r'\an6\pos(937,173)\fs30\fnDejaVu Sans Mono\c&HF5EAE3&',f'{i+1:02} / {len(events):02}')
            add(a,b,rf'\an4\move(76,291,76,258,0,210)\fad(80,65)\fs{size}\shad2',title)
            add(a,b,r'\an4\pos(79,340)\fad(105,60)\fs40\b0\shad2\c&HFAEDE0&',detail)
            bar(a,b,77,405,863,5,'756452','47')
            bar(a,b,77,405,int(863*(i+1)/len(events)),5,col)
        elif first_cut.get("subject")=="reaction":
            # A specific interface action label is useful; repetitive editorial
            # chapter headings obscure the animated environment.
            add(a,b,rf'\an4\move(76,291,76,258,0,210)\fad(80,65)\fs{size}\shad2',title)
    def groups(words):
        if len(' '.join(w for _,_,w in words))<=25:
            yield words
        else:
            k=min(range(1,len(words)),key=lambda k:abs(sum(len(w)+1 for _,_,w in words[:k])-sum(len(w)+1 for _,_,w in words[k:])))
            yield from groups(words[:k])
            yield from groups(words[k:])
    srt=[]
    for a,b,words in cues:
        srt.append(f'{len(srt)+1}\n{clock(a,True)} --> {clock(b,True)}\n'+' '.join(w for _,_,w in words))
        for group in groups(words):
            start,stop=group[0][0],group[-1][1]
            bar(start,stop,64,1480,880,121,'150D06','20')
            bar(start,stop,64,1480,7,121,'FFE363')
            for j,(x,y,word) in enumerate(group):
                label=' '.join(r'{\c&HFFE363&}'+w+r'{\c&HFFFFFF&}' if k==j else w
                               for k,(_,_,w) in enumerate(group))
                size=58 if sum(len(w)+1 for _,_,w in group)<=23 else 52
                add(x,group[j+1][0] if j+1<len(group) else stop,
                    rf'\pos(504,1540)\fs{size}',label,2)
    theme=next((e.get('theme') for e in events if e.get('theme')),None)
    if theme:
        from visual_theme import ass_accent
        ass=ass.replace('FFE363',ass_accent(theme))
    (out/'master.ass').write_text(ass)
    (out/'captions.srt').write_text('\n\n'.join(srt)+'\n')

def plates(out,edges,events=None):
    import subprocess
    frames=[]
    for n in range(math.ceil(edges[-1]*24)):
        t=n/24
        i=max(i for i,x in enumerate(edges) if x<=t)
        if events:
            from director import hardware
            e=next(event for event in events if event['start']<=t<event['end'])
            if e['shot'] not in hardware:
                continue
            frames.append([len(frames),hardware[e['shot']],(t-e['start'])/(e['end']-e['start']),t])
        else:
            frames.append([n,i,(t-edges[i])/(edges[i+1]-edges[i]),t])
    (out/'shots.json').write_text(json.dumps(dict(frames=frames,width=1080,samples=16,bake=True)))
    import shutil,sys
    if shutil.which('blender'):
        run('blender','-b','--factory-startup','--python-exit-code',1,'-P','cinematic.py','--',out)
    else:
        run(sys.executable,'cinematic.py',out)
    run('g++','-std=c++17','-O3','-ffast-math','-march=native','-fopenmp','raster.cpp','-o',out/'raster')
    with subprocess.Popen([out/'raster',out/'model.bin','0',str(len(frames)),'1'],stdout=subprocess.PIPE) as p:
        subprocess.run(['ffmpeg','-y','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','1080x1920','-r','24','-i','-','-c:v','libx264','-preset','ultrafast','-crf','10','-pix_fmt','yuv444p',out/'plates.mkv'],stdin=p.stdout,check=True)
        if p.wait():
            raise RuntimeError('Rasterization failed')

def finish(out,edges,cues):
    graphics(out,edges,cues)
    mix(out,edges)
    grade = 'null'
    flashes = ''.join(f",eq=brightness='0.1*max(0,1-abs(t-{t})/0.11)':eval=frame" for t in edges[1:-1])
    vf = f"format=yuv420p,{grade}{flashes},ass={out}/master.ass,fade=t=out:st={edges[-1]-.32}:d=0.31"
    run('ffmpeg','-y','-v','error','-i',out/'plates.mkv','-i',out/'mix.wav','-vf',vf,
        '-c:v','libx264','-preset','fast','-crf',15,'-pix_fmt','yuv420p','-c:a','aac','-b:a',
        '192k','-movflags','+faststart','-t',edges[-1],out/'short.mp4')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--reference',action='store_true')
    args=parser.parse_args()
    out=Path('output')
    out.mkdir(exist_ok=args.reference)
    topic=json.loads(Path('content/stampede.json').read_text())
    edges,cues=(reference_track if args.reference else narrate)(out,topic['scenes'])
    plates(out,edges)
    finish(out,edges,cues)
    from outro import finalize
    finalize(out,cues)
    digest=verify(out)
    (out/'review.json').write_text(json.dumps(dict(sha256=digest,proof=False,topic=topic,edges=edges),indent=2))

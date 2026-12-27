"""Narration-first timeline. A cue is triggered by spoken words, never an episode number."""
import json
import math
import re
from pathlib import Path

def tokens(text):
    return re.findall(r"[^\W_]+",text.casefold())

def timeline(cues,duration,rules):
    words=[]
    previous=0
    for _,_,group in cues:
        for start,end,text in group:
            if not previous<=start<end<=duration+.04:
                raise ValueError('Invalid or nonmonotonic word times')
            for part in tokens(text):
                words.append((part,start,end))
            previous=start
    events=[]
    cursor=0
    while cursor<len(words):
        matches=[]
        for rule in rules:
            for phrase in rule['when']:
                key=tokens(phrase)
                if key and key==[word[0] for word in words[cursor:cursor+len(key)]]:
                    matches.append((len(key),rule))
        if not matches:
            cursor+=1
            continue
        size,rule=max(matches,key=lambda item:item[0])
        at=words[cursor][1]
        start=max(0,at-rule.get('lead',.10))
        if events and start<=events[-1]['start']:
            raise ValueError('Overlapping scene triggers')
        events.append(dict(start=start,at=at,shot=rule['shot'],phrase=' '.join(x[0] for x in words[cursor:cursor+size]),
                           topology=rule.get('topology'),label=rule.get('label',''),detail=rule.get('detail',''),color=rule.get('color','FFE363')))
        if rule.get('device') in {'waiting','ready'}:
            events[-1]['device']=rule['device']
        if rule.get('props'):
            events[-1].update(props=rule['props'],active_prop=rule['active_prop'])
        if rule.get('prop'):
            if rule.get("subjects"):
                events[-1]["subjects"]=rule["subjects"]
            events[-1].update(prop=rule['prop'],active_prop=rule['active_prop'])
        cursor+=size
    if not events or events[0]['start']>1:
        raise ValueError('No visual for opening. Supply a matching scene rule.')
    events[0]['start']=0
    for k,event in enumerate(events):
        event['end']=events[k+1]['start'] if k+1<len(events) else duration
        if event['shot']=='real_world':
            event['spoken']=[[w,t] for w,t,_ in words if event['start']<=t<event['end']]
        if event['end']-event['start']>8:
            raise ValueError('Uncovered narration after '+event['phrase'])
    return events

def pose(event,t):
    u=(t-event['start'])/(event['end']-event['start'])
    ease=u*u*(3-2*u)
    shot=event['shot']
    if shot=='product':
        return (1,t,u,5.5-.54*ease,.54-.93*ease,.22-.28*ease,-1,0)
    if shot in ('crowd','queue','release'):
        dist=7*(31**(math.sin(math.pi*u)**2)) if shot=='crowd' else 16+12*ease
        waiting={'queue':1,'release':max(0,1-1.33*ease),'crowd':0}[shot]
        return (2,t,u,dist,-.28+.48*ease,.31,-1,waiting)
    if shot in ('tap','instant','delay','resolved'):
        touch=.25+1.7*(u-.62) if shot=='tap' else -1
        waiting={'instant':max(0,1-u*5),'delay':1,'tap':0,'resolved':0}[shot]
        return (0,t,u,6.28-.58*ease,-.28+.46*ease,.22,max(.01,touch) if shot=='tap' else -1,waiting)
    return None

def schedule(out,events,fps=24):
    plans=[]
    current=0
    with (out/'shopping.txt').open('w') as f:
        for n in range(math.ceil(events[-1]['end']*fps)):
            t=n/fps
            while current+1<len(events) and t>=events[current+1]['start']:
                current+=1
            scene=events[current]
            position=pose(scene,t)
            if position:
                print(*position,file=f)
                plans.append('commerce')
            else:
                plans.append(scene['shot'])
    (out/'direction.json').write_text(json.dumps(events,indent=2))
    return plans

hardware={'aisle':0,'cache':1,'miss':2,'load':3,'share':4,'recover':5}

def sequence(plans):
    from itertools import groupby
    for key,group in groupby(plans):
        yield key,len(list(group))

def materialize(out,events,edges,assets,records=None,visual_backend="native",pre_rendered=False):
    """Render each scene family in chronological order, then interleave streams."""
    import subprocess,sys
    from master import plates
    from render import run
    plans=schedule(out,events)
    missing=set(plans)-set(hardware)-{'commerce','architecture','real_world'}-set(assets)
    if missing:
        raise ValueError('No renderer or licensed clip for '+str(sorted(missing)))
    if 'architecture' in plans:
        from architecture import render_clip
        render_clip(out,events)
    if 'real_world' in plans:
        from world_plates import render_world_clip
        render_world_clip(out,events,records=records,visual_backend=visual_backend,pre_rendered=pre_rendered)
    if 'commerce' in plans:
        run(sys.executable,'shop_assets.py',out)
        run('g++','-std=c++17','-O3','-ffast-math','-march=native','-fopenmp','commerce.cpp','-o',out/'store')
        with subprocess.Popen([out/'store',out,out/'shopping.txt'],stdout=subprocess.PIPE) as p:
            subprocess.run(['ffmpeg','-y','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','1080x1920','-r','24','-i','-','-c:v','libx264','-preset','ultrafast','-crf','9','-pix_fmt','yuv444p',out/'phones.mkv'],stdin=p.stdout,check=True)
            if p.wait():
                raise RuntimeError('Store renderer failed')
    if any(x in hardware for x in plans):
        plates(out,edges,events)
    return plans

def edit(out,plans,assets):
    from contextlib import ExitStack
    import subprocess
    from render import EXPORT_RATE, VOICE_BITRATE
    from runner_resources import pipeline_threads
    decode,encode=pipeline_threads()
    video=['-f','rawvideo','-pix_fmt','yuv420p','-s','1080x1920','-r','24']
    geometry='fps=24,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920'
    captions=f'ass={out}/master.ass,fade=t=out:st={len(plans)/24-.27}:d=0.25'
    settings=['-c:v','libx264','-threads',str(encode),'-preset','veryfast','-crf','15',
              '-c:a','aac','-ar',str(EXPORT_RATE),'-b:a',VOICE_BITRATE,'-movflags','+faststart']
    if plans and set(plans)=={'real_world'}:
        # The world stream is already in the exact narration order. A single
        # FFmpeg graph removes the multi-gigabyte Python raw-frame round trip.
        # Keep the original crop, pixel format, subtitle, fade and AAC settings.
        source=out/'real-world.mp4'
        def frames(path):
            return int(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
                '-show_entries','stream=nb_frames','-of','csv=p=0',path]))
        if frames(source)!=len(plans):
            raise ValueError('Incomplete world stream for direct encode')
        print(f'Encoding {len(plans)} ordered world frames directly',flush=True)
        subprocess.run(['ffmpeg','-v','error','-y','-threads',str(decode),'-i',source,
            '-i',out/'mix.wav','-map','0:v:0','-map','1:a:0',
            '-vf',geometry+',format=yuv420p,'+captions,
            *settings,'-pix_fmt','yuv420p',out/'short.mp4'],check=True)
        if frames(out/'short.mp4')!=len(plans):
            raise ValueError('Direct encode lost timeline frames')
        return
    with ExitStack() as stack:
        from collections import Counter
        counts=Counter('servers' if name in hardware else name for name in plans)
        def reader(path,name):
            path=Path(path).resolve(strict=True)
            return stack.enter_context(subprocess.Popen(['ffmpeg','-v','error','-threads','1','-i',path,
                '-vf',geometry,
                '-frames:v',str(counts[name]),*video,'pipe:1'],stdout=subprocess.PIPE))
        readers={}
        if 'commerce' in plans:
            readers['commerce']=reader(out/'phones.mkv','commerce')
        if set(plans)&set(hardware):
            readers['servers']=reader(out/'plates.mkv','servers')
        if 'architecture' in plans:
            readers['architecture']=reader(out/'architecture.mkv','architecture')
        if 'real_world' in plans:
            readers['real_world']=reader(out/'real-world.mp4','real_world')
        for name in set(plans)-set(hardware)-{'commerce','architecture','real_world'}:
            readers[name]=reader(assets[name],name)
        encoder=stack.enter_context(subprocess.Popen(['ffmpeg','-v','error','-y',*video,'-i','pipe:0',
            '-i',out/'mix.wav','-vf',captions,*settings,out/'short.mp4'],stdin=subprocess.PIPE))
        size=1080*1920*3//2
        for i,name in enumerate(plans,1):
            if i==1 or i%120==0 or i==len(plans):
                print(f"Encoding frame {i}/{len(plans)}",flush=True)
            source='servers' if name in hardware else name
            frame=readers[source].stdout.read(size)
            if len(frame)!=size:
                raise ValueError('Missing or short source for '+source)
            encoder.stdin.write(frame)
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError('Encoding failed')
        for process in readers.values():
            if process.wait():
                raise RuntimeError('Scene decode failed')

def prepare_direct(out,topic,rules,edges,cues,assets,short=True,visual_backend="native"):
    import time
    started=time.monotonic()
    from story_engine import automatic
    events=timeline(cues,edges[-1],rules) if rules else automatic(out,cues,edges[-1],topic.get('library'),topic.get('architecture',True))
    if topic.get("slot") and visual_backend=="native":
        from editorial_sync import align
        from content_optimization import choose_edit_arm
        from episode_generator import history
        topic["edit_arm"]=topic.get("edit_arm") or choose_edit_arm(history())
        events=align(events,cues,edges[-1],topic["edit_arm"])
    from architecture import select
    select(events,cues,topic)
    # Every visual (including architecture) must have an independent speech clock.
    for i,event in enumerate(events):
        event["scene_id"]=f"scene-{i:03d}"
        event["spoken"]=[[w,a] for _,_,group in cues for a,b,word in group
            if event["start"]<=a<event["end"] for w in tokens(word)]
    if topic.get("slot"):
        if visual_backend=="native":
            from adaptive_storyboard import compile_episode
            from episode_generator import model_json
            print("Compiling narration-grounded native world",flush=True)
            # New catalog scripts already passed this deterministic native
            # compiler with simulated speech. First keep that validated path;
            # use optional inference only if the actual word cuts reveal a gap.
            if topic.get("animation_contract",{}).get("policy")=="native-beat-contract-v1":
                try:events=compile_episode(events,topic,None)
                except ValueError:
                    if topic.get("narration_source")=="authored_catalog":raise
                    events=compile_episode(events,topic,model_json)
            else:
                events=compile_episode(events,topic,model_json)
        else:
            from mechanism_visual import select as select_mechanisms
            select_mechanisms(events,topic)
    from visual_theme import select_episode_theme,ass_accent
    from episode_generator import history
    theme=select_episode_theme(history() if topic.get('slot') else (),topic.get('theme'))
    topic['theme']=theme
    for event in events:
        event['theme']=theme
        event['color']=ass_accent(theme)
    print('Episode visual theme:',theme,flush=True)
    print(f'Initial scene planning: {time.monotonic()-started:.1f}s',flush=True)
    started=time.monotonic()
    if any(event['shot']=='real_world' and not event.get("adaptive") for event in events):
        from context_storyboard import apply
        from episode_generator import model_json
        print("Starting context storyboard planning",flush=True)
        apply(events,model_json)
    print(f'Context storyboard: {time.monotonic()-started:.1f}s',flush=True)
    started=time.monotonic()
    assets={**assets,**{k:v['path'] for k,v in topic.get('library',{}).items()}}
    records={}
    if any(e["shot"]=="real_world" for e in events):
        from documentary import credits
        from world_plates import motion_plan
        plan=list(motion_plan(events))
        if visual_backend=="hybrid":
            from video_ai import decorate, Budget
            routes=decorate(plan,24)
            Budget.configured().check(routes)
            topic["visual_backend"]="hybrid"
            topic["description"]=topic.get("description","")+"\nAI-generated visuals are illustrative; technical action scenes are simulated."
        for e in events:
            if e["shot"]=="real_world":
                e["cuts"]=[s for s in plan if math.ceil(e["start"]*24)<=s["first"]<math.ceil(e["end"]*24)]
        from subject_media import prepare, attribution
        print(f"Starting visual asset preparation: {len(plan)} cuts",flush=True)
        records=prepare(plan,out/"world-plates")
        print(f"Verified visual asset preparation: {time.monotonic()-started:.1f}s",flush=True)
        if records:
            topic["visual_sources"]=records
            for event in events:
                for cut in event.get("cuts",[]):
                    if "recipe" in records.get(cut["subject"],{}):
                        cut["model"]=True
        topic["description"]=topic.get("description","")+credits(plan)+attribution(records)
    if topic.get("slot") and visual_backend=="native":
        from cinematic_policy import require
        (out/"preflight-plan.json").write_text(json.dumps(events,indent=2))
        coverage=require(events)
        print("Native cinematic coverage:",json.dumps(coverage),flush=True)
    if visual_backend=="hybrid" and not any(e["shot"]=="real_world" for e in events):
        raise ValueError("Hybrid profile has no eligible real-world scenes")
    # Qwen is only needed through visual planning/asset preparation. On a
    # standard 8 GB runner, release its memory before native render and CLIP.
    import os,shutil,subprocess
    if os.environ.get("SCALEWORLD_RENDER_PROFILE")=="hosted" and shutil.which("ollama"):
        subprocess.run(["ollama","stop","qwen2.5:3b"],check=False,timeout=60)
    return dict(topic=topic,events=events,edges=edges,cues=cues,assets=assets,
                records=records,short=short,visual_backend=visual_backend,
                cinematic_policy="adaptive-world-v2" if topic.get("slot") and visual_backend=="native" else None)


def finish_direct(out,state,*,pre_rendered=False):
    from master import graphics
    from soundtrack import mix
    from render import verify
    topic,events,edges,cues,assets,records,short,visual_backend=(
        state[key] for key in ("topic","events","edges","cues","assets","records","short","visual_backend"))
    print("Assembly: materializing scene streams",flush=True)
    plans=materialize(out,events,edges,assets,records,visual_backend=visual_backend,
                      pre_rendered=pre_rendered)
    print("Assembly: generating caption graphics",flush=True)
    graphics(out,edges,cues,events)
    mix(out,edges,events=events,theme=topic.get("theme"))
    print("Assembly: encoding timeline",flush=True)
    edit(out,plans,assets)
    from outro import finalize
    print('Assembly: rendering closing card',flush=True)
    finalize(out,cues,theme=topic.get('theme'),recording=out/"closing.wav" if (out/"closing.wav").is_file() else None)
    print('Assembly: verifying final video',flush=True)
    sync_policy=None
    if topic.get("slot") and visual_backend=="native":
        from narration_clock import build as build_clock,verify as verify_clock,POLICY as sync_policy
        build_clock(out,events,cues)
        verify_clock(out,events)
    digest=verify(out,short=short)
    from audio_quality import report as check_audio
    from voice_master import POLICY as audio_policy
    if topic.get("slot"):check_audio(out,strict=True,reference=True)
    if short and topic.get('slot'):
        import subprocess
        from thumbnail_optimizer import select
        try:
            select(out)
        except (OSError,ValueError,subprocess.SubprocessError) as exc:
            print('Cover preview unavailable:',type(exc).__name__,flush=True)
    if short and topic.get("slot"):
        from episode_policy import apply_format
        import subprocess
        duration=float(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
            "-show_entries","stream=duration","-of","csv=p=0",out/"short.mp4"]))
        apply_format(topic,duration)
    (out/'review.json').write_text(json.dumps(dict(sha256=digest,proof=not short,topic=topic,edges=edges,semantic_policy=state.get("semantic_policy"),cinematic_policy=state.get("cinematic_policy"),narration_clock_policy=sync_policy,audio_policy=audio_policy if topic.get("slot") else None,editorial_policy="editorial-sync-v1" if events and all(e.get("editorial") for e in events) else None),indent=2))

def direct(out,topic,rules,edges,cues,assets,short=True,visual_backend="native",prepare_only=False):
    import time
    start=time.monotonic()
    state=prepare_direct(out,topic,rules,edges,cues,assets,short,visual_backend)
    print(f"Storyboard and asset preparation: {time.monotonic()-start:.1f}s",flush=True)
    if topic.get("slot") and visual_backend=="native":
        import os
        if os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("SCALEWORLD_RENDER_PROFILE")=="hosted":
            from skin_texture import setup
            directory=out/"skin-textures"
            setup(directory)
            os.environ["SCALEWORLD_SKIN_DIR"]=str(directory.resolve())
            os.environ["SCALEWORLD_REQUIRE_PHOTO_SKIN"]="1"
        from visual_recovery import preflight,POLICY
        preflight(out,state)
        state["semantic_policy"]=POLICY
    if prepare_only:
        if visual_backend!="native":
            raise ValueError("Distributed rendering supports native CPU only")
        from outro import voice
        voice(out)
        (out/"prepared-state.json").write_text(json.dumps(state,indent=2))
    else:
        if state.get("semantic_policy"):
            (out/"prepared-state.json").write_text(json.dumps(state,indent=2))
        finish_direct(out,state)
        if state.get("semantic_policy"):
            from visual_recovery import recover_and_audit
            recover_and_audit(out)


if __name__=='__main__':
    import argparse
    from master import reference_track
    from render import narrate
    parser=argparse.ArgumentParser()
    parser.add_argument('--topic',type=Path,default=Path('content/stampede.json'))
    parser.add_argument('--speed',type=float,default=1.0)
    parser.add_argument('--rules',type=Path)
    parser.add_argument('--audio',type=Path)
    parser.add_argument('--words',type=Path)
    parser.add_argument('--natural-duration',action='store_true')
    parser.add_argument('--out',type=Path,default=Path('output'))
    parser.add_argument('--reference',action='store_true')
    parser.add_argument('--prepare-only',action='store_true',help='Prepare narration and storyboard for distributed rendering')
    parser.add_argument('--visual-backend',choices=['native','hybrid'],default='native',help='Hybrid requires local Wan2.2 checkpoint and CUDA GPU')
    args=parser.parse_args()
    if not .95<=args.speed<=1.05:
        parser.error('Speed must be between 0.95 and 1.05')
    topic=json.loads(args.topic.read_text())
    import os
    if os.getenv("GITHUB_EVENT_NAME") in {"push","schedule","workflow_dispatch"} and os.getenv("CHANNEL_UPLOADS"):
        from catalog_engine import verify_catalog_episode
        verify_catalog_episode(topic,json.loads(Path("trend-evidence.json").read_text()))
    if args.rules is None and isinstance(topic.get('rules'),str):
        args.rules=args.topic.parent/topic['rules']
    args.out.mkdir(exist_ok=args.reference)
    short=not args.natural_duration
    if args.audio or args.words:
        if not args.audio or not args.words or args.reference:
            parser.error('Supply --audio and --words together without --reference')
        from story_engine import imported
        edges,cues=imported(args.out,args.audio,args.words)
        short=False
    elif args.reference:
        edges,cues=reference_track(args.out,topic['scenes'])
    else:
        from outro import body
        scenes=[list(s) for s in topic['scenes']]
        scenes[-1][2]=body(scenes[-1][2])
        edges,cues=narrate(args.out,scenes,short=short,speed=args.speed,whole_sentences=bool(topic.get("slot")))
        topic['narration_speed']=args.speed
    rules=json.loads(args.rules.read_text()) if args.rules else topic.get('rules')
    try:
        direct(args.out,topic,rules,edges,cues,topic.get('assets',{}),short,visual_backend=args.visual_backend,prepare_only=args.prepare_only)
    except ValueError as exc:
        if args.visual_backend=="hybrid":
            raise
        from rendered_semantics import SemanticFailure
        if not (topic.get("slot") and topic.get("catalog_id") and
                (isinstance(exc,SemanticFailure) or str(exc).startswith("No eligible verified visual for "))):
            raise
        import os,sys,subprocess,shutil
        # Hosted retries must preserve the original slot/catalog identity in
        # workflow outputs. Never recursively replace candidate.json here.
        if os.getenv("CATALOG_WORKFLOW_ATTEMPT")=="true":
            # A known content rejection is distinct from infrastructure,
            # authentication, or code failure. The hosted caller owns retries.
            print("::notice::Candidate rejected by visual gate: "+str(exc),flush=True)
            sys.exit(78)
        if args.reference or args.audio or args.words:
            raise
        excluded=json.loads(os.environ.get("FAILED_VISUAL_TOPICS","[]"))
        excluded.append(topic["catalog_id"])
        if len(excluded)>=3:
            print("::notice::Visual alternatives exhausted; no publication.")
            sys.exit(78)
        print("Selecting another verified catalog topic after visual rejection",flush=True)
        from episode_generator import generate, NoFreshStory
        try:
            generate(topic["slot"],excluded,mode="random")
        except NoFreshStory as reason:
            print(f"::notice::{reason}. No publishable visual alternative.")
            sys.exit(78)
        # Only remove the output created by this invocation, never arbitrary existing data.
        shutil.rmtree(args.out)
        env=dict(os.environ,FAILED_VISUAL_TOPICS=json.dumps(excluded))
        flags=["--prepare-only"] if args.prepare_only else []
        child=subprocess.run([sys.executable,__file__,"--topic","candidate.json",
                        "--out",str(args.out),"--speed",str(args.speed),*flags],env=env,check=False)
        if child.returncode==78:
            sys.exit(78)
        child.check_returncode()

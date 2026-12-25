"""Channel-wide closing line, applied before the final review hash."""
from pathlib import Path
import re
import subprocess
import wave
from branding import SIGNATURE

CTA="Subscribe to ScaleWithJS YouTubeChannel for more"
CARD=4.0

def body(script):
    return re.sub(r'(?i)(?:\s*(?:follow\s+Scale\s*With\s*JS|'+re.escape(CTA).replace('ScaleWithJS',r'Scale\s*With\s*JS').replace('YouTubeChannel',r'YouTube\s*Channel')+r')[.! ]*)+$','',script).strip()

def card(out,theme=None):
    from PIL import Image,ImageDraw,ImageFont
    import numpy as np
    y,x=np.ogrid[:1920,:1080]
    light=np.exp(-((x-515)/680)**2-((y-749)/615)**2)
    bg=Image.fromarray(np.stack([4+9*light,10+32*light,22+48*light],axis=-1).astype('uint8'))
    accent_color='#61e6ff'
    if theme:
        from architecture import backdrop
        from visual_theme import accent
        bg=backdrop(theme)
        accent_color=tuple(round(v*255) for v in accent(theme))
    def font(size):
        return ImageFont.truetype('DejaVuSans-Bold.ttf',size)
    def smooth(x):
        t=max(0,min(1,x))
        return t*t*(3-2*t)
    with subprocess.Popen(['ffmpeg','-y','-v','error','-f','rawvideo','-pix_fmt','rgb24',
            '-s','1080x1920','-r','24','-i','-','-c:v','libx264','-crf','13','-preset','veryfast',
            '-pix_fmt','yuv420p',out/'card.mp4'],stdin=subprocess.PIPE) as p:
        for i in range(round(CARD*24)):
            t=i/24
            im=bg.copy()
            d=ImageDraw.Draw(im)
            for j in range(3):
                r=166+113*((t*.34+j/3)%1)
                d.ellipse((540-r,608-r,540+r,608+r),outline=(14,61,84),width=3)
            for j in range(20):
                px=45+(j*173)%988
                py=170+(j*399-t*49)%1510
                d.ellipse((px,py,px+4,py+4),fill='#338298')
            d.text((540,250),'B E Y O N D   T H E   S T A C K',font=font(32),fill='#9bb8ca',anchor='mm')
            a=smooth(t/.32)
            w=round((118+14*t)*a)+1
            if w>4:
                d.rounded_rectangle((540-w,608-w*.71,540+w,608+w*.71),radius=w*.31,fill='#ff253d')
                d.polygon([(540-w*.2,608-w*.33),(540+w*.35,608),(540-w*.2,608+w*.33)],fill='white')
            lines=[('Subscribe to',890,67,'#f8fafc'),('ScaleWithJS',1032,124,accent_color),('YouTubeChannel for more',1176,60,'#f8fafc')]
            assert ' '.join(x[0] for x in lines)==CTA
            for j,(s,h,size,c) in enumerate(lines):
                u=smooth((t-.06*j)/.31)
                if u:
                    if theme:
                        from visual_theme import readable_foreground
                        # Opaque backing guarantees contrast even on a gradient or moving decoration.
                        ink=tuple(round(v*255) for v in readable_foreground((.025,.025,.025)))
                        pos=(540,h+42*(1-u))
                        bounds=d.textbbox(pos,s,font=font(size),anchor='mm')
                        d.rounded_rectangle((bounds[0]-14,bounds[1]-8,bounds[2]+14,bounds[3]+8),radius=12,fill=(6,6,6))
                        d.text(pos,s,font=font(size),fill=ink,anchor='mm')
                    else:
                        d.text((540,h+42*(1-u)),s,font=font(size),fill=c,anchor='mm')
            d.rounded_rectangle((390,1320,390+300*smooth(t/CARD),1327),3,fill=accent_color)
            p.stdin.write(im.tobytes())
        p.stdin.close()
        if p.wait():
            raise RuntimeError('End card render failed')

SPOKEN_CTA=CTA+"."

def spoken_cta(g2p):
    """Build one speech sequence with no internal brand/channel word breaks."""
    # Ask the English lexicon for the known component sounds (including
    # the two letter names in JS), then fuse their phonemes BEFORE synthesis.
    # Feeding CamelCase directly to a G2P can split or misread its compounds.
    # The literal CTA and its captions remain the two single written words.
    segments=(("Subscribe to",False),("Scale with J S",True),
              ("YouTube channel",True),("for more.",False))
    if " ".join(("Subscribe to", "ScaleWithJS", "YouTubeChannel", "for more."))!=SPOKEN_CTA:
        raise ValueError("Closing pronunciation does not match CTA")
    units=[]
    for text,compound in segments:
        phonemes=g2p(text)[0].split()
        if not phonemes:
            raise ValueError("Missing closing pronunciation")
        units.append("".join(phonemes) if compound else " ".join(phonemes))
    return " ".join(units)

def voice(out):
    import numpy as np
    from kokoro import KPipeline
    pipeline=KPipeline(lang_code='a',repo_id='hexgrad/Kokoro-82M')
    chunks=[np.asarray(a) for _,_,a in
        pipeline.generate_from_tokens(spoken_cta(pipeline.g2p),voice='af_heart',speed=1.0)]
    if len(chunks)!=1:
        raise ValueError('Closing narration must be synthesized as one continuous utterance')
    samples=chunks[0]
    if not np.isfinite(samples).all() or max(abs(samples))<.01:
        raise ValueError('Missing CTA voice')
    # Trim only verified low-energy gaps; preserve consonants and breaths.
    from render import compact_silence
    samples=compact_silence(samples,24000)
    with wave.open(str(out/'closing.wav'),'wb') as w:
        w.setparams((1,2,24000,0,'NONE','NONE'))
        w.writeframes((samples*(.84*32767/max(abs(samples)))).astype('<i2').tobytes())

def close(out,*,end=None,recording=None,theme=None):
    from render import EXPORT_RATE, VOICE_BITRATE, VOICE_FILTER, clock
    out=Path(out)
    path=out/'short.mp4'
    if end is None:
        end=float(subprocess.check_output(['ffprobe','-v','error','-show_entries',
            'format=duration','-of','default=nw=1:nk=1',path]))
    if recording is None:
        voice(out)
        recording=out/'closing.wav'
    with wave.open(str(recording)) as w:
        pace=max(1,w.getnframes()/w.getframerate()/(CARD-.25))
    if theme:
        card(out,theme=theme)
    else:
        card(out)
    mix=out/'mix.wav'
    original=['-i',mix] if mix.is_file() else []
    body_audio='[3:a]' if original else '[0:a]'
    filters=(f'[0:v]trim=end={end},setpts=PTS-STARTPTS,fps=24,setsar=1[v];'
             f'{body_audio}atrim=end={end},asetpts=PTS-STARTPTS,aresample={EXPORT_RATE},afade=t=out:st={end-.1}:d=0.1[a];'
             f'[2:a]atempo={pace},{VOICE_FILTER},aresample={EXPORT_RATE},adelay=100,apad,atrim=end={CARD}[speech];'
             '[v][a][1:v][speech]concat=n=2:v=1:a=1[base][audio];[base]'+SIGNATURE+'[video]')
    subprocess.run(['ffmpeg','-v','error','-y','-i',path,'-i',out/'card.mp4','-i',recording,*original,
        '-filter_complex',filters,'-map','[video]','-map','[audio]','-c:v','libx264',
        '-crf','15','-preset','veryfast','-pix_fmt','yuv420p','-c:a','aac','-ar',str(EXPORT_RATE),'-b:a',VOICE_BITRATE,
        '-movflags','+faststart',out/'closed.mp4'],check=True)
    srt=out/'captions.srt'
    blocks=[b for b in srt.read_text().strip().split('\n\n') if b and b.splitlines()[1].split(' --> ')[0]<clock(end,True)]
    if blocks:
        last=blocks[-1].splitlines()
        if last[1].split(' --> ')[1]>clock(end,True):
            last[1]=last[1].split(' --> ')[0]+' --> '+clock(end,True)
            last[2:]=[body(' '.join(last[2:]))]
            blocks[-1]='\n'.join(last)
    blocks.append(f'{len(blocks)+1}\n{clock(end,True)} --> {clock(end+CARD,True)}\n{CTA}')
    srt.write_text('\n\n'.join(blocks)+'\n')
    (out/'closed.mp4').replace(path)

def cutoff(cues):
    """Remove a previous channel sign-off, even if it crosses caption groups."""
    words=[(a,b,w) for _,_,group in cues for a,b,w in group]
    full=' '.join(w for _,_,w in words)
    keep=len(body(full).split())
    if body(full)==full.strip():
        return None
    if not keep:
        raise ValueError('The episode needs content before the subscription prompt')
    return (words[keep-1][1]+words[keep][0])/2

def finalize(out,cues,theme=None,recording=None):
    close(out,end=cutoff(cues),theme=theme,recording=recording)

"""Channel-wide closing line, applied before the final review hash."""
from pathlib import Path
import re
import subprocess
import wave
from branding import SIGNATURE

CTA="Enjoyed this? Hit like and subscribe to ScaleWithJS for more tech insights. Thanks for showing some love!"
CARD=7.5
LEGACY_CTA="Subscribe to ScaleWithJS YouTubeChannel for more"


def _closing_pattern(phrase):
    parts=[]
    for word in phrase.split():
        stem=word.rstrip(".!?")
        token=re.escape(stem).replace("ScaleWithJS",r"Scale\s*With\s*JS").replace("YouTubeChannel",r"YouTube\s*Channel")
        parts.append(token+(r"[.!?]*" if stem!=word else ""))
    return r"\s+".join(parts)


def body(script):
    endings="|".join(_closing_pattern(line) for line in (CTA,LEGACY_CTA,"Follow ScaleWithJS"))
    return re.sub(r"(?i)(?:\s*(?:"+endings+r")[.!? ]*)+$","",script).strip()


def card(out,theme=None):
    """Keep the spoken message visible, with a progressive like/subscribe/love animation."""
    from PIL import Image,ImageDraw,ImageFont
    import numpy as np
    import math
    y,x=np.ogrid[:1920,:1080]
    light=np.exp(-((x-480)/680)**2-((y-760)/615)**2)
    bg=Image.fromarray(np.stack([4+9*light,10+32*light,22+48*light],axis=-1).astype('uint8'))
    accent_color=(97,230,255)
    if theme:
        from architecture import backdrop
        from visual_theme import accent
        bg=backdrop(theme)
        accent_color=tuple(round(v*255) for v in accent(theme))
    fonts={size:ImageFont.truetype('DejaVuSans-Bold.ttf',size) for size in (38,46,54,63,104)}
    def smooth(x):
        t=max(0,min(1,x))
        return t*t*(3-2*t)
    def blend(a,b,u):
        return tuple(round(x+(y-x)*u) for x,y in zip(a,b))
    def heart(d,cx,cy,r,color):
        # Draw a real heart shape, not an emoji (font-independent in CI).
        d.ellipse((cx-r,cy-r,cx,cy),fill=color)
        d.ellipse((cx,cy-r,cx+r,cy),fill=color)
        d.polygon([(cx-r,cy-r*.46),(cx+r,cy-r*.46),(cx,cy+r*.85)],fill=color)
    with subprocess.Popen(['ffmpeg','-y','-v','error','-f','rawvideo','-pix_fmt','rgb24',
            '-s','1080x1920','-r','24','-i','-','-c:v','libx264','-crf','13','-preset','veryfast',
            '-pix_fmt','yuv420p',out/'card.mp4'],stdin=subprocess.PIPE) as p:
        for i in range(round(CARD*24)):
            t=i/24
            im=bg.copy()
            d=ImageDraw.Draw(im)
            for j in range(3):
                r=180+138*((t*.30+j/3)%1)
                d.ellipse((480-r,682-r,480+r,682+r),outline=blend((14,37,50),accent_color,.25),width=3)
            for j in range(28):
                px=45+(j*173)%988
                py=170+(j*399-t*65)%1510
                d.ellipse((px,py,px+5,py+5),fill=accent_color)
            # A dark, neutral panel makes the exact CTA readable in all 10,000 themes.
            panel=blend((10,17,28),accent_color,.025+.055*(.5+.5*math.sin(t*3.2)))
            d.rounded_rectangle((65,277,934,1239),radius=52,fill=panel,outline=blend((10,17,28),accent_color,.45),width=3)
            d.text((500,383),'Enjoyed this?',font=fonts[63],fill='white',anchor='mm')
            d.text((500,503),'ScaleWithJS',font=fonts[104],fill='white',anchor='mm')
            d.line((180,574,820,574),fill=blend((10,17,28),accent_color,.65),width=4)
            # Highlight the two actions in narration order, then reveal the heart.
            # These beats are editorial estimates, not forced-aligned word boundaries.
            liked=smooth((t-.9)/.38)
            subscribed=smooth((t-1.85)/.38)
            loved=smooth((t-4.8)/.38)
            for x1,x2,label,active in ((123,403,'Hit like',liked),(428,876,'Subscribe',subscribed)):
                fill=blend((27,40,57),accent_color,active*.20)
                edge=blend((77,100,120),accent_color,active)
                d.rounded_rectangle((x1,635,x2,764),radius=30,fill=fill,outline=edge,width=4)
                if label=='Hit like':
                    # Stylized thumbs-up glyph.
                    d.rounded_rectangle((144,684,159,721),radius=3,fill=edge)
                    d.polygon([(165,684),(179,674),(185,664),(195,668),(195,683),(214,683),(220,690),(214,713),(205,721),(165,721)],fill=edge)
                    d.text((300,700),label,font=fonts[38],fill='white',anchor='mm')
                else:
                    d.rounded_rectangle((452,674,518,724),radius=12,fill=(239,52,67))
                    d.polygon([(477,685),(477,713),(500,699)],fill='white')
                    d.text((692,700),label,font=fonts[46],fill='white',anchor='mm')
            d.text((500,839),'for more tech insights.',font=fonts[54],fill='white',anchor='mm')
            d.text((500,965),'Thanks for showing',font=fonts[54],fill='white',anchor='mm')
            d.text((460,1050),'some love!',font=fonts[54],fill='white',anchor='mm')
            pulse=1+.10*loved*math.sin(t*8)
            heart(d,668,1052,34*pulse,blend((102,117,136),(255,91,120),loved))
            d.rounded_rectangle((148,1157,852,1166),radius=4,fill=(42,56,70))
            d.rounded_rectangle((148,1157,148+704*(i+1)/round(CARD*24),1166),radius=4,fill=accent_color)
            p.stdin.write(im.tobytes())
        p.stdin.close()
        if p.wait():
            raise RuntimeError('End card render failed')


SPOKEN_CTA=CTA


def spoken_cta(g2p):
    """Build one continuous speech sequence with no internal brand word breaks."""
    segments=(("Enjoyed this? Hit like and subscribe to",False),
              ("Scale with J S",True),
              ("for more tech insights. Thanks for showing some love!",False))
    if " ".join((segments[0][0],"ScaleWithJS",segments[-1][0]))!=SPOKEN_CTA:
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
    from voice_master import validate_source,write_raw,master,EXPORT_RATE
    from render import compact_silence
    # Synthesize at a natural speaking rate, never accelerate a recorded
    # closing line with an audio time-stretch filter.
    for speed in (1.0,1.035,1.07):
        chunks=[np.asarray(a) for _,_,a in
            pipeline.generate_from_tokens(spoken_cta(pipeline.g2p),voice='af_heart',speed=speed)]
        if len(chunks)!=1:
            raise ValueError('Closing narration must be one continuous utterance')
        samples=compact_silence(validate_source(chunks[0]),24000)
        if len(samples)/24000<=CARD-.30:break
    else:
        raise ValueError("Closing voice does not fit naturally; refusing time compression")
    write_raw(out/'closing-raw.wav',samples)
    master(out/'closing-raw.wav',out/'closing.wav',expected_samples=len(samples)*2)


def audio_filters(body_audio,closing_audio,end):
    """One audio chain shared by production and genuine speech regression."""
    from render import EXPORT_RATE
    return (f'[{body_audio}]atrim=end={end},asetpts=PTS-STARTPTS,aresample={EXPORT_RATE},'
            f'afade=t=out:st={max(0,end-.02)}:d=0.02[a];'
            f'[{closing_audio}]aresample={EXPORT_RATE},adelay=100,apad,atrim=end={CARD}[speech]')


def close(out,*,end=None,recording=None,theme=None):
    from render import EXPORT_RATE, VOICE_BITRATE, clock
    out=Path(out)
    path=out/'short.mp4'
    if end is None:
        end=float(subprocess.check_output(['ffprobe','-v','error','-show_entries',
            'format=duration','-of','default=nw=1:nk=1',path]))
    if recording is None:
        voice(out)
        recording=out/'closing.wav'
    with wave.open(str(recording)) as w:
        duration=w.getnframes()/w.getframerate()
        rate=w.getframerate()
    if duration>CARD-.15:raise ValueError("Closing recording exceeds natural delivery window")
    if rate!=EXPORT_RATE:
        from voice_master import master
        prepared=out/"closing-master.wav"
        master(recording,prepared,expected_samples=round(duration*EXPORT_RATE),rate=rate)
        recording=prepared
    if theme:
        card(out,theme=theme)
    else:
        card(out)
    mix=out/'mix.wav'
    original=['-i',mix] if mix.is_file() else []
    body_audio='3:a' if original else '0:a'
    filters=(f'[0:v]trim=end={end},setpts=PTS-STARTPTS,fps=24,setsar=1[v];'+
             audio_filters(body_audio,'2:a',end)+';'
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

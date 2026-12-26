"""Original deterministic sound cues generated at the voice sample rate."""
import wave

def mix(out,edges,events=(),theme=None):
    import numpy as np
    with wave.open(str(out/'voice.wav')) as f:
        if (f.getframerate(),f.getnchannels(),f.getsampwidth())!=(48000,1,2):
            raise ValueError('Expected 48k mono PCM16')
        voice = np.frombuffer(f.readframes(f.getnframes()),'<i2')/32768.
    # Voice is the sole audio source by default. Retain editorial timing
    # evidence without audible synthetic drones, pings or side-chain pumping.
    import os, shutil
    if os.getenv("SCALEWORLD_ENABLE_SOUND_CUES","0")!="1":
        if any(e.get("editorial") for e in events):
            from editorial_sync import write_report
            write_report(out,events,len(voice))
        shutil.copyfile(out/'voice.wav',out/'mix.wav')
        return
    import hashlib
    seed=int.from_bytes(hashlib.sha256(str(theme or 'default').encode()).digest()[:8],'big')
    rng = np.random.default_rng(seed)
    t = np.arange(len(voice))/48000
    tau = np.pi*2
    bed = .008*np.sin(tau*66*t)*(.7+.3*np.sin(tau*.3*t))
    for i,edge in enumerate(edges[:-1]):
        left,right = max(0,int((edge-.36)*48000)),min(len(t),int((edge+.85)*48000))
        x = t[left:right]-edge
        y = np.maximum(x,0)
        hiss = np.convolve(rng.normal(size=len(x)),np.ones(20)/20,'same')
        # Scene-specific minor/major harmonics, gently pulsed under speech.
        seg = slice(int(edge*48000),int(edges[i+1]*48000))
        z = t[seg]-edge
        root = [110,146.83,98,82.41,130.81,110][i%6]
        env = np.clip(np.minimum(z,edges[i+1]-edge-z)*3,0,1)
        for ratio in (1,1.5,2.4 if i in (2,3) else 2.5):
            bed[seg] += .006*env*np.sin(tau*root*ratio*z)*(.68+.32*np.sin(tau*.6*z))
        beat = z%(.375 if i==3 else .75)
        bed[seg] += .015*env*np.sin(tau*(root*3*beat+1.7*(1-np.exp(-18*beat))))*np.exp(-15*beat)
        air = .085*hiss*np.exp(-((x+.04)/.15)**2)
        impact = .056*np.sin(tau*(55*y+1.9*(1-np.exp(-32*y))))*np.exp(-7*y)
        ping = .016*np.sin(tau*[528,660,396,330,792,660][i%6]*y)*np.exp(-11*y)
        bed[left:right] += air+impact+ping
    # Preserve the existing original procedural bed, but drive accent timing
    # from the exact same narration clock as the edited visual scenes.
    if any(e.get("editorial") for e in events):
        from editorial_sync import write_report
        cues=write_report(out,events,len(voice))
        for cue in cues:
            left=cue["audio_sample"];right=min(len(t),left+7680)
            if right<=left:continue
            x=np.arange(right-left)/48000
            # Distinct short original effects; no added licensed recordings.
            kind=cue["kind"]
            hz={"transfer":760,"response":920,"mapping":610,"resolution":690,
                "verification":820,"storage":440,"comparison":560,"prevention":260,
                "block":230,"fail":210,"transition":380}.get(kind,540)
            level=.011 if kind=="transition" else .025
            bed[left:right]+=level*np.sin(tau*(hz*x+38*x*x))*np.minimum(1,x*160)*np.exp(-25*x)
    else:
        frequencies={'send':660,'receive':440,'confirm':880,'scan':740,'open':520,'fail':220,'restore':550}
        for event in events:
            for cue in event.get('storyboard_actions',[]):
                hz=frequencies.get(cue.get('kind'))
                if not hz:continue
                left=max(0,int(cue['at']*48000)); right=min(len(t),left+9600)
                if right<=left:continue
                x=np.arange(right-left)/48000
                bed[left:right]+=.018*np.sin(tau*hz*x)*np.minimum(1,x*100)*np.exp(-22*x)
    # Duck the sound bed under speech using the local voice envelope.
    energy = np.cumsum(np.r_[0.,np.pad(abs(voice),(1200,1199))])
    gain = .55/(1+18*(energy[2400:]-energy[:-2400])/2400)
    mixed = voice+bed*gain*np.clip(np.minimum(t,t[-1]-t)*8,0,1)
    mixed *= min(1,.89/max(.001,np.max(abs(mixed))))
    with wave.open(str(out/'mix.wav'),'wb') as f:
        f.setparams((1,2,48000,0,'NONE','NONE'))
        f.writeframes((mixed*32767).astype('<i2').tobytes())

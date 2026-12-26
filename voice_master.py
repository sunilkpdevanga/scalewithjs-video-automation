"""Loss-minimizing speech mastering. No pitch change, dynamic loudness
normalization, noise suppression or speech-band EQ on the production voice.

Kokoro synthesizes at 24 kHz; the delivery master uses exact-duration 48 kHz
PCM and a single high-quality AAC encode. Upsampling adds no source detail.
"""
import json
import math
import subprocess
from pathlib import Path
import wave

POLICY = "clean-voice-v1"
SOURCE_RATE = 24000
EXPORT_RATE = 48000
TARGET_LUFS = -16.5
PEAK_CEILING = -2.5
VOICE_BITRATE = "256k"
# Remove only subsonic rumble. Resample once with a high-quality sinc filter.
RESAMPLE = "aresample=48000:resampler=soxr:precision=28"
FILTER = f"highpass=f=45,{RESAMPLE}"

def _run(args, **kwargs):
    return subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", *map(str,args)],
                          check=True, timeout=180, **kwargs)

def validate_source(samples):
    import numpy as np
    samples=np.asarray(samples,dtype=np.float32)
    if samples.ndim!=1 or not len(samples) or not np.isfinite(samples).all():
        raise ValueError("Invalid synthesized speech")
    if float(np.sqrt(np.mean(samples.astype(np.float64)**2)))<.003:
        raise ValueError("Silent or unusable synthesized speech")
    # Isolated model overshoots can be linearly attenuated before PCM conversion;
    # a sustained flat-topped or clipped model waveform is not clean speech.
    clipped=np.abs(samples)>=.999
    if np.count_nonzero(clipped)>max(2,len(samples)*.0005):
        raise ValueError("Synthesized speech contains excessive full-scale samples")
    return samples

def write_raw(path,samples):
    import numpy as np
    samples=validate_source(samples)
    # Keep floating point synthesis until the final PCM master.
    _run(["-v","error","-y","-f","f32le","-ar",SOURCE_RATE,"-ac",1,"-i","pipe:0",
          "-c:a","pcm_f32le",path],input=samples.astype("<f4").tobytes())

def stats(path, af="anull"):
    from audio_quality import parse
    result=_run(["-nostats","-i",path,"-vn","-af",
                 f"{af},loudnorm=I=-16:TP=-2:LRA=7:print_format=json","-f","null","-"],
                capture_output=True,text=True)
    return parse(result.stderr)

def master(source, dest, *, expected_samples=None, rate=SOURCE_RATE):
    """Measure first, apply one constant gain. Never stretch speech to fit.

    The filter and high-quality resampler preserve timing; force the exact
    intended sample count after the conversion, with at most rounding padding.
    """
    source,dest=Path(source),Path(dest)
    measured=stats(source,FILTER)
    gain=min(TARGET_LUFS-measured["integrated_lufs"],PEAK_CEILING-measured["true_peak_dbtp"])
    if not math.isfinite(gain) or abs(gain)>35:
        raise ValueError("Unsafe narration mastering gain")
    if expected_samples is None:
        with wave.open(str(source)) as w:
            expected_samples=round(w.getnframes()*EXPORT_RATE/w.getframerate())
    chain=f"{FILTER},volume={gain:.8f}dB,apad=whole_len={expected_samples},atrim=end_sample={expected_samples}"
    _run(["-v","error","-y","-i",source,"-af",chain,"-ar",EXPORT_RATE,"-ac",1,
          "-c:a","pcm_s16le",dest])
    with wave.open(str(dest)) as w:
        if (w.getframerate(),w.getnchannels(),w.getsampwidth(),w.getnframes())!=(EXPORT_RATE,1,2,expected_samples):
            raise ValueError("Mastered voice clock changed")
    result=stats(dest)
    from audio_quality import require_clean
    require_clean(result)
    return dict(policy=POLICY,source_rate=rate,delivery_rate=EXPORT_RATE,
                source_samples=expected_samples//2 if rate==SOURCE_RATE else expected_samples,
                output_samples=expected_samples,gain_db=round(gain,3),input=measured,output=result)

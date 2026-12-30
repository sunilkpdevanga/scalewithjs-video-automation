"""Loss-minimizing speech mastering. No pitch change, dynamic loudness
normalization, noise suppression or speech-band EQ on the production voice.
A latency-compensated look-ahead limiter protects only exceptional peaks.

Kokoro synthesizes at 24 kHz; the delivery master uses exact-duration 48 kHz
PCM and a single high-quality AAC encode. Upsampling adds no source detail.
"""
import json
import math
import subprocess
from pathlib import Path
import wave

# Match the camera-rattle Short, including its US English pronunciation.
VOICE_ID = "am_michael"
VOICE_SPEED = 1.01
VOICE_LANGUAGE = "a"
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
    """Measure first; use static gain and protect exceptional peaks only.

    Preserve the speech sample clock and remeasure the actual PCM. A bounded
    second pass can recover small loudness differences introduced by limiting.
    """
    source,dest=Path(source),Path(dest)
    measured=stats(source,FILTER)
    gain=TARGET_LUFS-measured["integrated_lufs"]
    if not math.isfinite(gain) or abs(gain)>35:
        raise ValueError("Unsafe narration mastering gain")
    if expected_samples is None:
        with wave.open(str(source)) as w:
            expected_samples=round(w.getnframes()*EXPORT_RATE/w.getframerate())
    from audio_quality import require_clean
    attempts=[]
    diagnostic=dest.with_name(dest.stem+"-master-attempt.json")
    for attempt in range(2):
        limited=gain+measured["true_peak_dbtp"]>PEAK_CEILING
        if limited:
            # Two-times delivery-band oversampling protects intersample peaks.
            # Disable auto gain, compensate look-ahead delay, retain headroom.
            chain=(f"highpass=f=45,aresample=96000:resampler=soxr:precision=28,"
                   f"volume={gain:.8f}dB,alimiter=limit=0.68:attack=5:release=80:level=false:latency=true,{RESAMPLE}")
        else:
            chain=f"{FILTER},volume={gain:.8f}dB"
        chain+=f",apad=whole_len={expected_samples},atrim=end_sample={expected_samples}"
        _run(["-v","error","-y","-i",source,"-af",chain,"-ar",EXPORT_RATE,"-ac",1,
              "-c:a","pcm_s16le",dest])
        with wave.open(str(dest)) as w:
            if (w.getframerate(),w.getnchannels(),w.getsampwidth(),w.getnframes())!=(EXPORT_RATE,1,2,expected_samples):
                raise ValueError("Mastered voice clock changed")
        result=stats(dest)
        attempts.append(dict(gain_db=round(gain,3),peak_limiter=limited,output=result))
        report=dict(policy=POLICY,source_rate=rate,delivery_rate=EXPORT_RATE,
                    source_samples=round(expected_samples*rate/EXPORT_RATE),
                    output_samples=expected_samples,gain_db=round(gain,3),
                    peak_limiter=limited,input=measured,output=result,attempts=attempts)
        diagnostic.write_text(json.dumps(report,indent=2))
        print("Voice mastering:",json.dumps(report),flush=True)
        try:
            require_clean(result)
            return report
        except ValueError:
            if attempt or result["integrated_lufs"]>=-21:raise
            gain=min(35,gain+min(9,TARGET_LUFS-result["integrated_lufs"]))
    raise RuntimeError("Unreachable voice mastering state")


def check_narration_pauses(media, end):
    """Apply the same narration-only gate before Blender and after AAC encoding."""
    log = subprocess.run([
        'ffmpeg', '-v', 'info', '-i', media, '-vn',
        '-af', f'atrim=end={end},silencedetect=n=-43dB:d=0.65', '-f', 'null', '-'],
        capture_output=True, text=True, check=True).stderr
    for line in log.splitlines():
        if 'silence_start:' in line:
            start = line.split('silence_start:', 1)[1].strip()
            raise ValueError(f'Narration has an extended quiet section at {start}s')

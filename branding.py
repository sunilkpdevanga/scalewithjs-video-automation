"""Burn the channel signature after concatenating the closing card."""
import subprocess

# Inside the portrait safe area above captions, clear of the right-hand controls.
SIGNATURE = (
    "drawbox=x=64:y=1296:w=324:h=64:color=0x071527@0.89:t=fill,"
    "drawbox=x=64:y=1296:w=8:h=64:color=0x44EADC:t=fill,"
    "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
    "text='@ScaleWithJS':fontsize=36:fontcolor=white:x=88:y=1328-text_h/2"
)


def verify_signature(video):
    # Decode the small signature region of every frame, including the last card.
    cmd = ["ffmpeg","-v","error","-xerror","-i",str(video),"-an","-vf",
           "crop=324:64:64:1296,format=gray","-pix_fmt","gray","-f","rawvideo","-"]
    frames = 0
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        while True:
            data=proc.stdout.read(324*64)
            if not data:
                break
            stripe=data[4::324]
            dark=data[15::324]
            if (len(data)!=324*64 or min(stripe[4:-4])<120 or max(dark[4:-4])>85
                    or sum(v>190 for v in data[::4]) < 220):
                proc.stdout.close()
                raise ValueError(f"Missing channel signature at frame {frames}")
            frames+=1
        if proc.wait() or not frames:
            raise ValueError("Failed to decode branded master")
    return frames

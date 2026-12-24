"""Build a camera-cut stream from story-specific Blender plates."""
import math
from pathlib import Path
import subprocess


def render_world_clip(out, events, fps=24):
    plates = (out / "world-plates").resolve()
    plates.mkdir(exist_ok=True)
    scene_script = Path(__file__).with_name("real_world_scene.py").resolve()
    shots = [event for event in events if event["shot"] == "real_world"]
    images = {}
    for event in shots:
        prop = event["prop"]
        if prop not in images:
            path = plates / f"plate-{len(images)}.png"
            subprocess.run(["blender", "-b", "-t", "2", "--python-exit-code", "1",
                            "--python", scene_script, "--", prop, "900", path], check=True)
            images[prop] = path
    names = []
    for index, event in enumerate(shots):
        frames = math.ceil(event["end"]*fps) - math.ceil(event["start"]*fps)
        if frames <= 0:
            continue
        name = f"shot-{index:03}.mp4"
        names.append(name)
        zoom = f"1.02+.10*on/{max(1,frames-1)}" if index % 2 == 0 else f"1.14-.08*on/{max(1,frames-1)}"
        filter_graph = (
            f"hqdn3d=1.5:1.5:0:0,scale=1800:3200,zoompan=z='{zoom}':"
            f"x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s=1080x1920:fps={fps}"
        )
        subprocess.run(["ffmpeg","-y","-v","error","-filter_threads","2","-i",images[event["prop"]],
                        "-vf",filter_graph,"-frames:v",str(frames),"-an","-c:v","libx264",
                        "-preset","ultrafast","-crf","15","-pix_fmt","yuv420p","-threads","2",
                        plates / name], check=True)
    index = plates / "concat.txt"
    index.write_text("".join(f"file '{name}'\n" for name in names))
    subprocess.run(["ffmpeg","-y","-v","error","-f","concat","-safe","1","-i",index,
                    "-c","copy",out/"real-world.mp4"], check=True)

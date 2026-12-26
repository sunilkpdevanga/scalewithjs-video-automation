"""Transfer the trusted Ubuntu FFmpeg runtime between jobs in the same run.

No Ubuntu package mirror is contacted by assembly or publication. The
preparation runner already installs the tools for narration and preflight.
Use explicit, hashed regular files and command-local library paths so Python,
Torch and Blender do not inherit the FFmpeg runtime's shared libraries.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess
import tempfile

TOOLS = ("ffmpeg", "ffprobe")
CORE = {"libc.so.6", "libm.so.6", "libpthread.so.0", "libdl.so.2", "librt.so.1",
        "libresolv.so.2", "libutil.so.1", "libanl.so.1", "libBrokenLocale.so.1"}
FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
MAX_BYTES = 550_000_000
MAX_FILES = 400


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def abi():
    return [platform.system(), platform.machine(), *platform.libc_ver()]


def libraries(output):
    result = {}
    for line in output.splitlines():
        if "=> not found" in line:
            raise ValueError("Unresolved FFmpeg dependency: " + line.strip())
        match = re.match(r"\s*(\S+)\s+=>\s+(/\S+)\s+\(", line)
        if not match:
            continue  # kernel vDSO and host glibc dynamic loader
        name, path = match.groups()
        if not re.fullmatch(r"[A-Za-z0-9_.+-]+", name):
            raise ValueError("Unsafe shared library name")
        if name not in CORE and not name.startswith("ld-linux"):
            result[name] = Path(path)
    return result


def copy_runtime_file(source, target):
    if not source.is_file():
        raise ValueError("Missing runtime source: " + str(source))
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if digest(source) != digest(target):
            raise ValueError("Conflicting runtime dependency: " + target.name)
        return
    shutil.copyfile(source, target)


def build(root):
    root.mkdir(exist_ok=False, parents=True)
    for tool in TOOLS:
        resolved = shutil.which(tool)
        if not resolved:
            raise ValueError("Missing installed " + tool)
        source = Path(resolved).resolve(strict=True)
        deps = libraries(subprocess.check_output(["ldd", str(source)], text=True, timeout=20))
        copy_runtime_file(source, root / "bin" / tool)
        for name, dep in deps.items():
            copy_runtime_file(dep, root / "lib" / name)
    files = {p.relative_to(root).as_posix(): {"sha256": digest(p), "bytes": p.stat().st_size}
             for p in sorted(root.rglob("*")) if p.is_file()}
    manifest = {"version": 1, "abi": abi(), "files": files}
    path = root / "manifest.json"
    path.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    expected = digest(path)
    validate(root, expected)
    print(f"Packaged {len(files)} verified FFmpeg runtime files ({sum(x['bytes'] for x in files.values()) / 1e6:.1f} MB uncompressed).", flush=True)
    return expected


def validate(root, expected):
    path = root / "manifest.json"
    if not re.fullmatch(r"[a-f0-9]{64}", expected) or path.is_symlink() or not path.is_file() or path.stat().st_size > 200_000 or digest(path) != expected:
        raise ValueError("FFmpeg runtime manifest digest mismatch")
    manifest = json.loads(path.read_text())
    files = manifest["files"]
    if manifest["version"] != 1 or manifest["abi"] != abi() or not 2 <= len(files) <= MAX_FILES:
        raise ValueError("Incompatible FFmpeg runtime")
    if not set(f"bin/{name}" for name in TOOLS) <= files.keys():
        raise ValueError("Missing FFmpeg or FFprobe")
    for key in files:
        if key not in {"bin/ffmpeg", "bin/ffprobe"} and not re.fullmatch(r"lib/[A-Za-z0-9_.+-]+", key):
            raise ValueError("Unexpected FFmpeg runtime member")
    members = list(root.rglob("*"))
    if any(p.is_symlink() or not (p.is_file() or p.is_dir()) for p in members):
        raise ValueError("Unexpected symlink or special FFmpeg runtime member")
    actual = {p.relative_to(root).as_posix() for p in members if p.is_file()}
    if actual != set(files) | {"manifest.json"}:
        raise ValueError("FFmpeg runtime inventory differs")
    total = 0
    for name, item in files.items():
        p = root / name
        size = p.stat().st_size
        total += size
        if total > MAX_BYTES or size != item["bytes"] or digest(p) != item["sha256"]:
            raise ValueError("FFmpeg runtime member size or digest mismatch: " + name)
    return manifest


def smoke(shims):
    """Encode and probe actual H.264/AAC media with ASS and drawtext enabled."""
    if not FONT.is_file():
        raise ValueError("Runner missing required DejaVu Sans font")
    with tempfile.TemporaryDirectory(prefix="ffmpeg-smoke-") as tmp:
        folder=Path(tmp)
        # ASS parsing/filtering is required by the production subtitle path.
        (folder/"captions.ass").write_text(
            "[Script Info]\nScriptType: v4.00+\nPlayResX: 128\nPlayResY: 128\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Default,DejaVu Sans,12,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,1,0,2,4,4,4,1\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
            "Dialogue: 0,0:00:00.00,0:00:00.30,Default,,0,0,0,,Smoke\n")
        ffmpeg=str(shims/"ffmpeg")
        ffprobe=str(shims/"ffprobe")
        subprocess.run([ffmpeg,"-nostdin","-v","error","-y","-f","lavfi","-i","color=c=black:s=128x128:r=24",
                        "-f","lavfi","-i","anullsrc=r=48000:cl=mono","-t","0.3",
                        "-vf",f"ass=captions.ass,drawtext=fontfile={FONT}:text=ScaleWithJS:fontsize=12",
                        "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-threads","2","sample.mp4"],
                       cwd=folder,check=True,timeout=30)
        report=json.loads(subprocess.check_output([ffprobe,"-v","error","-show_streams","-of","json",str(folder/"sample.mp4")],timeout=20))
        if {x["codec_name"] for x in report["streams"]}!={"h264","aac"}:
            raise ValueError("Unexpected FFmpeg smoke test streams")
        subprocess.run([ffmpeg,"-v","error","-xerror","-i",str(folder/"sample.mp4"),"-f","null","-"],check=True,timeout=20)
    print("FFmpeg runtime smoke passed: H.264, AAC, ASS, drawtext and FFprobe.",flush=True)


def activate(root, expected, *, check_media=True):
    root=root.resolve(strict=True)
    validate(root,expected)
    shims=root.with_name(root.name+"-commands")
    shims.mkdir(exist_ok=True)
    for tool in TOOLS:
        binary=root/"bin"/tool
        binary.chmod(0o755)  # Actions artifact downloads preserve bytes, not mode.
        wrapper=shims/tool
        wrapper.write_text("#!/bin/sh\nexport LD_LIBRARY_PATH="+shlex.quote(str(root/"lib"))+"\nexec "+shlex.quote(str(binary))+' "$@"\n')
        wrapper.chmod(0o755)
    if check_media:
        smoke(shims)
    return shims


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("operation",choices=["build","activate"])
    parser.add_argument("root",type=Path)
    args=parser.parse_args()
    if args.operation=="build":
        expected=build(args.root)
        # Prove the isolated runtime works before publishing its artifact.
        activate(args.root,expected)
        if output:=os.getenv("GITHUB_OUTPUT"):
            with open(output,"a") as f:print("sha256="+expected,file=f)
    else:
        shims=activate(args.root,os.environ["MEDIA_RUNTIME_SHA256"])
        with open(os.environ["GITHUB_PATH"],"a") as f:print(shims,file=f)


if __name__=="__main__":
    main()

"""Run-local, lossless native CPU frame recovery.

Only a frame saved by a successful Blender render and committed with its
SHA-256 is reusable. The ledger is bound to the complete track/settings
and is never accepted from a different run or used as semantic evidence.
"""
import hashlib
import json
from pathlib import Path
import re
import signal
import struct
import subprocess
import time

LEDGER = "native-checkpoint.json"
MAX_ATTEMPTS = 2
MIN_RETRY_SECONDS = 60
CRASHES = {int(signal.SIGABRT), int(signal.SIGBUS), int(signal.SIGSEGV)}


def track_identity(track):
    return hashlib.sha256(json.dumps(track,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def png_digest(path,size):
    """Check Blender's completed PNG container/dimensions and hash all bytes.

    The final assembly still independently verifies and decodes the PNG.
    No Pillow dependency is introduced into Blender's Python.
    """
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or unsafe checkpoint PNG")
    with path.open("rb") as stream:
        header=stream.read(24)
        if (len(header)!=24 or header[:16]!=b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                or struct.unpack(">II",header[16:])!=tuple(size)):
            raise ValueError("Checkpoint PNG dimensions or header changed")
        stream.seek(-12,2)
        if stream.read()!=b"\x00\x00\x00\x00IEND\xaeB`\x82":
            raise ValueError("Incomplete checkpoint PNG")
        stream.seek(0)
        return hashlib.file_digest(stream,"sha256").hexdigest()


class FrameCheckpoint:
    def __init__(self,track):
        native=track["native_render"]
        if native.get("checkpoint") is not True:
            raise ValueError("Checkpoint requires explicit native partition")
        self.directory=Path(native["directory"])
        self.path=self.directory/LEDGER
        self.identity=track_identity(track)
        indices=native["sample_indices"]
        if (not indices or any(type(i) is not int or i<0 for i in indices)
                or len(set(indices))!=len(indices)):
            raise ValueError("Invalid checkpoint frame assignment")
        self.expected=set(indices)
        self.size=(native["width"],native["height"])
        self.data=dict(version=1,track_sha256=self.identity,attempts=0,reused_frames=0,frames={})
        if self.path.exists():
            saved=json.loads(self.path.read_text())
            if (not isinstance(saved,dict) or saved.get("version")!=1
                    or saved.get("track_sha256")!=self.identity
                    or type(saved.get("attempts")) is not int or not 1<=saved["attempts"]<=MAX_ATTEMPTS
                    or type(saved.get("reused_frames")) is not int or not 0<=saved["reused_frames"]<=len(self.expected)
                    or not isinstance(saved.get("frames"),dict)):
                raise ValueError("Checkpoint ledger is inconsistent with the native track")
            for index,sha in saved["frames"].items():
                if (not re.fullmatch(r"0|[1-9][0-9]*",index) or int(index) not in self.expected
                        or not isinstance(sha,str) or not re.fullmatch(r"[a-f0-9]{64}",sha)):
                    raise ValueError("Checkpoint contains an unassigned or invalid frame")
            self.data=saved

    def frame_path(self,index):
        return self.directory/f"frame-{index:06d}.png"

    def save(self):
        temp=self.directory/(LEDGER+".tmp")
        temp.write_text(json.dumps(self.data,sort_keys=True,separators=(",",":")))
        temp.replace(self.path)

    def start(self):
        if self.data["attempts"]>=MAX_ATTEMPTS:
            raise ValueError("Native checkpoint retry exhausted")
        valid=set()
        # Uncommitted images, truncated files and changed dimensions never
        # count as completed. Only assigned filenames may be removed.
        for index in sorted(self.expected):
            path=self.frame_path(index)
            recorded=self.data["frames"].get(str(index))
            try:
                match=bool(recorded and png_digest(path,self.size)==recorded)
            except (OSError,ValueError):
                match=False
            if match:
                valid.add(index)
            else:
                self.data["frames"].pop(str(index),None)
                if path.exists() or path.is_symlink():
                    path.unlink()
        self.data["attempts"]+=1
        self.data["reused_frames"]+=len(valid)
        self.save()
        print(f"Native checkpoint attempt {self.data['attempts']}/{MAX_ATTEMPTS}: "
              f"{len(valid)} verified frames reused, {len(self.expected)-len(valid)} to render",flush=True)
        return valid

    def commit(self,index):
        if index not in self.expected or str(index) in self.data["frames"]:
            raise ValueError("Unexpected checkpoint frame completion")
        self.data["frames"][str(index)]=png_digest(self.frame_path(index),self.size)
        self.save()

    def complete(self):
        if set(map(int,self.data["frames"]))!=self.expected:
            raise ValueError("Native checkpoint is incomplete")
        return dict(attempts=self.data["attempts"],reused_frames=self.data["reused_frames"],
                    native_frames=len(self.expected))


def run_native_group(command,deadline,*,run=subprocess.run,clock=time.monotonic):
    """Retry exactly one process crash, never an audit or a timed-out run."""
    for attempt in range(MAX_ATTEMPTS):
        left=None if deadline is None else deadline-clock()
        if left is not None and left<=0:
            raise TimeoutError("Native render deadline exhausted")
        try:
            run(command,check=True,timeout=left)
            return attempt+1
        except subprocess.CalledProcessError as error:
            crash=any(error.returncode in (-sig,128+sig) for sig in CRASHES)
            if (not crash or attempt+1==MAX_ATTEMPTS
                    or deadline is not None and deadline-clock()<MIN_RETRY_SECONDS):
                raise
            print(f"::warning::Blender crashed (exit {error.returncode}); "
                  "retrying once with verified native frame checkpoints",flush=True)

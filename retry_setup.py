"""Limited, observable retries for idempotent dependency/setup downloads.

Never use this helper to retry an upload, semantic audit, or publication. For
Ubuntu, download packages into the same apt cache before installing once.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import math
import subprocess
import sys
import time

MAX_ATTEMPTS = 3
KILL_GRACE = 5
NON_RETRYABLE = {126, 127, 130, 143}


def run_once(command, seconds, label, *, privileged=False):
    # GNU timeout sends TERM and then KILL to the command's process group.
    # For sudo apt downloads, timeout itself runs as root so it can stop the
    # download and its root-owned children before another attempt begins.
    prefix = ["sudo", "-n"] if privileged else []
    argv = [*prefix, "timeout", "--kill-after=5s", f"{seconds:.3f}s", *command]
    started = time.monotonic()
    try:
        child = subprocess.Popen(argv)
    except FileNotFoundError:
        return 127
    try:
        while True:
            try:
                status = child.wait(timeout=30)
                return status if status >= 0 else 128-status
            except subprocess.TimeoutExpired:
                print(f"[retry] {label}: still running ({time.monotonic()-started:.0f}s)", flush=True)
    except BaseException:
        child.terminate()
        try:
            child.wait(timeout=KILL_GRACE+2)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        raise


def retry(command, *, label, attempts=MAX_ATTEMPTS, attempt_seconds=180, total_seconds=480,
          privileged=False, execute=run_once, clock=time.monotonic, sleep=time.sleep):
    if not command or not 1 <= attempts <= MAX_ATTEMPTS or not (
            math.isfinite(attempt_seconds) and math.isfinite(total_seconds)
            and attempt_seconds > 0 and total_seconds > KILL_GRACE):
        raise ValueError("Invalid setup retry configuration")
    end = clock()+total_seconds
    last = 124
    for index in range(1, attempts+1):
        # Reserve termination grace so an exhausted attempt cannot exceed the
        # total retry window. Backoff is included in the same total budget.
        window = min(attempt_seconds, end-clock()-KILL_GRACE)
        if window <= 0:
            print(f"::error::{label}: retry time budget exhausted", flush=True)
            return 124
        print(f"[retry] {label}: attempt {index}/{attempts}, timeout {window:.0f}s", flush=True)
        status = execute(command, window, label, privileged=privileged)
        if status == 0:
            print(f"[retry] {label}: succeeded on attempt {index}/{attempts}", flush=True)
            return 0
        last = status
        if status in NON_RETRYABLE:
            print(f"::error::{label}: non-retryable exit {status}", flush=True)
            return status
        if index == attempts:
            break
        delay = 4 * 2**(index-1)
        if end-clock() <= delay+KILL_GRACE:
            print(f"::error::{label}: retry time budget exhausted after exit {status}", flush=True)
            return 124
        print(f"::warning::{label}: attempt {index}/{attempts} failed (exit {status}); retrying in {delay}s", flush=True)
        sleep(delay)
    print(f"::error::{label}: all {attempts} attempts exhausted (last exit {last})", flush=True)
    return last


APT = ["apt-get", "-o", "Acquire::Retries=1", "-o", "Acquire::http::Timeout=30",
       "-o", "Acquire::https::Timeout=30", "-o", "DPkg::Lock::Timeout=30"]


def archive_digest(directory):
    digest=hashlib.sha256()
    archives=sorted(directory.glob("*.deb"))
    if not archives:return ""
    for archive in archives:
        if archive.is_symlink() or not archive.is_file():
            raise ValueError("Invalid package archive")
        digest.update(archive.name.encode()+b"\0")
        with archive.open("rb") as f:
            digest.update(hashlib.file_digest(f,"sha256").digest())
    return digest.hexdigest()


def package_cache(root,expected):
    """Only reuse packages bound to this preparation job. APT still
    resolves the named packages using the current signed Ubuntu indexes."""
    if root.is_symlink() or not root.is_dir() or not expected or archive_digest(root)!=expected:
        raise ValueError("Worker package cache missing or corrupted")
    return ["-o","Dir::Cache::archives="+str(root.resolve())]


def apt_install(packages, total_seconds, *, clock=time.monotonic, call_retry=retry, install=subprocess.run):
    if not packages or not math.isfinite(total_seconds) or total_seconds <= 60:
        raise ValueError("Invalid Ubuntu package retry budget")
    export=os.getenv("RENDER_PACKAGE_EXPORT")
    cached=os.getenv("RENDER_PACKAGE_CACHE")
    options=[]
    if export:
        # An isolated cache prevents unrelated runner packages entering the bundle.
        root=Path(export)
        root.mkdir()
        options=["-o","Dir::Cache::archives="+str(root.resolve())]
    elif cached:
        options=package_cache(Path(cached),os.getenv("RENDER_PACKAGE_SHA"))
        print("[setup] Verified package cache from render preparation",flush=True)
    end = clock()+total_seconds
    # Refresh signed indexes, then retry only the network phase. apt retains
    # already downloaded archives and partial downloads between attempts.
    status = call_retry([*APT, "update", "-qq"], label="Ubuntu package indexes",
                        attempt_seconds=70, total_seconds=min(180,total_seconds/3), privileged=True)
    if status:
        return status
    remaining = end-clock()
    if remaining <= KILL_GRACE:
        return 124
    status = call_retry([*APT, *options, "install", "-y", "--no-install-recommends", "--download-only", *packages],
                        label="Ubuntu package downloads", attempt_seconds=240,
                        total_seconds=remaining, privileged=True)
    if status:
        return status
    if export:
        # Capture before dpkg or a runner cleanup hook removes archives.
        dest=Path(os.environ["RUNNER_TEMP"])/"native-debs"
        dest.mkdir()
        for archive in root.glob("*.deb"):
            shutil.copyfile(archive,dest/archive.name)
    # Do not terminate dpkg mid-configuration or blindly replay installation.
    # No network is needed in this phase; the job-level deadline still applies.
    print("[retry] Ubuntu downloads complete; installing cached packages offline once", flush=True)
    completed = install(["sudo", "-n", *APT, *options, "install", "-y", "--no-install-recommends",
                         "--no-download", *packages], check=False)
    return completed.returncode


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    run = sub.add_parser("run")
    run.add_argument("--label", required=True)
    run.add_argument("--attempt-seconds", type=float, default=180)
    run.add_argument("--total-seconds", type=float, default=480)
    run.add_argument("--attempts", type=int, default=MAX_ATTEMPTS)
    run.add_argument("command", nargs=argparse.REMAINDER)
    apt = sub.add_parser("apt")
    apt.add_argument("--total-seconds", type=float, default=720)
    apt.add_argument("packages", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if args.mode == "apt":
        packages = args.packages[1:] if args.packages[:1] == ["--"] else args.packages
        return apt_install(packages,args.total_seconds)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    return retry(command,label=args.label,attempts=args.attempts,
                 attempt_seconds=args.attempt_seconds,total_seconds=args.total_seconds)


if __name__ == "__main__":
    sys.exit(main())

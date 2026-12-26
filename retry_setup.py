"""Limited, observable retries for idempotent dependency/setup downloads.

Never use this helper to retry an upload, semantic audit, or publication. For
Ubuntu, download packages into the same apt cache before installing once.
"""
import argparse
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


def apt_install(packages, total_seconds, *, clock=time.monotonic, call_retry=retry, install=subprocess.run):
    if not packages or not math.isfinite(total_seconds) or total_seconds <= 60:
        raise ValueError("Invalid Ubuntu package retry budget")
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
    status = call_retry([*APT, "install", "-y", "--no-install-recommends", "--download-only", *packages],
                        label="Ubuntu package downloads", attempt_seconds=240,
                        total_seconds=remaining, privileged=True)
    if status:
        return status
    # Do not terminate dpkg mid-configuration or blindly replay installation.
    # No network is needed in this phase; the job-level deadline still applies.
    print("[retry] Ubuntu downloads complete; installing cached packages offline once", flush=True)
    completed = install(["sudo", "-n", *APT, "install", "-y", "--no-install-recommends",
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

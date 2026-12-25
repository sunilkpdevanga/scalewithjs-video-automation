"""Stream child output and report elapsed time without changing exit status."""
import subprocess
import sys
import time

def main(args):
    if not args:
        raise SystemExit("Expected Python script and arguments")
    label=args[0]
    start=time.monotonic()
    print(f"[progress] {label}: started",flush=True)
    with subprocess.Popen([sys.executable,"-u",*args]) as child:
        while True:
            try:
                status=child.wait(timeout=30)
                break
            except subprocess.TimeoutExpired:
                print(f"[progress] {label}: still running; elapsed {time.monotonic()-start:.0f}s",flush=True)
    print(f"[progress] {label}: finished; elapsed {time.monotonic()-start:.1f}s; exit {status}",flush=True)
    return status if status>=0 else 128-status

if __name__=="__main__":
    sys.exit(main(sys.argv[1:]))

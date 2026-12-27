"""Bound CPU work by the actual runner allocation, not repository visibility."""
import os
from pathlib import Path


def available_cores():
    try:
        cores=len(os.sched_getaffinity(0))
    except (AttributeError,OSError):
        cores=os.cpu_count() or 1
    # A container can expose more CPUs than its cgroup quota allows.
    try:
        quota,period=Path("/sys/fs/cgroup/cpu.max").read_text().split()
        if quota!="max":
            cores=min(cores,max(1,int(quota)//int(period)))
    except (OSError,ValueError,ZeroDivisionError):
        pass
    return max(1,cores)


def cpu_threads():
    """Standard hosted Linux: up to four CPUs; local diagnostics stay bounded."""
    return min(available_cores(),4 if os.environ.get("GITHUB_ACTIONS")=="true" else 2)


def pipeline_threads():
    """Decoder and encoder run concurrently; don't allocate four to both."""
    cores=cpu_threads()
    return max(1,cores//2),max(1,cores-cores//2)


def github_environment():
    threads=cpu_threads()
    return {name:str(threads) for name in (
        "OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS","NUMEXPR_NUM_THREADS")}


if __name__=="__main__":
    for name,value in github_environment().items():
        print(f"{name}={value}")

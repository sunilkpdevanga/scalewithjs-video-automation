# Optional self-hosted neural video for ScaleWithJS

> **Superseded for this deployment:** All repository workflows now use standard GitHub-hosted CPU execution. See [GitHub-hosted video](github-hosted-video.md). The following notes are retained only for a separate, optional GPU deployment.

This is a new **hybrid** visual backend, not a rebranding of the Blender-only
renderer. It generates original cinematic B-roll from timed narration using
the open-weight [Wan2.2 TI2V-5B model and official CLI](https://github.com/Wan-Video/Wan2.2).
It retains the native world graph for precision technical action shots and
state changes. The commercial-quality target requires human review; the model
does not guarantee that every frame faithfully depicts the narrated facts.

## Why two renderers?

* The generative model can synthesize textured, photorealistic environments,
  controlled camera motion and detailed objects without a fixed Blender mesh.
* Neural video does not guarantee exact word-level action times, UI appearance,
  factual correctness or persistent physical state. Numerical/precise UI
  scenes, narrated action onsets and their settling intervals remain Blender.
* A subsequent consecutive B-roll shot of the same subject can receive the
  last frame of the previous approved-for-encoding clip as an image reference.
  This helps continuity, but is not a guarantee; no reference crosses an
  intervening deterministic action. Independent B-roll is visibly labeled
  AI-generated illustration, never presented as footage of the actual event.
* All clips are silent, cropped to the portrait master, trimmed to the exact
  frame count and synchronized to Kokoro speech. No external video API or
  generated soundtrack is used.

## Install on your GPU machine (not the GitHub-hosted CPU runner)

Wan's official README describes **24 GB GPU VRAM** for TI2V-5B with CPU
text encoding and model offload; larger GPUs are useful. The model generates
704×1280 portrait clips at 24 fps. They are physically cropped/upscaled into
the 1080×1920 delivery canvas, not claimed to be native Full HD neural video.
The Blender premium profile separately renders native Full HD.

Use the official Wan2.2 setup instructions and model weights. On a Linux
NVIDIA machine with a functioning CUDA installation (choose a supported
Python/CUDA/PyTorch combination from the upstream README):

```bash
git clone https://github.com/Wan-Video/Wan2.2.git ~/Wan2.2
cd ~/Wan2.2
# Create and activate a dedicated environment using the upstream requirements.
python -m pip install -r requirements.txt
python -m pip install huggingface_hub
hf download Wan-AI/Wan2.2-TI2V-5B --local-dir "$HOME/models/Wan2.2-TI2V-5B"
```

In production pin and review the upstream checkout revision; follow upstream
CUDA/attention requirements before installing. The checkpoint, Wan checkout,
GPU dependency environment, Blender, FFmpeg, and ScaleWithJS narration/CLIP
dependencies must exist locally. The integrated generator does not download
models, call a paid API or silently fall back to generic animation. It
checks CUDA and the local checkpoint, logs code revision and checkpoint
configuration/layout fingerprints, and caches results per request.

From the ScaleWithJS repository:

```bash
export SCALEWORLD_WAN_REPO="$HOME/Wan2.2"
export SCALEWORLD_WAN_CHECKPOINT="$HOME/models/Wan2.2-TI2V-5B"
# Set this to the interpreter in the dedicated Wan environment if different.
export SCALEWORLD_WAN_PYTHON="/path/to/wan-venv/bin/python"
export SCALEWORLD_AI_MAX_SECONDS=20
export SCALEWORLD_AI_MAX_JOBS=8
export SCALEWORLD_RENDER_PROFILE=premium
export SCALEWORLD_CYCLES_DEVICE=GPU
export SCALEWORLD_CYCLES_DENOISE=1

python premium_preview.py --out private-preview
```

The preview uses original technology narration, generates appropriate
B-roll, renders action shots in Blender, applies word-timed captions, and
checks the actual video with CLIP. To supply your own tech narration, add
`--script /path/to/script.txt --subject "server rack"`. The subject is a
fallback hint, not a fixed image for the whole narration.

For a no-GPU/no-TTS routing check:
`python premium_preview.py --out plan-preview --plan-only`. This uses a
synthetic clock and does **not** generate a video.

For the normal automated pipeline, explicitly choose
`python director.py --topic candidate.json --out hybrid-output --visual-backend hybrid`.
Do not enable unattended hybrid publishing before validating your GPU runtime,
actual visual quality, integrity and semantic review behavior. Scheduled
publication continues to use the previous native renderer by default.

## GitHub Actions

Register the GPU machine as a **self-hosted** Linux Actions runner with label
`scale-gpu` (or supply your configured label), install the dependencies, and
configure repository variables `SCALEWORLD_WAN_REPO`,
`SCALEWORLD_WAN_CHECKPOINT` and optionally `SCALEWORLD_WAN_PYTHON`. These
are local paths on the runner, not cloud API secrets.

The previous GPU workflow has been replaced by the private GitHub-hosted CPU preview. A separate GPU deployment would need a separately configured workflow.
It never publishes videos and retains a private downloadable preview and
generation manifest. GPU generation seconds/jobs are explicitly bounded.
A failure, GPU OOM, missing model, unusable output or failed semantic check
blocks success instead of masquerading as a successful premium result.

The previous GPU regression workflow has likewise been replaced. In an optional GPU environment, the CLI full regression can use `--visual-backend hybrid --ai`. This executes full narrated scripts in shards
and requires actual generated-video and Blender frame evidence; failed or
incomplete cases do not pass. The preview and 100-script run may require
substantial GPU compute, disk, and time; no per-clip paid API fee does not
mean computation is free. The 100-script GPU run is not yet certified.

## Verification in the development workspace

Offline tests verify deterministic routing for all 100 distinct generated
scripts, preservation of native action onset/settle intervals, GPU workload
limits, exact frame counts, silent output, consecutive-shot reference
extraction, cache reuse, content hashes and provenance. A local integration
test combined actual low-resolution Blender frames with a test-pattern
stand-in for the video model, and encoded the combined stream with FFmpeg.
**No real Wan inference or CLIP/Kokoro model run was performed in the CPU-only
development workspace.** The self-hosted GPU workflow is required for a real
cinematic-quality preview and full certification.

# ScaleWithJS on standard GitHub-hosted Actions (no GPU machine)

All three repository workflows now use `ubuntu-24.04` standard GitHub-hosted
runners. No self-hosted runner, WAN checkpoint, CUDA installation, paid
video-generation API, or local computer is required. Background processing
starts Qwen 2.5 3B locally via Ollama, uses Kokoro for aligned speech, Blender
for procedural technology scenes, and CLIP to compare actual rendered frames
against narration. The optional Wan integration remains in the code for a
different deployment, but none of these workflows selects it.

## Private preview (first run)

Open Actions → **Private GitHub-hosted cinematic preview** → Run workflow.
The existing filename `.github/workflows/premium-gpu-preview.yml` is retained
so earlier links still work. Leave narration blank for the sample or enter
your own technology narration and subject. The workflow installs all
dependencies on the CPU runner and creates a private video artifact with the
storyboard, captions, render evidence and semantic review. It never publishes
to YouTube and uses no channel credentials.

## CPU cinematic profile

`SCALEWORLD_RENDER_PROFILE=hosted` uses Blender native 540×960 rendering by
default (EEVEE; 4 samples), with an encoded 1080×1920 master. Original scene
assets have richer equipment details, an animated packet trajectory,
persistent entity state and camera composition (wide, close, tracking).
The graph is posed at every output frame. To bound CPU cost, actual image
rendering is performed at every frame during scripted action intervals,
before/after state changes, and on shot boundaries. In quiet motion only,
every other frame is rendered and the single intermediate image is blended
from its two native neighbors. No interpolation crosses a camera cut, spoken
action onset/settling interval, or the object's first visible frame. Other
scene types remain fully rendered. Native sample/expansion reports distinguish
actual Blender frames from derived delivery frames.

This is deliberately not native 1080×1920 at 24 FPS for every frame, nor
commercial neural text-to-video. Standard GitHub-hosted Linux runners have
limited CPU/RAM, so the Wan2.2 GPU model cannot realistically run there at
production quality. GitHub offers separately configured larger GPU runners
for eligible organization plans, but this setup does not use them.

Existing scheduled publication uses the hosted profile with the existing
source, semantic and release gates. A failure blocks publication rather than
silently pretending success. The preview and full regression are isolated
from publishing. Native premium / Wan modes remain opt-in manual CLI
capabilities for suitable hardware only.

## Full 100-script regression

Actions → **Private GitHub-hosted full cinematic regression** → Run workflow.
Set `confirm_full` to true only after preview approval. The workflow uses 20
bounded shards (five full narrated tech scripts each), up to two at once, and
requires all 100 distinct reports plus rendered artifacts, meaningful
action mesh traces, sample manifests, and semantic evidence. Missing,
failed, or altered evidence is rejected. The aggregate report explicitly
distinguishes a hosted regression pass from a full-HD native premium or
hybrid neural regression pass.

The full regression can require substantial included Actions compute minutes
and artifact storage. Standard GitHub-hosted compute is subject to your
account's allowance and billing settings; it is not unlimited free compute.
No full 100-video run is automatically started. Do not dispatch it if you
cannot accommodate that usage. A successful offline routing or pixel preview
does not certify commercial animation quality.

## Verify locally without a GPU

```bash
python -m unittest test_hosted_render test_entity_world test_context_storyboard test_video_ai
python premium_preview.py --out plan-preview --plan-only
```

These tests are independent of neural models. A real narrated preview and
the full 100-script workload require the GitHub-hosted workflow and model
downloads, not a personal GPU.

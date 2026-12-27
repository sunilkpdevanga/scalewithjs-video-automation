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

`SCALEWORLD_RENDER_PROFILE=hosted` uses native 1080×1920 EEVEE at a minimum of 12 samples
and 24 FPS for every frame. Previously the hosted profile upscaled 540×960
and blended quiet frames; those practices are no longer permitted in a
production master. Each actual image is dimension-checked before assembly.
Cycles is optional only with a Blender build providing OpenImageDenoise.
The local diagnostic override cannot be used in GitHub Actions and cannot
pass the publication quality contract.

The native CPU workers enforce a slot-aware deadline of at most 100 minutes, reserving time for final validation. After initial
shader compilation, a conservative frame-time projection rejects a clearly
unfinishable workload early instead of falling back to blurred previews.
This is a quality-first choice: some or many topics may exceed the CPU
budget, and standard runners cannot guarantee a 10-minute or two-hour
end-to-end production SLA. Neither photorealism nor commercial neural
text-to-video parity follows from native resolution.

Existing scheduled publication uses the hosted profile with the existing
source, semantic and release gates. A failure blocks publication rather than
silently pretending success. The preview and full regression are isolated
from publishing. Native premium / Wan modes remain opt-in manual CLI
capabilities for suitable hardware only.

## Automatic public YouTube publishing

The active **ScaleWithJS daily Short** workflow
(`.github/workflows/autonomous.yml`) is currently scheduled at 08:00, 13:00 and 20:00 IST. These are generation start times,
not exact upload times. GitHub may delay scheduled runs; expired slots,
duplicate topics/uploads, failed visual audits and other validation failures
are deliberately skipped. A successful audited video is uploaded automatically
to @scalewithjs with public visibility. No manual approval is needed in the
normal scheduled workflow.

The public job is CPU-only and checks the same-run artifact archive digest,
video SHA-256, renderer state graph, native action-frame sampling and assembled
master semantic comparisons again before upload. It refuses duplicate slot,
episode and video-digest markers and confirms the channel and public status.
It uses the existing repository Actions secret `YOUTUBE_OAUTH_JSON` (OAuth
client ID, client secret and refresh token for the authorized channel). If
authorization expires, run the one-time `authorize_youtube.py` browser consent
setup documented in the script. Never commit these credentials. A configured
`GMAIL_APP_PASSWORD` optionally sends receipts.

For an immediate public run, open Actions → **ScaleWithJS daily Short** →
Run workflow → `main`. This produces and uploads a new eligible video, not
a private preview. Select **validate_only** when dispatching the same production workflow to
run the complete generation and audit without uploading. Scheduled runs
and ordinary manual runs retain automatic public upload after validation.
The separate preview and regression workflows never upload.
Repository variable `PAUSE_PUBLIC_SHORTS=true` suspends public generation.
All workflows require `ZERO_SPEND_BUDGET_CONFIRMED=true` after the repository owner
has set an account-level zero-dollar GitHub Actions budget with **Stop usage
when budget limit is reached** enabled, covering compute and artifact storage.
The workflow cannot inspect account billing. Do not enable it without the
budget. Standard compute on a public repository is free, but storage and
account restrictions still apply; neither a run nor an upload is guaranteed.
Monitor run summaries and YouTube Studio for confirmed public videos.

## Configurable parallel CPU rendering for lower elapsed time

The public workflow now prepares one narration, aligned word timeline,
storyboard and verified asset set. Up to 20 independent standard GitHub-hosted
CPU jobs (20 by default, the standard GitHub Free concurrency limit) render disjoint native frame offsets from that same timeline.
Each worker downloads only the original prepared-state bytes and referenced
checksum-verified native assets, rather than the complete narration, preview
and analysis artifact (which the assembler still receives). Each worker replays
the same persistent object state and uses the same camera and lighting settings. The assembler checks worker identity, shared
plan/settings, file digests and exact non-overlapping native frame coverage,
then validates the native dimensions and exact complete frame inventory.
The master and publication audits additionally decode the speech track and
compare local waveform windows against actual pre-mix narration at scene
and action anchors, and verify delivered caption text/timestamps. Non-world videos skip the matrix.

All workers keep the same native resolution, sample count and
word-level action rendering policy. They do not create independent
videos. Adaptive worlds evaluate assigned absolute frame poses plus cut boundaries; worker zero also preserves every required action and human-joint checkpoint. Worker times and rendered frame counts appear in the workflow run
summary; the full episode is only published if the complete handoff passes.
The full CI suite runs in the PR path, while production runs the focused
artifact/publishing and distributed-render contract tests.

Each shard commits a lossless PNG checksum and dimensions after Blender
actually finishes the frame. If the Blender process crashes (SIGABRT,
SIGBUS or SIGSEGV), it may restart once within the original worker deadline.
The retry rechecks the immutable track identity and every saved frame hash,
renders only missing or corrupted assigned pixels, and recomputes motion
and joint evidence. Timed-out jobs, cancellation, ordinary Python errors
and semantic failures are not blindly replayed. A failed shard still blocks
assembly, with a small checkpoint/track diagnostic artifact retained for
one day. The performance report includes real process retries and verified
reused frame counts. Run the opt-in local native equivalence/recovery proof:
```sh
SCALEWORLD_TEST_NATIVE_PARTITION=1 python -m unittest test_parallel_render_native
```

Parallel rendering can reduce the *rendering* critical path, not eliminate
script inference, narration, model and runner setup, asset downloads,
encoding, semantic audits, GitHub queuing or YouTube processing. A
10-minute end-to-end SLA has not been established. Private standard Linux
runners have two CPUs each and metered compute after included allowances.
Standard public Ubuntu runners have four CPUs and 16 GB RAM, with free
standard compute. The workflow discovers actual CPU allocation, caps native
Blender/Kokoro/CLIP work at four threads, allocates concurrent decoding and
encoding separately, and parallelizes independent PNG verification. Native-only
assembly encodes directly from the ordered world clip rather than transferring
raw frames through Python. Intermediate artifacts may still consume storage
and public workflow artifacts/logs can be accessible to others. Set repository variable
`SCALEWORLD_RENDER_WORKERS` to an integer from 1 to 20 to reduce fan-out when
allowances are tight (invalid values fail before generation). The same
resolved count controls partitioning and exact merge validation. The
account-level spend guard is unchanged; the workflow cannot verify remaining artifact
storage or account billing restrictions. No GPU or paid video API
is used. Do not start additional workflows while an older run is still
rendering unless you intend the extra consumption.

## Full 100-script regression

Actions → **Private GitHub-hosted full cinematic regression** → Run workflow.
Set `confirm_full` to true only after preview approval. The workflow uses 20
bounded shards (five full narrated tech scripts each), up to two at once, and
requires all 100 distinct reports plus rendered artifacts, meaningful
action mesh traces, sample manifests, and semantic evidence. Missing,
failed, or altered evidence is rejected. The aggregate report explicitly
distinguishes a hosted regression pass from a full-HD native premium or
hybrid neural regression pass.

The full regression can require substantial runner time and artifact storage.
Public standard runner compute is free; private runner compute and artifact
storage remain subject to account allowances and billing settings.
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

### Shared FFmpeg runtime (assembly and publication)

The preparation runner already installs Ubuntu FFmpeg/FFprobe for narration,
visual previews and the closing card. After successful preflight it copies
those installed executables and their resolved shared libraries into a
one-day, attempt-scoped Actions artifact. The runtime manifest SHA-256 is
passed as a workflow output; consumers verify the exact inventory, hashes and
host ABI before restoring executable permissions. A short actual
H.264/AAC/ASS/drawtext/FFprobe smoke test checks encoding and decoding before
the runner adds isolated wrappers to PATH. The wrappers set library paths
only for the media processes, not for Python or Blender.

Neither merge nor publication uses apt. This avoids repeated slow Ubuntu
downloads and leaves the existing final visual, audio and semantic gates
unchanged. The final video evidence archive never includes executable runtime
files. A verified public upload deletes its temporary runtime artifact;
failed attempts expire after one day. The initial installation of Blender
and FFmpeg on preparation, and Blender on native frame workers, still needs
Ubuntu packages. Runtime transfer uses GitHub artifact storage and remains
subject to the repository's zero-additional-spend billing controls.

### Bounded setup retries

`retry_setup.py` protects setup-only commands: Ubuntu package index refresh
and package downloads, Python dependency installation on all production
runners, the Ollama installer, Qwen model downloads, and the narration
language model. It makes at most three attempts (including the initial one)
with 4- and 8-second backoff, a per-attempt timeout, a shared operation
deadline, and 30-second progress messages. A missing executable or an explicit
interrupt is not retried. Ubuntu downloads are kept in the existing apt
cache; only after successful downloads does the runner install cached packages
offline once, avoiding interruption or repeated execution of dpkg.

The preparation and native worker package-download budget is at most 12
minutes per runner (offline package configuration is still subject to the
job deadline). Merge and publication Python setup each remain within their
existing 12-minute step timeout. No full-job re-dispatch, audit bypass,
publication retry or extension of the existing Actions job time limits is
introduced. Exhausted retries fail closed; the existing topic fallback may
run only when its normal eligibility, time and spending controls allow.

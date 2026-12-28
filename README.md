# scalewithjs-video-automation

Automated production and review of educational technology videos. The public generator selects only from the [indexed topic catalog](docs/topic-catalog.md). Scheduled IST slots run only after the repository owner confirms a zero-spend Actions budget. `episode_generator.py`
creates validated scripts and timed visual rules; `director.py` maps spoken word timings
to procedural scenes, while `world_plates.py` uses Blender for persistent animated scenes.
Rendered world footage is checked against its narration by `rendered_semantics.py`.

Run the unit suite with `python -m unittest -v`. Run the 100-script generation, rendering,
and semantic-routing regression with `python regression_100.py`.

## GitHub-hosted workflow (no GPU required)

All workflows run on standard GitHub-hosted Linux CPU runners. See
[GitHub-hosted video](docs/github-hosted-video.md) for the private preview,
CPU rendering settings, local AI storyboard and narration, and the complete
100-script hosted regression. No personal GPU or paid video API is required. The active daily workflow automatically
uses up to 20 parallel native-frame CPU workers (20 by default) before automatically posting an audited
new public video to @scalewithjs at completion of an eligible
scheduled or manual run; previews and regressions never publish. Standard public Ubuntu runners can provide four CPU threads and 16 GB RAM per job. The pipeline sizes CPU work from the runner's actual allocation and gives native workers only the verified render inputs. Artifact storage remains subject to account limits.
The hosted publication profile requires native Full HD at every output
frame. It is not certified as commercial neural video generation; the
existing CPU and spending limits can therefore block a slow episode.

## Native cinematic world pipeline

Technology and validated generated-model scenes are rendered by Blender itself
(hosted default: EEVEE, native 1080 × 1920, 16 samples, every frame at 24 FPS).
No production upscaling or blended intermediate native frames.
Existing licensed footage and architecture/commerce renderers retain their
separate paths. For a higher-resolution render on a GPU-equipped Blender host:

```bash
SCALEWORLD_NATIVE_WIDTH=1080 SCALEWORLD_NATIVE_SAMPLES=32 \
SCALEWORLD_NATIVE_ENGINE=EEVEE python director.py --topic candidate.json
```

Cycles is an alternative via `SCALEWORLD_NATIVE_ENGINE=CYCLES`. Enable
`SCALEWORLD_CYCLES_DENOISE=1` only on a build with OpenImageDenoise support.
CPU-only high-resolution rendering can exceed a scheduled job's time budget.
Use low-resolution renders for development, not as a claim of native Full HD.

The storyboard re-anchors model evidence to the actual spoken word and
preserves directly narrated privacy, legal, product and security context
changes even when the model repeats an earlier product. The world motion JSON
contains scene identities, state-before and state-after snapshots and exact
action timestamps. Returning to an earlier environment replays its prior
actions on the same episode clock. The AI chooses constrained visual sets,
camera composition and grounded objects; it does not execute generated code.

The pipeline produces `world-plates/renderer.json`, `motion.json`,
`semantic-audit.json` and a final `semantic-master.json` report. CLIP compares
both subject and spoken context; low margins are review flags, not factual
verification. The final audit rejects an excessive proportion of flagged frames.

```bash
python -m unittest test_cinematic_storyboard test_context_storyboard test_narration_actions test_regression_100 -v
python regression_100.py --report output/regression-100.json
python regression_100.py --full --report output/regression-full-100.json
```

The default regression compiles 100 workload/mechanism scripts and renders a
representative native Blender midpoint per cut for semantic evaluation.
The explicit `--full` mode routes and renders every sentence of every script
with synthetic word timing, then audits the encoded frames. It is substantially
more expensive and is not a narration-audio test. The original publishing and
release conditions remain unchanged; the regression does not publish videos.

### Phase 13: semantic preview and recovery

Scheduled CPU episodes now validate actual small Blender/diagram frames before
launching the configured full-render workers. Both diagram and native cuts are
represented in the final semantic report. The shared three-attempt correction
budget covers preparation and assembly. Rejected native or diagram scene ranges
can be replaced by compositional, narration-grounded diagrams; verified external
asset inventories are never silently discarded. Corrections reuse narration,
caption timing and unaffected rendered footage; the assembled stream is
re-encoded, then all publication checks run again. A failed or exhausted gate
retains diagnostics and blocks public upload.

The separate **Phase 13 semantic recovery validation (no publish)** workflow
runs a small native/diagram rehearsal under the existing zero-spend switches,
with real CLIP scoring and a deliberately rejected preview. It cannot access
YouTube credentials or publish. CLIP evidence is a sampled visual relevance
heuristic, not proof of factual correctness, photorealism or audience appeal.
The spatial diagram fallback is not a generative 3D video model. Human geometry now uses a bundled CC0 anatomical mesh with deformable
armature, articulated gestures and fixed-length IK. Mechanical motion uses
the existing bounded analytical animation and assembly clock.

### Narration-clock editorial mode

Native catalog episodes now use exact Kokoro word onsets for shot changes,
split prolonged compositions on grounded subject/action cues, replace generic
chapter diagrams, and route supported named interactions to native Blender
environments. Mapping/lookup associations display distinct physical record
objects rather than a generic phone screen. Short low-level action accents
share the same spoken clock; the original narration and existing waveform
ducking remain intact. The editorial timing report is retained and checked
again at the publication gate. Timed cue evidence measures frame/sample
quantization, not a guarantee of perceived perfect synchronization or retention.


### Premium visual finish and retention feedback

The native renderer loads a hash-verified clothed anatomical asset derived from
MakeHuman's CC0 base mesh (see `assets/human/LICENSE.ASSETS.md` and the pinned
source in its manifest). The renderer uses skin deformation, procedural
materials, target-aware arm motion and planted feet. This is a procedural,
anatomically grounded human, not a scanned actor or motion-capture performance.
Rear-wall wiring, sockets, ventilation, equipment and material variation add
physical detail while preserving the foreground. The diagram renderer draws
word-timed directional routes, non-directional associations and persistent
completed connections. These features use CPU-only native or local rendering.

Editing experiments read actual YouTube Analytics for up to 150 recent uploads
within 28 days, compare age/duration-matched cohorts of at least five samples per
arm and at least twenty matched videos per arm, and retain randomized exploration.
The aggregate `engagement-experiment.json` reports insufficient data when
appropriate; it never asserts causal audience improvement. Native validation
records actual evaluated wrist and foot coordinates at action boundaries.
No new paid service, music model, API credential or publishing condition is
introduced. Production realism and audience outcomes depend on the actual
rendered videos and channel data.

### YouTube cover and SEO package

New catalog episodes use a search-oriented title from the exact product,
feature, learning objective and spoken hook. The description includes narrated
learning points, source/provenance, AI disclosure, subscription CTA and four
topic hashtags followed by #scalewithjs. No external keyword or image service is
required. The final verified master supplies scene-clock-aware frames for a
theme-specific 1080×1920 Short cover (1280×720 for regular videos). A single-hero
layout is used when two distinct frames cannot be selected.

The verified artifact contains thumbnail.jpg, thumbnail-report.json (source
timestamps and image/video SHA-256) and upload-metadata.json (title, final
description and SEO keywords). The publisher verifies them before inserting a
new video. It then waits for YouTube processing to succeed and calls
thumbnails.set for the existing video ID, with bounded transient retries.
An accepted API response is distinguished from processing timeout or unavailable
thumbnail permissions; the production receipt and email expose the status.
Do not retry video insertion if the cover is unconfirmed. Update that existing
video in Studio using the saved cover instead.

See https://developers.google.com/youtube/v3/docs/thumbnails/set for the
processing requirement and permissions. No new paid dependencies or services
are introduced; improved click-through is a hypothesis, not a measured result.

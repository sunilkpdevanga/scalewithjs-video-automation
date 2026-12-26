# Persistent native cinematic animation

> **Current deployment:** See [GitHub-hosted video](github-hosted-video.md) for the CPU-only workflows and hosted render profile. Native full-HD premium mode below remains optional and is not the scheduled runner profile.

## What changed

The native technology renderer compiles a bounded, declarative **episode world**, not a fresh isolated prop for each cut. The AI storyboard can propose grounded objects, material types, camera intent and physical environment. The compiler resolves supported asset classes and narration-grounded action endpoints on a continuous speech clock. It does not execute AI code or download arbitrary geometry.

* Stable entity IDs and positions are scoped to an episode; later cuts replay prior changes. Native Blender builds composite device, rack, database, camera, optical, network, document, queue, security and other equipment meshes in connected physical sets.
* Transfers move a packet between the actual scene entities. Records persist as data layers, access failures and restores update state, and removal changes physical visibility. Some unsupported actions remain stylized cues, rather than a simulation.
* Real materials, beveled geometry, emission, labels, floor and architectural sets, native depth of field and lighting are used. Specialized UI interactions, documentary visuals, assembly models and explanatory architecture paths still use their own validated renderers. The graph covers supported technology families, not arbitrary objects or all possible narration.
* Semantic review decodes frames from the video, checks the intended subject and spoken description against distractors, and retains before/onset/after action evidence when available. Pixel change is not proof of correct causality. CLIP is a review heuristic, not a factual oracle.

## Rendering profiles

Scheduled CPU publishing uses the hosted native 1080×1920 EEVEE / 16-sample profile, every frame rendered. This is **not** a photorealism or premium-quality guarantee; the worker budget may reject slow scenes. Upgrade rendering with an appropriate device:

```bash
export SCALEWORLD_RENDER_PROFILE=premium
export SCALEWORLD_CYCLES_DEVICE=GPU
export SCALEWORLD_CYCLES_BACKEND=CUDA
export SCALEWORLD_CYCLES_DENOISE=1
```

Premium requires native 1080×1920 and at least 32 samples, defaults to Cycles, and rejects an unavailable requested GPU. GPU driver, Blender build, device and denoiser compatibility must be verified. CPU premium rendering may exceed the daily workflow budget. Do not enable it for automatic publishing without measuring the runtime.

## Regression gates

`python -m unittest test_entity_world test_context_storyboard test_cinematic_storyboard test_regression_100` tests world identity, state, word timing and full-script compilation.

`python entity_preview_regression.py --out /tmp/preview-proof --workers 4` renders representative native pixel samples for the 100 distinct scripts; this is not a full-script render or semantic certification.

`python regression_full.py --out regression --start 0 --count 10 --ai` runs a real Kokoro narration and whole-script native animation, encodes synchronized voice, audits rendered frames using the installed CLIP model and stores independent case reports and artifact hashes. It requires Blender, FFmpeg, Kokoro, PyTorch/Transformers and the local Qwen model served by Ollama. Resume completed matching cases; errors or review-required cases do not count as passing. Run case shards 0,10,...,90. `--aggregate` requires 100 distinct passing results of the same commit and render profile, native full HD with at least 32 samples, AI storyboards for grounded narration (connective sentences preserve context) and matching retained artifact hashes. The private, manually dispatched **Private full cinematic regression** workflow performs this sequence. It never uploads to YouTube and does not access channel credentials. A configured render runner is required; CPU completion within the timeout is not guaranteed. A full regression can consume considerable compute and storage.

Neither a pixel proof nor a CLIP pass certifies quality parity with a commercial video platform. Human review of visual fidelity, timing, accessibility, factual accuracy and end-to-end production performance is still necessary. Current changes do not claim that 100 complete premium narrated videos have been successfully rendered and reviewed.

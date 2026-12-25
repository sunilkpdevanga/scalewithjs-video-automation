# Native cinematic pipeline validation

Local validation on Blender 4.3.2 and FFmpeg:

- 70 selected unit tests passed, covering storyboard anchors, action timestamps,
  state continuity, the 100 distinct script compilation and routing contracts,
  director behavior, existing episode policy and release safeguards.
- A five-second smart-glasses/privacy/legal/retail smoke video was encoded
  from native Eevee at 2 fps (10 frames, 180 × 320 source render scaled to
  1080 × 1920). An earlier Cycles smoke test encoded 20 frames at 4 fps.
- A separate render-only sweep built all 100 workload/mechanism scripts and
  evaluated 112 native Blender midpoint preview frames at source resolution
  180 × 320. Every decoded frame was nonblank; zero case-render failures.
  The preview sweep used synthetic word clocks (2 fps for frame selection) and
  an explicit test double for the semantic model, checking actual decoded
  pixels instead. This is a rendering and structural test, not a CLIP score.
- Full-script routing was checked separately for all 100 cases. Full-length
  videos with real synthesized speech were not rendered for all 100 cases.

The local environment did not have PyTorch, Transformers, or the CLIP model.
The production semantic checks remain enabled; the actual CLIP evaluation and
real-time performance on the scheduled GitHub runner remain to be verified.
The default renderer is a quality/runtime tradeoff (native 540 × 960, four
Eevee samples); the 1080 × 1920 native setting and additional samples are
available for a suitable GPU host. No claim is made that visual quality is
equivalent to any commercial video platform.

Commands for the normal tests and complete regression are in README.md.

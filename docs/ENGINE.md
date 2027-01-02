# Premium animation engine — decision & integration guide

**Verdict (decisive): the primary engine is HTML/CSS/SVG scenes animated by
GSAP, captured frame-by-frame in headless Chromium (Playwright) by seeking a
paused timeline, then composited with ffmpeg.** It is the only candidate
that simultaneously (a) reproduces the channel's reference style — black
background, yellow neon glow, floating 3D-tilted glass code cards, huge
kinetic hook type, editor cards with line numbers, red-strikethrough bad
code, glowing fix box, animated UI mocks, word-by-word captions — (b) has
no licence cliff as the company grows, (c) renders unattended and in
parallel on free GitHub CPU runners, and (d) costs zero paid credits.

Manim Community is kept as an *optional specialist* for maths/algorithm
morph scenes later; it is not the core engine (see §2). The existing Pillow
renderer stays as the always-available fallback (§7).

Prototype proof: `premium-preview/engine-prototype/` (outside the repo) —
one 7.2 s, 1080×1920, 30 fps cursor-pagination scene (kinetic hook +
diagram build + code highlight) rendered locally; frames and timings in §6.

## 1. Candidates compared

| Criterion | **HTML/CSS/SVG + GSAP + Chromium capture (chosen)** | Manim Community | Remotion | Motion Canvas | Revideo (Motion Canvas fork) |
| --- | --- | --- | --- | --- | --- |
| Reference style (glass/neon/3D tilt/editor UI) | **Native**: CSS 3D transforms, gradients, glow shadows, backdrop glass, real editor chrome | Weak: Cairo vector shapes; glass/glow/3D tilt must be faked; text layout via Pango | Native (React/CSS in Chromium) | Canvas 2D nodes; glass/3D tilt faked | Same as Motion Canvas |
| Kinetic typography | **Best**: SplitText (now free), mask reveals, stagger, ScrambleText | Text mobjects, letter stagger possible, clunkier | CSS/JS, good | Canvas text, manual splitting | Same |
| Diagram building / arrows | SVG + DrawSVG path drawing, token travel, morph | **Excellent**: Create/Transform morphing is its home turf | SVG/CSS, manual | **Excellent**: generator tweens, layout | Excellent |
| Code typing / highlight | Real DOM: syntax spans, line numbers, highlight sweep, caret | `Code` mobject; highlight/typing limited | DOM, good | Canvas code node, decent | Decent |
| Easing quality | **Industry benchmark** (back/elastic/expo/CustomEase, physics plugins) | Good (smooth/rate functions) | Manual easing functions | Good built-in easings | Good |
| Deterministic frames | **Yes**: paused timeline, `seek(t)` per frame, seeded particles | Yes | Yes (frame = function of props) | Seeded random | Seeded random |
| Headless / CI rendering | **Yes**: Playwright Chromium headless shell, own ~150-line harness | Yes: CLI, CPU Cairo | Yes: CLI/Node/Lambda | **No**: renders from the browser editor; FFmpeg exporter described as relatively new | Yes: `renderVideo()`, parallel workers |
| Parallel rendering | **Yes**: shard frame ranges / scenes across pages (measured §6) | Per-scene processes, manual | Yes (workers/Lambda) | No | Yes (workers) |
| Install in GitHub Actions | npm + one Chromium download (~110 MB shell), cacheable; **never** apt `chromium-browser` (snap stub) | apt cairo/pango dev libs + pip; pycairo build risk; LaTeX huge (avoid) | npm + Chromium download, cacheable | npm/Vite, but editor-driven | npm + Puppeteer Chromium, Vite |
| Maintenance risk | Web standards + GSAP (Webflow-backed); harness is ours, ~150 lines, no framework lock-in | Active, large community | Active, company-backed | **Dormant**: last release 3.17.2 (Dec 2024) | Small team; long commit gaps; telemetry unless disabled |
| Licence at company scale | **Free commercial use** (GSAP no-charge licence; not MIT — see §2) + MIT escape hatch (anime.js) | **MIT** | **Paid from 4+ people** (see §2) | **MIT** | **MIT** |

## 2. Licence verdicts (checked 2027-01-01)

- **Remotion — REJECTED on licence.** Free for individuals, non-profits,
  evaluation, and for-profit organisations of **up to 3 people**; from
  **4+ people** (whole-company headcount, not just users) a Company
  Licence is required: **US$25/seat/month** (Creators) or **US$0.01/render
  with a US$100/month minimum** (Automators — exactly our unattended
  pipeline), Enterprise from US$500/month. That breaks both "zero paid
  credits" and the 100-year/grow-to-a-large-company requirement: success
  itself triggers the bill, forever. Sources:
  <https://www.fluos.io/blog/is-remotion-free>,
  <https://www.stork.ai/en/remotion>,
  <https://9io.ai/blog/make-videos-with-code> (all checked against
  Remotion's own licence/pricing pages in Dec 2026).
- **GSAP — ACCEPTED, with eyes open.** Since Webflow acquired GreenSock
  (fall 2024) and GSAP 3.13 (30 Apr 2025), **all of GSAP including the
  formerly paid Club plugins (SplitText, MorphSVG, DrawSVG, ScrambleText,
  Physics2D…) is 100% free, and the standard licence explicitly covers
  commercial use**:
  <https://webflow.com/blog/gsap-becomes-free>. It is **not MIT/open
  source**: the no-charge licence prohibits using GSAP inside a no-code
  visual animation builder that competes with Webflow — not our use
  (we render our own videos; end users never author animations).
  Mitigations: pin the exact GSAP version in `package-lock.json`, keep
  scene specs in our own easing vocabulary (§5), and keep **anime.js
  (MIT)** as a drop-in timeline/easing/SVG-morph escape hatch if terms
  ever change — the capture harness and HTML/CSS scenes are unaffected.
- **Manim Community — MIT, accepted as specialist.** Free for any use
  including commercial YouTube at any scale; needs Cairo + Pango +
  ffmpeg system deps (`libcairo2-dev libpango1.0-dev ffmpeg` on Ubuntu),
  LaTeX only for `Tex`/`MathTex` (we would not install it):
  <https://docs.manim.community/en/v0.18.0/installation/linux.html>.
  Rejected as *core* engine on style fit, not licence: reproducing
  floating glass editor cards, neon glow and 3D tilt in Cairo is fighting
  the tool, and premium typography/layout is far faster to iterate in CSS.
  Revisit for a dedicated maths/algorithm morph scene type.
- **Motion Canvas — MIT, rejected on operations.** MIT and lovely for
  hand-timed explainers, but rendering happens from its browser editor
  (image sequence or a still-new FFmpeg exporter), with no documented
  headless/server render path, and the project has been effectively
  dormant since the 3.17.2 release (Dec 2024):
  <https://shortsblink.com/blog/remotion-vs-motion-canvas-vs-after-effects>,
  <https://9io.ai/blog/make-videos-with-code>.
- **Revideo — MIT, rejected on risk.** The Motion Canvas fork that adds
  headless `renderVideo()` + parallel workers
  (<https://github.com/midrender/revideo>,
  <https://midrender.com/revideo/docs/api-reference/renderer/renderVideo>).
  But: small maintainer base with long commit gaps, Vite+Puppeteer+
  WebCodecs moving parts, scene exceptions can hang renders, and it
  counts renders via telemetry unless `DISABLE_TELEMETRY=true`. Our own
  harness over plain HTML/CSS has fewer, more standard failure modes.
- **Playwright (Apache-2.0) + Chromium (BSD) + ffmpeg (LGPL/GPL build)**:
  all fine for commercial rendered output; we ship videos, not the tools.

## 3. Hybrid architecture

```
script scenes (existing models.Scene) ──► scene-spec JSON (§5, seeded variant)
                                              │
                        ┌─────────────────────▼──────────────────────┐
                        │ Web Motion Engine (Node, engine/)          │
                        │  HTML/CSS/SVG template per scene kind      │
                        │  GSAP paused timeline, window.__seek(t)    │
                        │  Playwright Chromium headless shell        │
                        │  workers shard frames/scenes, JPEG q95     │
                        │  pipe frames ─► ffmpeg libx264 segments    │
                        └─────────────────────┬──────────────────────┘
                                              │ silent scene segments
   brand assets (assets/, engine_assets.py) ──┤ intro / bg-loop / outro / logo
   narration (edge-tts) + music bed ─────────┤
   captions (timed, word-by-word) ───────────▼
                        ffmpeg composite: concat/xfade, caption burn-in
                        (or captions rendered in-scene), loudnorm, QA gates
                                              │
                                         final MP4 ─► existing upload path
   ANY engine failure ─► Pillow renderer (existing) ─► same composite/QA
```

Rules that keep it premium *and* fast (all learned by measurement, §6):

1. **Deterministic seek, never wall-clock.** Every animation lives on one
   paused GSAP timeline; the harness seeks to `frame/fps` and screenshots.
   Particles/randomness use a seeded PRNG from the per-video variant seed.
   Frame N is byte-stable across machines — parallel sharding is safe.
2. **No `filter: blur()` / `backdrop-filter` on large moving layers.**
   In software-rendered headless Chromium these cost ~8× per frame
   (893 ms → 105 ms measured). Glow = radial gradients + `box-shadow` +
   `text-shadow`; glass = translucent gradients + inset highlights.
3. **Capture JPEG quality 95**, pipe straight into ffmpeg (no PNG files).
   PNG capture is 384–761 ms/frame (encode-bound); JPEG q95 is ~71 ms
   single-page and visually lossless under the final x264 encode. Reserve
   PNG for thumbnails/stills.
4. **Beat every 2–4 s.** Each scene is a full-screen beat (hook → numbered
   point → editor → UI mock → comparison → recap → CTA → outro), with
   ambient drift (floating cards, orbs, particles) so no frame is static.
   The prototype stacks three beats in one frame only to prove all three
   in 7.2 s; production scenes replace, not accumulate.
5. **Bundle fonts in the repo** (Inter + a mono, OFL) and load via
   `@font-face` from `assets/fonts/` — identical typography on every
   runner, no apt font lottery, no network at render time.
6. **Caption safe zone**: bottom ~220 px (Shorts) reserved; captions are
   white bold, current phrase yellow, word-by-word reveal synced to the
   narration timings the pipeline already computes.

## 4. GitHub Actions install (inside the existing two workflows only)

No new workflow, no schedule change. Add these steps to `shorts.yml` and
`long-form.yml` before generation; cache key = lockfile hash.

```yaml
- uses: actions/setup-node@v4
  with: { node-version: 22, cache: npm, cache-dependency-path: engine/package-lock.json }
- name: Cache Chromium headless shell
  id: chromium-cache
  uses: actions/cache@v4
  with:
    path: ~/.cache/ms-playwright
    key: playwright-${{ runner.os }}-${{ hashFiles('engine/package-lock.json') }}
- name: Install engine deps
  working-directory: engine
  run: npm ci --no-audit --no-fund
- name: Install Chromium (headless shell only)
  if: steps.chromium-cache.outputs.cache-hit != 'true'
  working-directory: engine
  run: npx playwright install --only-shell chromium
- name: Chromium system libraries
  working-directory: engine
  run: npx playwright install-deps chromium   # apt libs; runs every time
```

Install-reliability notes:

- **Never `apt install chromium-browser`/`firefox` on Ubuntu 24.04** —
  they are snap stubs and snap is unavailable/broken on hosted runners.
  Playwright's own Chromium build is the supported path.
- `--only-shell` downloads just the headless shell (~110 MB) instead of
  shell + full Chromium (~610 MB on disk measured locally).
- `install-deps` (system libraries: libnss3, libatk, fonts…) cannot be
  cached in `~/.cache` because it installs OS packages; it must run each
  job. It is normally <1 min; the known failure mode is a slow Ubuntu
  mirror, so give the step a timeout and let the Pillow fallback (§7)
  absorb a failure rather than failing the publish slot. Background:
  <https://github.com/mrpunyapal/tips/blob/HEAD/content/git/github-actions/github-actions-cache-playwright-puppeteer.md>
- Pin `ubuntu-24.04` (not `ubuntu-latest`) so a runner-image roll cannot
  break Playwright's distro-specific dependency list overnight.
- Everything is free on public-repo hosted runners; no secrets, no
  credits, no external service. Node 22 + npm cache make `npm ci` ~10 s
  (measured locally: 11 s cold for gsap+playwright).

## 5. Scene-spec JSON (integration contract)

The Python pipeline emits one JSON file per video; the Node engine renders
it. Existing `models.Scene.kind` values map 1:1 to templates. All text is
plain data (never HTML from content sources — the engine escapes it);
emphasis is expressed with `**word**` markers the template turns into
yellow spans.

```jsonc
{
  "version": 1,
  "format": "short",                    // short | long
  "width": 1080, "height": 1920, "fps": 30,
  "seed": "short|cursor-pagination|2027-01-01|s0|mistake",
  "palette": "black-yellow",            // variant name; accents may rotate
  "assets": { "intro": null, "background_loop": "assets/background-loop.mp4",
              "outro": null, "logo": "assets/logo.png" },  // from engine_assets
  "scenes": [
    {
      "kind": "hook",                   // see mapping table
      "duration_s": 3.2,                // from narration timing, not guessed
      "eyebrow": "CURSOR PAGINATION",
      "lines": ["STOP", "using **OFFSET**", "use a **cursor**"],
      "strike": ["OFFSET"],             // red strikethrough + shake
      "sub": "Deep pages get **slower and skip rows**.",
      "caption": { "text": "Stop using OFFSET.", "words": [[0.0, "Stop"], [0.4, "using"]] }
    },
    {
      "kind": "diagram", "duration_s": 6.0, "number": 1,
      "heading": "Send the **cursor**, not a page number",
      "nodes": [{ "id": "client", "title": "CLIENT", "detail": "scrolls feed" },
                { "id": "api", "title": "API", "detail": "?cursor=104" },
                { "id": "db", "title": "DATABASE", "detail": "indexed seek" }],
      "edges": [["client", "api"], ["api", "db"], ["db", "client"]],
      "token": "cursor = 104 →",        // chip that travels the edges
      "chips": ["id 101", "102", "103", "104"]
    },
    {
      "kind": "code", "duration_s": 7.5, "filename": "feed_query.sql",
      "language": "sql",
      "bad_lines": ["LIMIT 20 OFFSET 10000"],       // red strike + ✕
      "lines": ["SELECT * FROM posts",
                "WHERE id > $cursor  -- seek, don't scan",
                "ORDER BY id ASC LIMIT 20;"],
      "highlight_line": 1,              // glowing yellow box sweeps here
      "result_chip": "✓ O(log n) seek · no duplicates"
    }
  ]
}
```

| `Scene.kind` (existing) | Engine template | Signature motion |
| --- | --- | --- |
| `hook` | Kinetic typography | Word-by-word mask reveal, key words yellow, strike-through + shake on the anti-pattern, floating glass cards drift |
| `point` | Numbered point | Huge yellow numeral pop (back.out), heading with yellow emphasis, supporting UI mock / checklist ticks |
| `code` | Editor card | Filename tab, line numbers, syntax highlight, bad line red strike + ✕, fix line glowing box, caret blink, result chip |
| `diagram` | Diagram build | Nodes pop in stagger, SVG arrows draw (DrawSVG), token/chip travels edges, target node pulse |
| `pitfall` | Comparison cards | Bad card (red X, scribble) vs good card (yellow glow, ✓), scale/tilt contrast |
| `fact` | Stat / recap chips | Big number count-up, recap chips of earlier points fly in |
| `roadmap` / `chapter` | Chapter card | Numbered list stagger, progress rail fills |
| `exercise` | UI mock | Animated app/editor mock, cursor clicks, state changes |
| `recap` | Recap chips | Point chips assemble, key line highlighted |
| `cta` | CTA + outro | Comment prompt pop, glowing `</>` logo outro (or `assets/outro.mp4`) |

Schema rules: `duration_s` always comes from measured narration;
`caption.words` are `[offset_s, word]` pairs for word-by-word reveal;
unknown `kind` ⇒ engine exits non-zero and the pipeline falls back (§7)
rather than rendering a blank scene.

## 6. Measured prototype performance (local sandbox, 4 vCPU shared)

Scene: 7.2 s, 1080×1920, 30 fps, 216 frames, hook + diagram + code,
floating 3D glass cards, particles, glow. Harness: Playwright Chromium
headless shell 143, GSAP 3.13.0, frames piped to ffmpeg libx264 CRF 17.

| Capture path | ms/frame (single page) |
| --- | --- |
| PNG screenshot (with blur/backdrop-filter) | 893 |
| PNG, blur removed | 761 (CDP: 548; `optimizeForSpeed`: 384) |
| JPEG q92, blur removed | 105 |
| **JPEG q95, blur removed (chosen)** | **71** |

| Full render (216 frames, incl. x264 encode + concat) | Wall time |
| --- | --- |
| 2 workers | 45.4 s |
| **3 workers (recommended on 4 vCPU)** | **29.2–36.1 s** (shared sandbox variance) |
| 4 workers | 31.0 s |

Extrapolation for GitHub `ubuntu-24.04` 4 vCPU (dedicated, so expect the
better end): a 55 s Short at 30 fps ≈ **3.5–4.5 min** render; a 10 min
long-form at 1920×1080/24 fps ≈ **30–40 min**. Both fit comfortably in
the existing schedules. Long-form lever if ever needed: render animated
beats at full fps and hold/loop ambient drift under long narration
segments instead of capturing every second.

Install measured locally: `npm install` (gsap + playwright) 11 s;
`playwright install chromium` 112 s cold (downloads both builds — use
`--only-shell` in Actions, ~110 MB, then cached to ~5 s restore).

## 7. Fallback contract (a slot never fails to publish)

1. Engine preflight (node, Chromium launch, one test frame) runs before
   generation. Any failure ⇒ log loudly, render with the existing Pillow
   pipeline, same composite/QA/upload path.
2. Per-scene failure (template error, timeout) ⇒ that scene falls back to
   its Pillow card; other scenes stay premium. Scene renders are
   independent segments, so one bad scene cannot sink the video.
3. Brand assets missing/invalid ⇒ procedural equivalents
   (`scalewithtech/engine_assets.py`, `assets/README.md`).
4. Timeouts everywhere: per-scene render budget from `duration_s`
   (e.g. 20× realtime), whole-engine budget per format; on breach, fall
   back instead of eating the schedule.
5. QA gates unchanged: ffprobe dimensions/duration/codec, black-frame,
   loudness, caption coverage — engine output must pass the same gates.

## 8. Integration checklist (for the wiring worker)

- [ ] `engine/` in repo: `package.json` (pin gsap + playwright exact),
      `package-lock.json`, templates per §5, `render.mjs` harness
      (adapted from the prototype), bundled OFL fonts.
- [ ] Python: emit scene-spec JSON from `Script` + narration timings;
      call engine via subprocess; collect segment MP4s; composite with
      ffmpeg (assets via `engine_assets.discover_assets()`).
- [ ] Add §4 steps to both existing workflows; keep exactly two
      workflows/schedules; `PAUSE_PUBLISHING` behaviour unchanged.
- [ ] Fallback wiring + timeouts per §7; log engine-vs-fallback per scene
      in the job summary and QA report.
- [ ] Preview-first: render sample Short + long via manual workflow run,
      review frames against the reference style, only then unpause.

## 9. Motion system — shared-engine invariant (all future videos)

User requirement (2027-01-01): *"premium moving animations, not
stagnant, both long and short"* and every upgrade lives in the shared
render/visual engine so **all future videos inherit it** — never as
one-off sample hacks. The Pillow animator (`visuals.SceneAnimator`)
plus `render.py` compositing is that shared engine today; any GSAP
engine layer (§3) must meet or beat this motion bar.

Every scene, both formats, must have **continuous visible movement —
no static holds**:

- **Living background** (`visuals.draw_background`): glow orbs drift on
  sine paths, pattern/grid drifts, floating glass code cards drift,
  bob and rock ±2.5° (pre-rendered rotation variants), particles rise
  and twinkle, diagonal light streaks sweep across.
- **Parallax float**: settled elements keep floating gently
  (`draw_element`); small sprites move more than large cards so
  markers/highlight sweeps stay registered.
- **Kinetic content**: word-by-word kinetic type with pulsing accent
  sweeps, staggered bullet/checklist cards with draw-on markers,
  diagram boxes/arrows/flow dots, code line reveal (first line
  pre-filled — editor never empty) with highlight sweep + cursor,
  animated equalizer, count-ups, streak-calendar checkmarks,
  push/wipe transitions, karaoke captions, glowing progress.
- **Muse background loop**: `assets/background-loop.mp4`, when present
  and valid, is screen-blended at 11% opacity over every frame in
  ffmpeg (`render._blend_filter`; long-form segments offset into the
  loop by scene start so motion is continuous across the concat).
  Missing/invalid asset or `SWT_NO_BG_LOOP=1` → procedural background
  only; a render never fails over the asset. Blend runs in yuv420p
  with `settb/setpts + shortest=1` — without that, blend framesync
  against the piped raw stream crawls.
- **Freeze QA enforces it** (`quality.qa_video`): freezedetect
  `d=2s`; longest freeze > 4s or total freeze > 10% of runtime fails
  QA and blocks publishing.

Measured (sample3 React scripts, settled hold, frames 0.5s apart):
9.5–13.2% of pixels change per Short scene, 13.7–19.7% per long
scene — every scene kind, both formats. Regression coverage:
`tests/test_motion_system.py` (settled-hold frame diff per scene kind,
blend-filter contract, freeze thresholds) and
`tests/test_sample3_visual_regressions.py` (layout/label defects).


## Resolution, encode quality, parallelism (invariants)

User direction (2027-01-01): **4K only, always** — highest quality
and size, no downgrade. Masters render natively at **2160x3840@30
Shorts / 3840x2160@24 long-form** (`config.SHORT`/`LONG`) so
YouTube serves the 2160p VP9 tier. There is no lower publish
resolution: half-size renders are previews only (QA asserts the
exact half size, pipeline refuses to publish them), and the
Instagram Reel is a derivative of the finished master (below).
QA (`quality.qa_video`) hard-fails any non-4K master — including
the old 1440p-class sizes — and asserts frame rate; file size and
average bitrate are reported/warned, never capped.

Encode: libx264 **veryfast crf16**, profile high level 5.1 (the
H.264 level for 2160p30; the Short sits exactly at its
macroblock-rate limit), AAC **384k**/48kHz, no maxrate and **no
QA file-size cap** on the master. Measured locally at 4K on real
scene frames (1s raw point+code segments, 1-thread x264):
crf16 vs crf17 = ~5% more encode CPU for ~10% more bitrate
(Short 16.8 vs 15.3 Mbps, long 7.8 vs 7.1 Mbps); faster crf16
cost ~25-35% more CPU for ~4% smaller files, medium more still.
Dark flat neon content compresses far below YouTube's 35-45 Mbps
2160p recommendation — that is a camera-footage number, not a
target to pad bitrate to; crf16 is already near-lossless for
text/edges, which is what YouTube's re-encode needs.

**Instagram downscale:** Meta's Graph API spec caps Reels at
1920px width, 25 Mbps video bitrate, 300MB file and 128kbps AAC,
and Instagram downscales to 1080x1920 for playback regardless —
so the 2160-wide master cannot be the Reel file.
`render.render_instagram_derivative` encodes **1080x1920, crf18,
20Mbps ceiling, 128k AAC, faststart** from the finished 4K
master (clean 2:1 Lanczos downscale; safe zones are fraction
based, so they hold identically). `quality.qa_instagram_derivative`
hard-gates those limits. Pipeline renders `instagram-reel.mp4`
after master QA (`pipeline.instagram_derivative_step`, recorded in
`result.json` as `instagram_derivative`) and passes the derivative
(not the master, never as a fallback) to the Instagram step;
YouTube always gets the master.

**Instagram transient retry:** every Graph/rupload step (token health,
Page derivation, refresh, duplicate scan, container create, chunk
upload, status poll, publish, permalink) retries transient network
failures — SSL EOF/reset, timeouts, HTTP 5xx/429 — up to 3 times with
2s/4s/8s backoff (`instagram._call`/`_is_transient`); one Meta
"EOF occurred in violation of protocol" must never kill a Reel
(2027-01-01). Non-transient 4xx/token/cert errors fail immediately.
`media_publish` re-checks the duplicate marker before retrying, so a
publish Meta processed but whose response died is adopted, never
double-posted.

**Thumbnails/covers** match the masters: Short cover **2160x3840**,
long thumbnail **3840x2160** (`config.THUMBNAIL_SIZES`; YouTube
recommends these, desktop/API limit 50MB, mobile 2MB, so JPEGs
target <=2MB by stepping quality down, never by shrinking the
canvas). `quality.qa_thumbnail` gates exact canvas + size.
`visuals.render_thumbnail` consumes these constants;
`pipeline.save_thumbnail_jpeg` steps JPEG quality down to <=2MB
and `thumbnail_qa`/`thumbnail_info` land in `result.json`.

**Visuals scale contract:** layout is designed in 1080-based
units multiplied by a scale factor (`config.design_scale`):
exactly **2.0** for both formats at 4K (was 1.333 at 1440p).
Every pixel constant in visuals/scene3d (fonts, padding, stroke
widths, strip heights, sprite/blur sizes, 3D raster) must go
through that factor; a bare pixel value renders at half its
intended relative size. Fraction geometry (safe zones, cover
key box) is unchanged; at 2160x3840 the union-safe Short content
box is x [151, 1728], y [599, 2515], caption bottom 2938, and
the cover key box survives the 1:1 grid crop (y 840..3000) and
4:5 feed crop (y 570..3270).

Parallelism: both formats shard scenes into **2.5s (Short) / 5s
(long)** chunks, rendered+encoded by a process pool of
`min(8, cpu)` workers (4 on the 4-vCPU GitHub runner; 6 oversubscribed and thrash-stalled Long at chunk 30/115 for 58min, so workers = vCPUs), per-chunk watchdog 240s (`SWT_CHUNK_TIMEOUT`) kills hung ffmpeg, failed chunks retry once with 2 workers, progress logged per chunk with 60s heartbeat;
`SWT_RENDER_WORKERS` overrides up to 40, `SWT_RENDER_POOL=thread`
forces threads), each ffmpeg pinned to 1 x264 thread, stream-copy
concat/mux. Memory is a real bound at 4K: measured locally,
8 workers OOM-killed inside a 6GB cell (a chunk worker + its
full-frame-blend ffmpeg peaks at roughly 0.75GB+), while
2 workers ran clean — 4 workers on the runner's 16GB keeps
headroom, and cpu*4 would oversubscribe CPU and RAM for no gain
(already true at 1440p). A chunk ffmpeg failure (e.g. OOM kill)
now fails the render instead of retrying every chunk with
threads, which only doubled memory pressure. Honest limit:
workers hide stalls and balance chunks; total CPU is the bound.

**Measured cost + GitHub 4-vCPU estimates** (local box, total
CPU-seconds extrapolated /4 vCPU — the local cell is capped at
1.5 shared CPUs/6GB, so wall times are not directly comparable;
scene mix hook/point/code/diagram, background-loop blend on):
frame render ~46ms (code) to ~177-202ms (3D-eligible scenes)
per 4K frame; a real 12.75s Short render through the chunk
pipeline cost **11.3 CPU-s per video-second at 9.0 Mbps**, a
13.95s long render **9.2 CPU-s per video-second at 7.0 Mbps**
(encode+blend alone ~8.5/7.5 CPU-s on 1s segments, of which the
blend is ~2.2/2.7 CPU-s and +39%/+88% bitrate — the 1280x720
loop upscaled to 4K, soft light streams by design). The IG
derivative of the 12.8s Short took 21.9s wall locally and
passed qa_instagram_derivative at 2.7 Mbps. Estimated render
stage on the runner, allowing 20-40% parallel inefficiency and
scene-mix variance: **Short 55s ≈ 3-5 min, master ~60-130MB**
(plus ~1 min IG derivative, ~20MB); **long 10min ≈ 25-40 min,
master ~0.5-1.0GB**; 20-min deep long ≈ 50-80 min render,
~1.0-2.0GB. TTS, QA decode and upload time are on top. Workflow timeouts are
sized for this (Short 60, long 240 min). File-size risk is not
YouTube (256GB limit) but **GitHub artifact storage**: 3 Shorts
+ up to 4 longs a week at 7-day retention is several GB stored,
against 500MB included on GitHub Free (account-wide, shared
with Packages; public-repo artifacts may be unmetered) — if
quota is hit, artifact upload fails first while publishing
itself is unaffected. Do not drop resolution/CRF or add size
caps without user approval.

## Music engine (invariant — preserve in future work)

Original composed synth bed (`scalewithtech/music.py`), free synthesis
only: seeded minor-key progression (Am-F-C-G family / synthwave variants),
detuned pads, driving syncopated synth bass, bright pluck arpeggio with
ping-pong delay, driving kick/hat/clap, risers (payoff + softer mid on
longer beds, with climbing arp ticks), outro sting. Lively neon house
feel (energetic like the reference Short): Shorts 132-140 BPM, opens on
the lift, four-on-the-floor + claps + 16th hats/arp + octave sparkle;
long-form 112-122 BPM lively but calm, opens on main, softer
four-on-the-floor + claps + 8th hats + ghosted off-16th arp. Liveliness
comes from tempo/density/brightness, not volume. Seed = visual variant
seed, so each video's key/tempo/patterns are unique but reproducible and
brand-consistent. Seamless 4-bar loops (delay tails wrap), energy arc
across loops, soft-clipped peak-normalised bed, sidechain ducking +
presence-band EQ under narration, loudnorm -14 LUFS in the final mix.
Bed volume stays modest (user choice): Short 0.12, long 0.09 before
ducking — narration clearly dominant, music as background only; do not
raise further without user approval. House voice (invariant, user chose preview C on 2027-01-01 from
BrainBite-style Kokoro auditions A-D, "exactly same" for both):
**Kokoro-82M pure am_echo, no blend** for BOTH Short and Long
(`tts_kokoro.py`, Apache-2.0, ONNX int8, offline CPU,
scene-parallel; preview C auditioned at speed 0.88 = 167 wpm,
F0 ~111Hz). Speeds: Short **0.92** (~137 speech-wpm), long **0.95** calm
(~140 speech-wpm), same exact voice (user: speed a little less,
2027-01-01). Workflows cache model+voices (~116MB,
actions/cache) and download the pinned release with sha256 checks
(continue-on-error). ANY Kokoro failure (download/model/synth) falls
back to the whole edge-tts Eric batch — never a mixed-voice video;
QA publishing accepts `voice_engine` kokoro or edge-tts only.
Pronunciation cleanup is shared (`prepare_narration`).
**Expressive narration (invariant — Short AND long, user feedback
2027-01-01 on uploaded Short UDxoj0Q9toQ: "no expression in
narration... realistic, give pauses, expressions"):** narration is
never voiced as one flat scene-long call at one speed.
`prosody.plan_narration` segments every scene into breath groups
(sentence/clause split on comma/semicolon/colon/stop/question/
exclamation/ellipsis/em-dash/[pause], breathing splits in over-long
clauses) with a natural pause after each segment sized by boundary
(long-form pauses longer), emphasis segments (**word** slower +
louder with a beat either side; negations/numbers/ALL-CAPS hook
words slow down), scene-type speeds (hook deliberate, points
energetic, trap/pitfall serious, payoff/CTA warm, code careful;
long-form spread gentler) and deterministic micro-variation so
neighbouring clauses never share an identical delivery. Kokoro
voices segment-by-segment (am_echo unchanged), trims engine padding
silence so planned pauses are exact, and returns segment timings;
captions are allocated inside speech spans only, ending before a
pause and resuming after it. The edge-tts fallback applies the same
plan as punctuation shaping (emphasis dashes, ellipsis beats, breath
commas) plus per-scene rate/pitch deltas, with timings estimated
inside the measured scene duration. `result.json` audio.prosody
records segments/planned pauses/scene speed factors. Do not revert
to whole-scene single-speed synthesis. Manual edge-tts
auditions (`eric/andrew/brian/guy/christopher`) remain via workflow
`voice` input / `--voice` / `SWT_VOICE` (precedence CLI > env >
kokoro; scheduled runs always kokoro) and bypass Kokoro.
Short narration follows the user-approved BrainBite reference
(facebook.com/share/r/1ReK26ajKY): brisk punchy numbered-list delivery,
short clauses; large bold captions with the current word highlighted.
Short scripts target the flagship 30-45s band at Kokoro am_echo
0.92: one idea, three complete beats, proof/demo and loop, concise
scripting with no filler and no rushed voice. Spoken intro is
exactly "Hi precious viewers." and the hook follows immediately,
with the bold hook/thumbnail already in frame one. Burned captions
always show; de-duplication shortens on-screen body text instead of
suppressing captions.
Long-form remains calm and pleasant — do not make it brisk.

Teaching-quality invariants (UDxoj0Q9toQ 3/10 review — do not revert):
numbered points are complete meaningful sentences (QA
`complete_numbered_points` rejects fragments, generic category/level/
focus templates, and pronoun fragments; compression happens only at
complete clause boundaries, never by stranding the last content word).
Title promises are delivered (QA `title_promise_delivered`):
comparison/choice titles teach at least two choose/when decision
criteria and name the options; how-to titles teach steps; why titles
teach a cause. Code is relevant or absent (QA `relevant_code_only` +
`relevant_code_or_visual`): no generic category/placeholder code —
without topic/canonical code, a diagram/fact scene teaches instead.
Canonical lessons match on title (curated/evergreen) so a body phrase
cannot hijack an unrelated lesson. Comment question + labelled Comment 1/2/3 come before the exact
spoken outro in both formats (QA `outro_subscribe_website` +
`clean_cta_ending`): "Thank you precious viewers for watching. Subscribe to ScaleWithTech for daily tech insights and interesting real-time facts. See you in the next video." Website scalewithtech.pages.dev and
Instagram @scalewithtech.daily are on screen + metadata only,
nothing after the exact outro — loop slogans ("Myth checked.", "Case closed.",
"Stop guessing. Start checking.") are banned filler; word count
comes from teaching. Shorts teach one idea in 30-45s estimated
(hard band), three complete beats plus proof/example/mechanism,
loop application and CTA (QA `teaching_density` +
`natural_teaching_flow` + flagship structure gate). Performance-test-types
specifically teaches load = expected peak, stress = beyond capacity,
soak = sustained hours. Regression tests:
tests/test_review_3of10_regressions.py.

Sample17 invariants (Data Fetching Caching 6.5/10 review — do not
revert): hook grammar is appearance-vs-reality ("Your Next.js data
looks fresh, but the cache is serving stale responses"), never
"is fresh while ... stale" (QA `hook_grammar_clear`); generic
template filler is banned by pattern ("Third matters/decides",
"smallest concrete case: one input", "when its guarantee matters",
"failure hides until real users arrive") — every scene teaches
concept-specific content (QA `teaching_density` +
`no_generic_filler`, both formats); the sample17-era hook preview
of the third takeaway is superseded by the sample23 ban below;
recap/hook/CTA labels never end on a modal/auxiliary/function word
("...components can" truncation, QA `no_truncated_bullets` +
teaching_density label check, render-time `complete_label` strips
them as defence in depth); when the lesson has relevant code
(topic or canonical, e.g. Next.js `fetch(..., {next:{revalidate:60,
tags:["posts"]}})`) a code scene is REQUIRED in both formats (QA
`code_example_required`), not merely allowed; visual bars never
cross text — 3D world dim hook 0.55 / point 0.65, glass-card bars
dimmed and pushed to frame edges, hook belief on a dark backdrop
panel, point panel near-opaque; the first frame is the thumbnail —
lesson title + huge hook word + belief visible at t=0 (negative
entrance starts, chrome visible), never a blank background.
Regression tests: tests/test_sample17_review_regressions.py.

Sample23 invariant (hook order — do not revert): points are taught
in order. Hook narration must not preview a later point before
point 1 — no "Third: ..." / "third point" / "point three" in the
hook (or any pre-point scene), in either format; the hook states
the belief/stakes/question only, and on-screen 1/2/3 chips are the
roadmap. Numbered point scenes run 1, 2, 3, ... in scene order,
with heading, narration lead and progress bullet agreeing. QA
`hook_no_third_preview` + `points_in_order`
(`teaching_qa.hook_preview_reasons` / `points_order_reasons`),
enforced in both script QA (via `teaching_density`) and
content/video QA (`quality.qa_script_content`). Ordinary ordinals
are not previews ("third-party", "one third of requests", "the
third request"). Regression tests:
tests/test_sample23_hook_order_regressions.py.

Topic pool (invariant): every auto run curates **200 quality
candidates** — wide trending fetch (HN 4×100 incl. a
microfrontends/microservices architecture query, dev.to 16 tags×100
incl. `microfrontends`/`microservices`, GitHub 2×100, 10 RSS×50 incl.
CNCF; parallel, ~35s budget, zero paid), scored (threshold 68),
brand-safety filtered, deduped; evergreen/curated top-up **only when
trending < 200** after the quality gate. Backup stock: 99 hand-curated
seed topics + 360 evergreen concepts across the 18 pillars × 10 angles
× 3 levels × 6 focuses = **64,800 combinations per format**.
Quality gate includes English-only (stopword/diacritic/script
heuristics on title+description), rejection of product/repo
marketing announcements without a teachable concept (canonical
lesson, strong concept match, or strong pillar relevance + teaching
framing required), and channel-voice generated titles — the source
headline is never copied (Short #7 zapflow regression). Selection
is quality-weighted random (Efraimidis-Spirakis): scheduled seed =
date+slot (reproducible, slots distinct), manual `workflow_dispatch`
rotates the drawn order by `GITHUB_RUN_NUMBER` (+ attempt) so pressing
"Run workflow" again always generates a different topic/video.
Uniqueness vs published/uploaded videos ONLY (marker/fingerprint/
topic/title; generated-but-unpublished samples/artifacts are never
duplicates and must not be excluded — manual rotation varies reruns)
advances through the drawn order; pool size + selected rank/score are
logged and in `result.json` (`topic_pool`). Explicit `--topic` stays
exact (only visual/music seed varies by run). Coding-demo days keep
demos first with the pool as fall-through.
Do not replace with a static drone or copyrighted audio, and do not
raise music volume or voice pitch/rate without user approval.

## Coding demos, calm pacing, tiered duration (invariants)

User direction (2027-01-01): long-form regularly includes coding
videos — write code from scratch on screen, then run it and show the
output. Nothing rushed: a calm, pleasant experience that earns
subscriptions. Lengthy concepts may run 15-20 minutes.

- **Coding demos** (`scalewithtech/demos.py`, 18 lessons: website
  authentication, sessionStorage vs localStorage vs cookies, JWT,
  password hashing, fetch CRUD, form validation, debounce, todo app,
  Express REST API, React hooks, array methods, async/await, error
  handling, file upload, pagination, search/filter, dark mode, rate
  limiter). Every third long-form day is a demo (`demos.is_demo_day`);
  other days draw from the 200-pool,
  uniqueness advance falls through to trending/backup candidates.
  Manual `--topic demo-...` works any day. Paid-LLM scripts never
  replace a demo.
- **Accuracy contract**: on-screen output is the actual stdout of the
  shown code. `DemoLesson.runnable_js` = shown code + minimal harness
  stubs + driver; edge snippets run after it in the same scope.
  `tests/test_coding_demos.py` executes every demo with node and
  asserts stdout equals the displayed output exactly. Never hand-edit
  output lines without re-running.
- **Demo scenes**: `demo_code` (cumulative file in a scrolling editor
  window, new block types in character-by-character at readable speed
  across ~55% of the scene, then holds; settled lines dim above) and
  `demo_output` (animated terminal or browser mock; output lines
  arrive one by one, then a breathing hold with resting cursor).
  Structure: hook → problem → plan → write blocks → re-hook → run →
  verify against plan → edge cases → pitfalls → fact → production-
  ready → checklist → exercise → warm payoff. Series: "Build It Live".
- **Calm long-form pacing** (do not speed up without user approval):
  inter-scene gap 0.65s (Shorts 0.25s), transitions 0.75s gentle
  push/wipe (Shorts 0.45s), reveals finish by ~60% of each scene so
  the settled state holds (Shorts 72%), caption phrases ≤6 words
  (Shorts 8), code typing readable with pause after output, warm
  non-pushy subscribe CTA ("warmly invited… no pressure"). Shorts
  stay punchy. Constants: `config.SCENE_GAP_BY_FORMAT`,
  `TRANSITION_SECONDS_BY_FORMAT`, `REVEAL_SPAN_BY_FORMAT`,
  `CAPTION_MAX_WORDS_BY_FORMAT`.
- **Tiered long duration** by concept complexity, never padded
  (Mapped Types 4/10 review; natural-teaching update): standard
  lessons land from grounded lesson material only —
  never filler padding to an arbitrary runtime; deep tier adds
  worked-example / trade-offs / failure-mode scenes; standard
  demos 5-8 min any tier (flagship checklist, no padding)
  (`script.DEEP_DEMO_SLUGS`). `script.duration_tier_for` decides
  deterministically; QA bounds are tier/format-aware
  (`quality.LONG_TARGET` 200-480s standard, `LONG_DEMO_TARGET`
  480-900s demo, `LONG_DEEP_TARGET` 225-900s deep lesson,
  `LONG_DEEP_DEMO_TARGET` 600-1200s deep demo).
- **Long coding = real code, domain-true** (same review): automatic
  long pool draws only code-backed topics (topic/canonical code or
  demos); script QA fails a technical long with no code scene.
  Compile-time topics (TypeScript/mapped/generic/utility) never get
  runtime filler (traffic/timeout/tenant/rollback/CPU); elaborations
  are domain-pooled. No fake "Live results" % bars — charts only
  from explicit measured percentages; type topics show the animated
  transform mock (name -> userName, Partial ?, Readonly lock).
  Flagship checklist is the default gate: Long intro is exactly
  "Hi precious viewers, welcome to ScaleWithTech, where you will get daily tech insights, JavaScript, frameworks, AI tools, and interesting real-time facts to help you grow faster." Short intro is exactly "Hi precious viewers." with no
  hook delay. Comment question + labelled Comment 1/2/3 precede
  the exact spoken outro "Thank you precious viewers for watching. Subscribe to ScaleWithTech for daily tech insights and interesting real-time facts. See you in the next video." Website/Instagram on screen +
  metadata only. Shorts are 30-45s, one
  idea, three beats, loop. Longs have 5-8 chapters, roadmap, code
  typing, before/after, mistake, fix, exercise, mid-video hook,
  end screen and thumbnail; promo Short only after Long approval.
  Hashtags max 5, selectable English captions uploaded, thumbnail
  = big <=5-word hook, SEO/playlist/AI-disclosure/not-made-for-kids
  and Instagram cover/caption gated. A generated video is only
  sent to the user when every checklist item passes; otherwise it
  is needs-improvement and neither ready nor publishable.

## 10. Procedural 3D tech scenes (invariant — both formats, every video)

User direction (2027-01-01), after reviewing a reference Reel (low-poly
3D Burj Khalifa explainer, orbiting camera, day -> sunset -> night,
diagram metaphors, no captions): *"lets do this both for short and
long — procedural 3D tech scenes inside the engine, servers, databases,
networks, code structures as low-poly 3D with orbiting camera, built in
code, free and automatic for every video"*, with better captions and
teaching than the reference.

**Engine choice: deterministic software 3D in numpy + Pillow
(`scalewithtech/scene3d.py`), not Three.js/headless Chromium.**
Headless WebGL on a GPU-less GitHub runner is software-rasterised and
frame capture alone measured ~71 ms/frame at 1080x1920 (§6), before
scene cost, plus a ~110 MB Chromium download + npm chain in both
workflows. The software renderer needs no new dependency (numpy +
Pillow already ship), is a pure function of (seed, t, progress) so
chunk-parallel rendering stays byte-stable, and costs ~47 ms/frame
locally at 1440p-class (half-resolution raster + bilinear upscale;
flat shading upscales cleanly, all text/captions remain native
1440p-class on top). A/B full-res animator frame locally: Short
68 ms with 3D vs 19 ms 2D, long 74 ms vs 23 ms — the delta is mostly
the bilinear upscale (~37 ms; nearest-neighbour measured 3 ms but
visibly pixelated, rejected; a full-frame Gaussian glow blur measured
~41 ms and is banned — glow is concentric alpha ellipses). With
chunk parallelism on 4 vCPU the added wall time is roughly +15 s on a
Short and +1.5-2 min on an 11-minute long-form — sane against the
existing schedules. Do not reintroduce per-face Python shading
(~35 ms/frame; geometry is triangulated once and shaded vectorised).

**Scene library** (mapped from topic category, keyword override):
`server` (API gateway + rack towers, blinking slots, packet arcs),
`database` (stacked-disc cylinder, query packets spiralling up),
`network` (node graph / AI layers, travelling packets), `code_city`
(tapered code tower + window-lit city), `cache` (glowing layered
slabs, fast top-layer hits, slow miss sinking), `queue` (conveyor
pipeline, moving packages), `browser` (tilted browser slab + phone,
sweeping cursor), `security` (shield + vault ring + orbit rings),
`cloud` (puffs raining data onto servers), `tower` (generic spire
fallback). Category mapping covers all 18 pillars — notably
Microfrontends → `browser` (composed UI in one shell; code-city
family) and Microservices → `network` (services as nodes; server
family), with architecture keywords (module federation, single-spa,
service mesh, saga pattern, …) overriding generic frontend/server
words. Every world: seeded city ring with twinkling windows,
ground blueprint grid, ambient particles, continuous orbiting
push-in camera (seeded direction/phase, ~0.52 rad sweep per scene),
lighting arc by video progress (dawn teal -> sunset amber -> night
neon, emissive boost, fireworks after 82% — the reference finale),
animated flow so no frame is static (freeze QA §9 still enforced).

**Integration rules (preserve):**
- Eligible scene kinds: hook, chapter (problem/plan), diagram, point,
  fact, cta — both Shorts and long-form. Code/demo_code/demo_output/
  recap/pitfall/exercise/roadmap keep the 2D living background:
  dense text/code readability wins there.
- Readability scrim over the world (dark gradient, strongest left +
  bottom), dim by kind: hook 0.55, cta 0.50, diagram 0.55,
  chapter/fact 0.60, point 0.65 (sample17: bright bars must
  never cross text). Safe zones, caption pill, chrome and
  kinetic type are unchanged and drawn on top at native resolution.
- Unique per video: seed = variant seed + scene index/kind (city,
  windows, camera direction/phase, palette accents rotate); same
  seed reproduces the same frames (test-asserted).
- Fallback: world construction or render failure disables 3D for the
  scene and renders the exact 2D path; a render never fails over 3D.
  `SWT_NO_3D=1` disables globally.
- Coverage: `tests/test_scene3d.py` (all-18-pillar + keyword mapping,
  text-dense kinds stay 2D, camera orbit/push-in, lighting arc,
  determinism, every world moves + non-blank, animator integration,
  failure fallback). Previews: `3d-preview/` beside the repo
  (silent Short + long clips + contact sheets).

## 11. Flagship cinematic animation layer (invariant — both formats)

Benchmark: the channel's reference Short (`reference-short/contact-sheet.jpg`:
black/yellow, huge kinetic STOP, tilted glass code cards with yellow
rim light, floating syntax chips at several depths, numbered glass
editor cards, streak-calendar UI mock, recap chips, glowing outro).
This layer closes the gap in the shared engine — every future Short
and long-form inherits it; never re-implement per video.

- **Depth stack**: background glass code cards are depth-layered
  (far/mid/near: size, alpha, drift amplitude and rock speed scale
  with depth) and parallax against a slow camera pan in
  `visuals.draw_background`; a near-plane foreground layer
  (`draw_foreground`) floats soft-focus glass syntax chips cropped
  by the frame edges, outside the union-safe content box, drifting
  against the pan. Floor-glow pool + narrow light streaks with hot
  cores replace broad diagonal washes.
- **Beat every 2-4s**: `visuals.beat_events` fires at 0.15s then
  every 2.8s (Shorts) / 3.6s (long, calm pacing). Each beat is a
  diagonal light sweep + dashed expanding ring (`draw_cinematic_beat`,
  alpha-capped so text wins), a scanline rake across code editors,
  and a ground ring in the 3D world (`scene3d.World3D.beat_ring`,
  same cadence). Settled holds therefore get a fresh visual event
  inside the window, on top of ambient motion (freeze QA §9).
- **Kinetic type**: hook word and point number use the `slam`
  entrance (oversize -> settle), all entrances trail a motion ghost,
  accent words carry a baked neon halo, and accent underlines are
  re-traced by a travelling glow head. Settled elements float with
  depth-scaled parallax (`draw_element` `depth`).
- **Glass material**: `visuals.glass_panel_sprite` (gradient face,
  diagonal specular sheen, accent rim light, inner hairline, baked
  drop shadow) backs bullet cards, diagram boxes, code panels,
  point panels, chips, streak calendar and demo terminal/browser
  mocks. Exact-size contract: sprite size equals the layout box
  (code panel width / safe-zone tests unchanged); text coordinates
  are unchanged, the shadow insets only bottom/right.
- **Code animation**: every code scene types lines in left-to-right
  (not only Build It Live demos), active-line pill pulses, caret
  blinks inside the reserved right pad, panel casts a faded floor
  reflection when space allows, beat scanline rakes the editor.
- **Transitions**: push/wipe keep exact endpoints and single-chrome
  restore; incoming scene punches in with centre parallax (a true
  zoom resize measured 92-199ms/frame at 1440x2560 — banned on free
  CPU), seam carries layered light glow + motion streaks.
- **3D worlds** (§10): floating glass code panels with syntax bars
  orbit the hero in every world; camera adds dolly breathing, look
  drift, gentle roll and a ~9% focal punch across the scene; stars
  fade in as the lighting arc reaches night.
- **Resolution-agnostic**: all sizes derive from `spec_scale` /
  frame fractions / aspect, nothing assumes 1440p-class; a 4K spec
  (2160x3840 / 3840x2160) renders the same scenes (test-asserted).
  Per-frame additions are pre-rendered sprites + polygons only —
  no full-frame blur/resize (banned, §10).
- **Coverage**: `tests/test_cinematic_animation.py` (beat cadence,
  glass contract, slam/ghost, foreground motion, typed code,
  transition endpoints, 3D panels/ring/camera, UHD specs,
  quarter-second settled-hold motion). Sample frames/clip:
  `animation-preview/` beside the repo.


## Flagship cinematic motion (invariant — both formats)

Flagship cinematic animation is the default, enforced by QA
(`flagship_visual_motion` in script QA and `flagship_motion_density`
in video QA), not an optional style. Every scene kind must carry a
mechanism animation (`visual_plan.py`): UI-mock story, mechanism
diagram/recap/path, typed code, terminal output, streak calendar, or
comment-choice story. Unknown or text-only scenes fail as text
slides. Cinematic beats run every 2.8s (Short) / 3.6s (Long), motion
density floors are 0.30 events/s (Short) and 0.22 events/s (Long),
and video freeze QA hard-fails longest freeze >3.0s or total freeze
>5% of runtime. Topic-specific mechanism visuals are required when
the lesson is a mechanism: autoscaling shows CPU flat at 20% against
a 70% target, queue climbing to 5,000, instances scaling 2 -> 6, and
cooldown delaying scale-in. Generic words such as "test" or "app"
never route to a fake Tests/App mock; the default is an animated
mechanism diagram. Template filler ("choose when correctness",
"simpler path", "measured cost buys nothing") is banned in narration
and on-screen text, hook grammar rejects stranded relative clauses
("services whose is safe"), and Comment 1/2/3 must be concrete
viewer choices (autoscaling: Queue / Latency / Cooldown).
Caching/CDN lessons open on the cache mechanism (user -> cache/edge
-> origin/database, hit/miss, TTL drain, invalidation) — never a
UNIQUE database table, debounce funnel, or phone/App mock; UNIQUE
language appears only in unique/constraint/identity scenes, and
debounce only for debounce lessons (cache-stampede coalescing is a
cache story). Long depth comes from the lesson's own example, code
walkthrough, pitfall consequences and checklist; generic
handover/second-year/feedback-loop elaboration templates are banned
filler, and Long length is never padded to an arbitrary runtime.
Every code scene must be complete valid syntax (balanced
braces/parens/brackets, closed strings/comments, parser-checked
where available), checklist voice count must match the on-screen
checklist count, and intro/outro are the exact standard in both
formats.

- Instagram rupload headers match Meta's documented curl exactly
  (Authorization, offset, file_size only — no explicit Content-Type /
  Content-Length), resumable containers send only documented fields
  (no share_to_feed), HTTP 400 falls back once to a fresh container
  with minimal marker caption + single-shot whole-file POST, and
  failures carry fbtrace_id/error_user_*/raw diagnostics. The
  1080x1920 derivative spec itself (<=300MB, H.264 yuv420p, AAC
  48kHz, moov-first) was verified in-spec for the 68s/41MB
  curiosity Short that hit HTTP 400 code=None; no video_url fallback
  exists without a public HTTPS media host.

## Mechanism storyboards (invariant — curiosity + coding)

Physical/real-world mechanisms animate step by step in real time
(`scalewithtech/storyboard.py`, QA `mechanism_storyboard` in script
and content QA). Camera translation is the reference: phone camera
scans a foreign sign -> OCR boxes lock onto words -> letter shapes
become characters -> meaning translates -> English morphs over the
sign in place -> downloaded language pack works offline, with the
comment question naming those steps. Named physical families
(camera, face/biometric, GPS, radio, battery, audio, display,
device, home, vehicle, body) storyboard from their authored diagram
chain; generic dashboard/App mocks ("Today 99%") are QA-rejected for
them. Thumbnails/first frames show the mechanism itself, never a
dashboard. Deleted files (sample39) storyboard likewise: file
blocks + index pointer -> delete removes the pointer -> blocks
remain marked free -> recovery scan finds them -> a new file
overwrites them. The users-database "Saved" mock renders only for
a database topic/scene — a file "index entry" never summons it —
and visual-variety QA (`visual_variety`) rejects one unrelated
generic dashboard mock filling (nearly) every visual scene.
Burned captions always show — de-duplication applies to
on-screen body text, never to the caption pill. Description/recap
sentences are never cap-trimmed into fragments ("...into one
seamless."); the complete authored sentence wins over a word cap.

## 30,000-topic catalogue (invariant)

Short selection from 2027-01-02 is anchored to the user-supplied
30,000-topic catalogue (`catalogue30k.py`, compressed exact data in
`catalogue30k_data.py`): date+slot row decides kind (exact
21,000 tech / 9,000 generic), recent trending displaces the anchor
only when similar to it and better-scored, every row passes the
per-topic QA gate, and anchors must ground in an authored lesson
or fall through the pool — never filler. Duplicates only against
published/uploaded videos.

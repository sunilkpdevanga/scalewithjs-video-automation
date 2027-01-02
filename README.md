# ScaleWithTech Video Automation

Premium, reliable automation for the **ScaleWithTech** YouTube channel:
Shorts three times a day and long-form lessons four times a week teaching
the 18 pillars: JavaScript, TypeScript, React, Next.js, microfrontends,
Node.js and backend libraries, microservices, databases, APIs, security,
testing, browser performance, DevOps & cloud, system design, AI
engineering, developer career, and interesting tech facts.

This is a from-scratch rebuild. The previous platform (a year of work) is
preserved on the `archive/scalewithjs-v1-2026-12-31` branch. This version
trades feature count for reliability: one small Python package, exactly two
GitHub Actions workflows, and quality gates that block publishing rather than
uploading a broken video.

## Honest expectations

Free GitHub-hosted CPU runners with no paid API cannot produce cinematic
neural-generated video. What this system produces instead is a premium
**motion-graphics teaching format**: kinetic typography, syntax-highlighted
code cards with line reveal, diagram and checklist cards, burned captions,
Kokoro am_echo neural voice (edge-tts fallback), loudness-normalised audio with an original ambient
music bed, branded thumbnails, chapters, and SEO metadata. By default it
spends **zero paid credits**: workflows pass no LLM keys, and the optional
paid LLM path additionally requires `ENABLE_PAID_LLM=true`. Content never
runs out: every run curates a 200-candidate quality pool (wide trending
fetch from free public sources, evergreen top-up only if trending falls
short) and weighted-randomly selects from it (see below).

## How it works

```mermaid
flowchart LR
    A[Trending topics<br/>free public sources] --> B[Script<br/>curated / evergreen]
    A2[Evergreen backup<br/>64,800 combinations/format] --> B
    B --> C[Script QA<br/>words, code syntax]
    C --> D[Voice<br/>Kokoro am_echo / edge-tts fallback]
    D --> E[Captions<br/>timed from audio]
    E --> F[Render<br/>Shorts: animated frames<br/>Long: zoom/pan + ASS captions]
    F --> G[Video QA gates<br/>ffprobe, black frames, loudness]
    G -->|pass| H[YouTube upload<br/>uniqueness gate vs uploads]
    G -->|fail| I[Artifact kept<br/>nothing published]
```

- **Content never runs out**: every run gathers a **200-candidate quality
  pool** — wide trending fetch from free public sources (Hacker News ×4
  pillar queries incl. microfrontends/microservices, dev.to ×16 tags incl.
  `microfrontends`/`microservices`, GitHub search, 10 official RSS feeds
  incl. CNCF; parallel, ~35s budget, zero paid), scored for
  relevance/recency/engagement, brand-safety filtered, deduped — then
  **quality-weighted random selection** from the 200-candidate pool
  (scheduled seed = date+slot, reproducible; manual reruns rotate by run
  number so the same video never regenerates; duplicates are checked
  against published/uploaded channel videos only — generated-but-
  unpublished samples/artifacts never count). Evergreen top-up only when
  trending < 200 after the quality gate: (1) *evergreen backup* — 360
  concept entries across the 18 pillars combinatorially expanded by
  10 angles × 3 levels × 6 focuses into **64,800 distinct combinations
  per format** (360×10×3×6; at 3 Shorts/day, 59+ years before a
  combination repeats); (2) the 99 hand-curated seed topics interleaved
  into the backup rotation. Any trending failure simply falls back — a
  job never fails for lack of a topic.
- **No repeats, ever**: every upload carries marker + content-fingerprint +
  topic tags. Before generation, published/uploaded channel videos only are checked
  (generated-but-unpublished samples/artifacts never count as duplicates)
  and a repeat
  candidate is automatically skipped for the next one; at upload time the
  gate re-checks marker, fingerprint, topic+format+angle and title
  similarity (≥85%) and refuses repeats. When a topic returns after a
  catalogue cycle it is re-taught from a new angle (mistake, interview,
  real-world, comparison, checklist, myth-busting, performance, security,
  career) with a different title and script.
- **Unique premium animation per video**: a deterministic visual variant
  (palette, glow placement, background pattern, card accent, progress
  style) is seeded by format+topic+date+slot+angle — same seed reproduces
  the same video, different seed looks visibly different, brand stays
  recognisable.
- **Continuous motion, no static holds** (shared engine, every future
  video): living background (drifting orbs/pattern, floating rocking
  glass cards, rising particles, sweeping light streaks), parallax
  float on settled elements, kinetic type, diagram/code/equalizer
  animation, and the Muse background loop screen-blended over every
  frame when present. Freeze-detection QA fails any video with a
  >4s freeze. See `docs/ENGINE.md` §9 — preserve this motion bar in
  all future engine work.
- **Procedural 3D tech worlds** (both formats, every video): hook,
  problem, mechanism, point, fact and CTA scenes render over a seeded
  low-poly 3D world (server racks, database cylinder, network graph,
  code tower/city, cache layers, queue conveyor, browser slab,
  security shield, cloud) with an orbiting push-in camera and a
  dawn → sunset → night lighting arc, mapped from topic category +
  keywords (microfrontends → browser/code-city world, microservices →
  network/server world). Deterministic software renderer (`scene3d.py`, numpy +
  Pillow, no new deps, zero paid); text/captions stay native
  native 4K (Short 2160x3840, long 3840x2160) over a readability scrim; code/demo/recap scenes keep
  the 2D background; any 3D failure falls back to 2D. `SWT_NO_3D=1`
  disables. See `docs/ENGINE.md` §10.
- **Scripts (flagship checklist default)**: Short intro is exactly
  "Hi precious viewers." with the hook immediately after and a bold
  thumbnail/hook in frame one; Shorts are 30–45s, one idea, three
  beats, real code/demo, loop. Long intro is the full "Hi precious
  viewers, welcome to ScaleWithTech."; Longs have 5–8 chapters,
  roadmap, code typing, before/after, mistake, fix, exercise,
  mid-video hook, end screen and thumbnail, with a promo Short only
  after the Long is approved. Both end thank-you → meaningful
  comment question → labelled Comment 1/2/3 → Subscribe on YouTube
  → scalewithtech.pages.dev → Instagram → "See you in the next one."
- **Quality gates** self-review every generated video against the
  flagship checklist: hook/thumbnail, real code/demo, cinematic
  motion, zero filler/fake metrics/truncation, exact intro/outro,
  watermark/4K/SEO/playlist/AI disclosure/not-made-for-kids, exact
  voice/caption match, Instagram cover/caption, and user approval
  before YouTube + Instagram publish. Any fail keeps the artifact
  as needs-improvement, blocks sending it to the user as ready,
  and blocks publish.

## Workflows (exactly two)

| Workflow | Schedule | Manual run |
| --- | --- | --- |
| `.github/workflows/shorts.yml` | Daily 02:30/07:30/13:30 UTC (08:00/13:00/19:00 IST), different topic per slot, publishes public | Render only unless *publish* is ticked |
| `.github/workflows/long-form.yml` | Mon/Wed/Fri/Sun 14:00 UTC (19:30 IST), publishes public | Render only unless *publish* is ticked |

Both run the unit tests first, then generate, upload a 7-day artifact
(4K video, thumbnail/cover, captions, script, metadata, QA report; Shorts
also the 1080x1920 Instagram Reel derivative of the 4K master), and write a job
summary. There are no push/pull-request triggers, so commits can never
accidentally publish. Set the repository variable `PAUSE_PUBLISHING=true`
to make scheduled runs render artifacts without publishing.

## Secrets and variables

| Name | Kind | Required | Purpose |
| --- | --- | --- | --- |
| `YOUTUBE_OAUTH_JSON` | secret | For publishing | JSON with `client_id`, `client_secret`, `refresh_token` for the channel owner |
| `ENABLE_PAID_LLM` | env | Optional, default **off** | Must be `true` (plus a key below) before any paid LLM call can happen; workflows never set it |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` | secret | Optional, paid | Only used locally/if you deliberately enable paid LLM; **not passed by the shipped workflows** |
| `PAUSE_PUBLISHING` | variable | Optional | `true` = scheduled runs render only |
| `EXPECTED_CHANNEL_ID` | variable/env | Optional | Channel ID guard (defaults to the ScaleWithTech channel) |

See [docs/SETUP.md](docs/SETUP.md) for how to create the YouTube OAuth
secret, and [docs/GROWTH.md](docs/GROWTH.md) for the growth/monetisation
playbook (series, retention design, cadence, metrics, policy compliance). Never commit secrets or paste them into chat/issues.

## Run locally

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# system: ffmpeg, espeak-ng, fonts-dejavu-core, nodejs

python -m scalewithtech topics                 # list the catalogue
python -m scalewithtech short --dry-run        # script + metadata only
python -m scalewithtech short --preview        # half-size test render
python -m scalewithtech short                  # full Short, no upload
python -m scalewithtech long --topic event-loop-explained
python -m scalewithtech short --publish private   # upload privately
python -m unittest discover -s tests -v
```

Useful flags: `--date YYYY-MM-DD`, `--topic SLUG`,
`--source auto|trending|backup` (default auto = 200-pool weighted draw),
`--no-trending`, `--allow-repeat` (deliberate re-publish only), `--silent`
(test audio), `--no-music`, `--no-llm`, `--voice kokoro|eric|andrew|brian|guy|christopher` (Kokoro am_echo
house voice default; edge-tts auditions, or set `SWT_VOICE`; full `*Neural`
names also accepted),
`--max-scenes N` (dev renders). Output lands in `output/short` or `output/long`:
`video.mp4`, `thumbnail.jpg`, `captions.srt`, `script.json`,
`upload-metadata.json`, `qa-report.json`, `result.json`, `pinned-comment.txt`,
and for Shorts an Instagram package (`instagram-caption.txt`, `reel-cover.jpg`;
the 9:16 master is the Reel for `@scalewithtech.daily`, auto-published by the Shorts workflow when the Instagram secrets are configured, with zero-manual token upkeep — see docs/SETUP.md section 6).

## Adding content

Topics live in `scalewithtech/topics_data.py`. See
[docs/CONTENT.md](docs/CONTENT.md) for the schema and quality bar.

## Upgrade paths

1. **Better scripts (paid, opt-in)**: set `ENABLE_PAID_LLM=true` plus
   `OPENAI_API_KEY` or `GEMINI_API_KEY` in your own environment. Output is
   schema-validated and falls back to curated scripts on any failure. The
   shipped workflows deliberately do not do this, keeping runs free.
2. **Voice**: house voice is user-chosen preview C, pure Kokoro am_echo
   exactly same both formats (Short speed 0.92, long 0.95), free and
   offline, with edge-tts Eric as automatic fallback. Manual edge
   auditions remain via the workflow `voice` choice.
3. **Richer visuals**: add diagram scene types in `visuals.py`; the render
   contract (scene base + captions + progress) stays the same.
4. **Neural video**: if budget appears, generate B-roll clips per scene with
   a video model and composite them behind the existing cards/captions.
   Keep the QA gates and duplicate marker — they are the safety net.

## Troubleshooting

- **Voice fell back**: Kokoro model/synth failed (edge-tts Eric used), or edge-tts needs outbound network.
  Check the log line `voice_engine` in `result.json`.
- **QA gate failed**: read `qa-report.json` in the artifact; the video is
  kept for inspection and nothing was published.
- **Uniqueness refused**: the episode (marker/fingerprint/topic/title)
  matches an existing upload. Scheduled runs auto-advance to a fresh topic;
  manual `--topic` runs fail with the matching video id. Pick another topic,
  or use `--allow-repeat` only for a deliberate re-publish.
- **Wrong channel error**: the OAuth refresh token belongs to a different
  channel than `EXPECTED_CHANNEL_ID`. Re-authorise as the channel owner.
- **Thumbnail/captions failed after upload**: the video exists; apply the
  saved `thumbnail.jpg` in Studio. Never re-run publish for the same day.

## Licence

MIT — see [LICENSE](LICENSE). Generated music is synthesised in code;
no copyrighted audio or imagery is used.

## Cadence and quota (read this)

3 Shorts/day + 4 long-form/week is aggressive. Quality gates, the
uniqueness gate and `PAUSE_PUBLISHING` protect the channel, but watch
retention: if analytics suffer, reduce cadence — consistency at a
sustainable quality beats volume.

**Running costs: zero by default.** Public-repo GitHub Actions standard
runners, edge-tts (espeak-ng fallback), Pillow/ffmpeg, curated/evergreen
scripts, synthesised music and free trending sources cost nothing per
video, and no paid credits or new auth tokens are needed to keep running.
The real external limits nobody can guarantee away are documented in
[docs/SETUP.md](docs/SETUP.md#running-costs--limits): YouTube Data API
daily quota (~2,110-2,160 units per publish incl. thumbnail/captions/history/playlist
scan vs 10,000/day default — a full 3-Shorts + 1-long day fits, with
graceful deferral if quota is ever hit), possible OAuth re-authorisation
if the refresh token is revoked, and platform policy changes over decades.
The design minimises all of these; it cannot abolish them.

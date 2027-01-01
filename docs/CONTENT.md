# Content guide

Topics are the product. A great topic entry produces a good Short *and* a
good long-form lesson with no other changes.

## Schema (`scalewithtech/topics_data.py`)

Each topic is a dict with:

| Field | Notes |
| --- | --- |
| `slug` | Unique kebab-case id, used in `--topic` and the duplicate marker |
| `category` | One of the 18 pillar categories, incl. `Microfrontends` and `Microservices` (drives the on-screen chip, series and playlist) |
| `title` | Teaching title, ≤ 70 chars, no clickbait |
| `hook` | One true, punchy sentence; the first two seconds of the Short |
| `points` | Exactly 4 accurate learning points, each self-contained |
| `code` | 3–8 lines; plain JavaScript must pass `node --check` |
| `language` | `javascript`, `typescript`, `jsx`, `bash`, or `sql` |
| `misconception` | The trap working developers actually fall into |
| `fact` | Interesting and verifiably true; no invented statistics |
| `sources` | 1–2 official documentation URLs, linked in the description |
| `tags` | 3–5 lowercase search tags |

## Quality bar

- **Accuracy first.** If a claim needs a number, it needs a source. Prefer
  mechanisms ("the event loop runs microtasks before timers") over stats.
- **One idea per Short.** The four points support one mental model; if a
  point needs its own video, make it its own topic.
- **Code that runs.** Smallest example that shows the idea working. No
  pseudocode in `javascript` snippets.
- **Hooks without lies.** Curiosity is fine; promising what the video does
  not deliver is not. Retention comes from clarity, not bait.
- **Evergreen over hype.** Trending topics are welcome only when they
  teach a mechanism; the script must stay accurate after the news cycle
  moves on, and must never invent statistics, versions or quotes.

## Where topics come from (never out of stock)

Selection per run: manual `--topic` override, else a **200-candidate
quality pool** with **quality-weighted random selection**. Content
stock is designed for decades, not weeks:

1. **Trending pool** (`scalewithtech/trending.py`): wide fetch of latest
   premium tech topics from free public sources — Hacker News (Algolia,
   4 pillar queries × 100, incl. a microfrontends/microservices
   architecture query), dev.to (16 tags × 100, incl. `microfrontends`
   and `microservices`), GitHub repository search (2 × 100), and 10
   official RSS feeds (Node.js, React, TypeScript, Vercel, GitHub
   Changelog, OpenAI, Cloudflare, Kubernetes, CNCF, PostgreSQL).
   Microfrontends/microservices also carry top pillar-keyword weights
   (module federation, single-spa, service mesh, saga pattern, …) and
   category hints that outrank framework/backend mentions, so an
   architecture story files under its architecture pillar. Candidates are scored (source quality, recency, pillar
   relevance, engagement, teachability; threshold 68), brand-safety
   filtered (no politics, crypto, gossip, layoffs, rumours/leaks,
   clickbait), English-only (non-English titles/descriptions rejected
   by stopword/diacritic/script heuristics), product/repo marketing
   announcements without a teachable concept rejected (a candidate
   needs a canonical lesson, a strong concept match, or strong pillar
   relevance with teaching framing — Short #7 zapflow regression),
   de-duplicated, capped at 200, and checked against
   published/uploaded videos only (published/uploaded
   fingerprint/topic/title repeats excluded; generated-but-unpublished
   samples/artifacts never count as duplicates, advancing through the
   drawn order). Selection is quality-weighted random from the
   200-candidate pool: scheduled seed = date+slot (reproducible per slot), manual
   reruns rotate by `GITHUB_RUN_NUMBER` so pressing Run again never
   regenerates the same video. Pool size, trending/top-up counts and
   selected rank/score are logged and recorded in `result.json`. The
   episode title is always generated in channel voice from the
   concept, never copied from the source headline. The episode is
   grounded only in the fetched title/summary, cites the
   source in the description, and teaches "what it is, why it matters,
   how to evaluate it, the trap". Bounded (~35s parallel budget), no
   keys, and any failure falls through to backup top-up.
2. **Evergreen backup** (`scalewithtech/evergreen.py` +
   `concepts_data.py`): 360 concept entries (definition, pitfall, fact,
   official source) across the 18 pillars (incl. Microfrontends and
   Microservices), combinatorially expanded by 10 angles × 3 levels ×
   6 focuses = **64,800 distinct combinations per format**
   (360×10×3×6). At 3 Shorts/day that is 59+ years before a combination
   repeats; long-form draws from the same space with a different
   offset. Deterministic hash permutation = no repeats within the
   space, reproducible re-runs.
3. **Curated seeds** (`topics_data.py`, schema above): the 99 hand-written
   premium topics, interleaved into the backup rotation (every fourth
   backup slot) with rotating angles per cycle.

**Uniqueness is enforced against published/uploaded channel videos
only**: marker + fingerprint + topic tags on every upload;
pre-generation check advances past repeats automatically; upload-time
gate refuses marker/fingerprint/topic+format+angle/title-similarity
repeats. Generated-but-unpublished samples/artifacts are never
duplicates and never block a topic. A returning topic always
arrives from a new angle with a new title, script and visual variant.

## Rotation

`topics.py` shuffles the curated catalogue with a fixed seed and advances
per slot; `evergreen.py` permutes the virtual catalogue by date+slot.
Shorts and long-form use different offsets. To feature a topic on a
specific day, run the workflow manually with its slug (or `--source
backup`/`trending`) instead of editing the rotation.

## Adding content

- **New curated topic**: add a dict to `topics_data.py` (schema above).
- **New evergreen concepts**: append `(name, definition, pitfall, fact)`
  tuples to a category in `concepts_data.py` — each one multiplies into
  180 new combinations. Keep definitions accurate and specific.
- **New trending source**: add a fetcher in `trending.py` (public API/RSS
  only, no auth, short timeout, clear User-Agent, respect rate limits)
  and a source-quality weight. Sources can die over the years; that is
  expected, and the backup layers cover it. Review sources yearly.

## 100-year maintainability (honest version)

No system can literally guarantee a century of external platforms. What
this design guarantees is that content stock and money are never the
reason it stops: trending sources are plural and replaceable, the
evergreen engine is fully offline and embedded, costs are zero by
default, and the code is one small stdlib-first Python package. The
human jobs that remain are small and periodic: yearly source review,
occasional OAuth re-authorisation if Google revokes the token, and
watching analytics so quality — not volume — sets the cadence.


## Coding-demo long-form (every third long day)

`scalewithtech/demos.py` holds 18 build-along lessons (authentication,
session storage, JWT, Express, React hooks, pagination, ...). Structure:
hook → problem → plan → code written from scratch block by block in the
animated editor → run it in a terminal/browser mock and read the output
→ verify against the plan → edge cases → pitfalls → checklist →
exercise → warm payoff. On-screen output is verified: tests execute the
shown code with node and assert stdout matches exactly. Standard demos
target 10-14 minutes (calm am_echo); deep demos and lengthy concepts run 12-20
minutes (tiered duration, never padded). Pacing is calm by invariant —
readable typing, pause after output, breathing room between scenes,
gentle transitions, warm subscribe CTA; Shorts stay punchy. See
docs/ENGINE.md "Coding demos, calm pacing, tiered duration".

## Teaching quality (3/10 review invariants)

Every Short and Long must teach, not merely define: complete numbered
points, title-promise delivery (comparison topics teach choose/when
decision criteria), relevant code or no code, dense Short teaching
inside 50-57s, and a Subscribe-on-YouTube + scalewithtech.page.dev
outro with Instagram follow secondary. See docs/ENGINE.md
"Teaching-quality invariants" and
tests/test_review_3of10_regressions.py. Sample17 (6.5/10) adds:
clear looks-vs-reality hook grammar, no generic template filler
("Third matters", "smallest concrete case", "guarantee matters"),
complete recap labels (never "...components can"), a required code
example whenever the lesson has relevant code (Next.js fetch
revalidate/tags), text-safe visuals (dimmed 3D/glass bars, backdrop
panels), and a first frame that already shows lesson title + hook
word + belief as the thumbnail. See
tests/test_sample17_review_regressions.py. Sample18 adds: no loop
slogan after the CTA ("Myth checked." banned) — the outro ends
Subscribe -> scalewithtech.page.dev -> Instagram, nothing after,
and word count comes from meaningful teaching only. See
tests/test_sample18_cta_regressions.py.

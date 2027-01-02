# Content guide

Topics are the product. A great topic entry produces a good Short *and* a
good long-form lesson with no other changes.

## Content mix: 70% coding / 30% generic curiosity

The kind of every scheduled slot is decided **deterministically by
date+slot** (`topics.content_kind_for`), before any pool draw — there
is no random drift to audit after the fact:

- **Shorts/Reels: exactly 70% JS/frameworks/coding + 30% generic
  tech curiosity.** In every 10-day block, nine days carry exactly
  one curiosity Short (the slot rotates evening → midday →
  morning, so generic episodes are not stuck at one time of day)
  and one day is all coding. Proof: 10 days = 21 coding / 9
  curiosity; 100 days = 210 / 90; 730 days = 1533 / 657 — exactly
  70/30. A 365-day year is 767 / 328 (within one slot of exact,
  because a year is not a whole number of 10-day blocks).
- **Long-form: mostly coding, occasional curiosity bridge —
  12.5% generic** (inside the 10-15% band). Curiosity lands on
  days 4/12/19 of every 24-day block, never on a coding-demo day
  (every 3rd day). On the Mon/Wed/Fri/Sun publish cadence the ratio
  is also exact: 12 curiosity of 96 episodes per 168 days.
- Pool draws, manual-rerun rotation (`GITHUB_RUN_NUMBER`) and the
  uniqueness advance all operate **within the slot's kind**, so
  they can change *which* topic airs but never the ratio. A manual
  `--topic` and an explicit `--source trending` override the slot
  kind deliberately; trending is not fetched on curiosity slots.
- Coding slots are genuinely coding: automatic selection draws
  only the 16 coding pillars (JavaScript, TypeScript, React,
  Next.js, Microfrontends, Node.js, Backend, Microservices,
  Databases, APIs, Security, Testing, Browser & Performance,
  DevOps & Cloud, System Design, AI Engineering). Career and
  Tech Facts seeds/concepts remain in the catalogue for manual
  `--topic` use but never fill a coding slot.

### Generic curiosity catalogue (`scalewithtech/curiosity_data.py`)

144 hand-written entries across 12 everyday domains (Phone Cameras,
Battery & Charging, Wi-Fi & Mobile Data, Apps & Accounts, Screens &
Streaming, Computers & Files, Smart Home & Wearables, Maps/Travel/
Payments, AI in Everyday Life, Privacy & Safety, Audio/Calls/
Messaging, Internet Basics; 12 each), expanded by 6 generic-safe
angles (core, common-mistake, real-world, comparison, myth-busting,
checklist) into 864 combinations. At 30% of 3 Shorts/day the
catalogue runs ~160 days before an entry returns with a new angle.
Each entry is phone-camera-bump style:

- a **curiosity question** title a non-developer would ask
  ("Why Does Your Phone Camera Stick Out?");
- a relatable everyday hook observation;
- **three complete mechanism points** (never fragments);
- one **simple tradeoff**: "choose X when ...; choose Y when ...";
- a **bridge sentence to coding**, so curiosity viewers have a
  path into the channel's coding lessons;
- the misconception (stated as its correction), one verifiable
  fact, and three **diagram/UI-mock labels** — generic episodes
  teach with a diagram scene, **never forced code**.

`topics.validate_curiosity_catalogue()` gates the catalogue (question
title, complete points, two choose/when rules, coding bridge,
complete diagram labels, no junk/filler, no invented statistics —
digits only inside technology names like 5G). Script QA adds
`curiosity_no_forced_code`, `curiosity_diagram_visual`,
`curiosity_tradeoff_taught`, `curiosity_bridge_to_coding` and
`curiosity_question_title` on top of the shared gates (complete
numbered points, title-promise delivery, no filler). Curiosity
long-form uses the same arc at calm length with a "Bridge to
coding" chapter; metadata files it under the "Tech Curiosity,
Explained" series with everyday-tech tags/hashtags, and
`result.json`/`upload-metadata.json` record `content_kind`.

**Point-heading invariant (sample22):** numbered-point headings
derive from the point itself, never from diagram labels or
checklist chips. Diagram labels are an input→mechanism→result
chain, so label 3 ("New names collide") can name the result while
point 3 teaches a different mechanism ("Adding numbers works…") —
that heading/narration mismatch failed video QA grounding on
Short22. Diagram labels stay in the diagram scene and recap chips.
Point trims must stay grounded in their heading/title, and script
QA grounding terms mirror video QA (title + headings + topic
identity, never the points themselves).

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

Selection per run: manual `--topic` override, else the slot kind
(70/30 mix above) decides the pool. Every slug the system emits is
forceable: curated, `demo-...`, curiosity base/angle slugs, and
evergreen episodes in base (`ev-deterministic-time-control`) or
full variant form
(`ev-deterministic-time-control-core-advanced-production`); an
angle encoded in the slug wins over the day's rotation angle. Coding slots use a
**200-candidate quality pool** with **quality-weighted random
selection**; curiosity slots use a 200-candidate deterministic pool
from the curiosity catalogue. Content stock is designed for
decades, not weeks:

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
   Microservices); automatic coding selection draws the 320 coding
   concepts, combinatorially expanded by 10 angles × 3 levels ×
   6 focuses = **57,600 distinct combinations per format**
   (320×10×3×6) — decades of coding slots before a combination
   repeats; long-form draws from the same space with a different
   offset. Deterministic hash permutation = no repeats within the
   space, reproducible re-runs.
3. **Curated seeds** (`topics_data.py`, schema above): the 99 hand-written
   premium topics (89 in coding pillars, interleaved into the coding
   backup rotation every fourth backup slot; Career/Tech Facts
   manual-only) with rotating angles per cycle.
4. **Curiosity catalogue** (`curiosity_data.py`, see mix section
   above): 144 generic entries × 6 angles = 864 combinations for
   curiosity slots, deterministic permutation, no repeats within a
   cycle and a new angle when an entry returns.

**Uniqueness is enforced against published/uploaded channel videos
only**: marker + fingerprint + topic tags on every upload;
pre-generation check advances past repeats automatically; upload-time
gate refuses marker/fingerprint/topic+format+angle/title-similarity
repeats. Generated-but-unpublished samples/artifacts are never
duplicates and never block a topic. A returning topic always
arrives from a new angle with a new title, script and visual variant.

## Rotation

`topics.content_kind_for` decides coding vs curiosity per date+slot
(70/30 Shorts, 12.5% long). Within coding, `topics.py` shuffles the
curated coding catalogue with a fixed seed and advances per slot;
`evergreen.py` permutes the virtual catalogue by date+slot. Within
curiosity, `topics.curiosity_pick` walks the shuffled generic
catalogue by curiosity-slot ordinal (long-form offset half a
catalogue from Shorts). To feature a topic on a specific day, run
the workflow manually with its slug (`curiosity-...` for generic
entries) or `--source backup`/`trending` instead of editing the
rotation.

## Adding content

- **New curated topic**: add a dict to `topics_data.py` (schema above).
- **New evergreen concepts**: append `(name, definition, pitfall, fact)`
  tuples to a category in `concepts_data.py` — each one multiplies into
  180 new combinations. Keep definitions accurate and specific.
- **New curiosity entry**: append a tuple to `curiosity_data.py`
  (question title, hook, 3 complete points, choose/when tradeoff,
  coding bridge, misconception, fact, 3 diagram labels, tags) and
  keep `validate_curiosity_catalogue()` clean. Each entry adds 6
  angle combinations. Mechanisms only — no invented statistics.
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
target 5-8 minutes (flagship checklist, calm am_echo, no padding); lengthy deep concepts may run longer
minutes (tiered duration, never padded). Pacing is calm by invariant —
readable typing, pause after output, breathing room between scenes,
gentle transitions, warm subscribe CTA; Shorts stay punchy. See
docs/ENGINE.md "Coding demos, calm pacing, tiered duration".

## Teaching quality (3/10 review invariants)

Generic curiosity episodes obey the same invariants, adapted: complete
numbered points, question-title promise delivered (why-titles state a
cause; comparison angles teach both choose/when rules), no filler,
diagram/UI-mock visual instead of forced code, tradeoff + bridge to
coding in every episode, and the same Subscribe + website outro.

Every Short and Long must teach, not merely define: complete numbered
points, title-promise delivery (comparison topics teach choose/when
decision criteria), relevant code or no code, dense Short teaching
inside the flagship 30-45s Short band (one idea, three beats, proof,
loop; concise scripting, never rushed voice), meaningful comment
question + labelled Comment 1/2/3 before the exact spoken outro:
"Thank you precious viewers for watching. Subscribe to ScaleWithTech for daily tech insights and interesting real-time facts. See you in the next video." Website/Instagram on screen + metadata only. See docs/ENGINE.md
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
slogan after the CTA ("Myth checked." banned) — nothing after
the exact spoken outro, and word count comes from
meaningful teaching only. See
tests/test_sample18_cta_regressions.py. Sample23 adds the
hook-order invariant: points are taught in order — hook narration
never previews a later point ("Third: ...", "third point",
"point three") before point 1, and numbered point scenes run
1, 2, 3, ... in scene order (QA `hook_no_third_preview` +
`points_in_order`, script QA via `teaching_density`). See
tests/test_sample23_hook_order_regressions.py.

## 30,000-topic catalogue (10,000 days)

User-supplied catalogue from 2027-01-02: 30,000 Short topics
(3/day x 10,000 days), exactly 21,000 tech (70%) + 9,000 generic
(30%), category + angle + production QA criteria per row, levels
deepening each cycle. Stored compressed in
`catalogue30k_data.py` (231 bases + indexed sequence, ~57KB text,
canonical SHA-256 verified) and served by `catalogue30k.py`.

- The catalogue row for date+slot is the anchor and decides the
  slot kind; exact 70/30 over every 10/100/1000/10000-day block.
- Recent trending topics are scored against the anchor: similar
  (concept/category overlap) and better (score >= 88) may displace
  it; weaker/unrelated trending cannot.
- Per-topic QA gate (`qa_gate`) plus grounding in an authored
  lesson are mandatory. Ungrounded anchors fall through the pool;
  catalogue titles are never padded into filler.
- Duplicates count only against published/uploaded videos.


## Flagship checklist (default gate)

Every generated Short and Long is self-reviewed against the flagship
checklist and is only sent to the user when every applicable item
passes; any fail means needs-improvement, not ready for review and
not publishable. Short intro is exactly "Hi precious viewers." with
the hook immediately after and a bold thumbnail/hook in frame one;
Long intro is exactly "Hi precious viewers, welcome to ScaleWithTech, where you will get daily tech insights, JavaScript, frameworks, AI tools, and interesting real-time facts to help you grow faster." Both put the comment question +
labelled Comment 1/2/3 before the exact spoken outro "Thank you precious viewers for watching. Subscribe to ScaleWithTech for daily tech insights and interesting real-time facts. See you in the next video."
Website/Instagram on screen + metadata only. Shorts are 30-45s, one idea, three beats, real code/demo,
loop. Longs have 5-8 chapters, roadmap, code typing, before/after,
mistake, fix, exercise, mid-video hook, end screen and thumbnail;
a promo Short is minted only after the Long is approved. SEO,
playlist plan, AI disclosure, not-made-for-kids, Instagram cover and
caption, watermark, 4K, exact voice/caption match and user approval
before YouTube + Instagram publish are all gated.

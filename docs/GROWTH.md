# ScaleWithTech growth playbook

Goal: grow viewers, subscribers and revenue into a large, durable company.
This document is the honest version: automation gives consistency, but
growth comes from retention, trust and compounding catalogue — not from
upload volume alone. No income is guaranteed; sequencing below is about
earning the right to each revenue layer.

## Positioning

**Promise:** tech, explained clearly — one idea per Short, one deep lesson
per long-form video, always with code you can run.
**Audience:** working and aspiring developers (JavaScript ecosystem first),
especially in India and the global English-speaking dev market.
**Channels:** YouTube `@ScaleWithTech` (home base), Instagram
`@scalewithtech.daily` (discovery + funnel to YouTube).

## Content pillars and series

| Pillar | Series | Job |
| --- | --- | --- |
| JavaScript core | JS in 60 Seconds | Search + Shorts discovery |
| Frontend | React Patterns, Next.js in Production, Microfrontends, Composed | Practitioner value, saves |
| Backend & data | Node.js Deep Dives, Backend Engineering, Database Decisions, API Design Daily | Senior signal, sponsorship fit |
| Quality & safety | Security in Practice, Testing That Pays, Web Performance Lab | Trust, share-worthiness |
| Architecture | System Design Daily, Microservices in Production, Ship It: DevOps & Cloud | Interview + senior audience |
| AI | AI Engineering, Honestly | Trend capture without hype |
| Career & facts | Developer Career Moves, Tech Facts Worth Knowing | Broad reach, comments |

Series matter: a viewer who finishes one video should have an obvious next
click (playlist), and every description/end card points there.

## Retention design (built into the generator)

- **First 2 seconds:** hook sentence, no intro/logo sting.
- **Open loop:** Shorts promise the payoff ("the trap") up front.
- **Pattern interrupts:** new visual card every ~5–8 seconds in Shorts;
  chapters + diagram/code/checklist alternation in long-form.
- **Save/share assets:** code cards and checklists viewers screenshot.
- **CTA after value:** comment question first, subscribe second, never
  before the teaching lands.
- **Titles/thumbnails:** specific promise, ≤7 thumbnail words, no lies.
  CTR from clarity beats CTR from bait over any 90-day window.

## Cadence

- **Shorts:** 3×/day at 08:00, 13:00, 19:00 IST (automated, different topic per slot).
- **Long-form:** Mon/Wed/Fri/Sun 19:30 IST, 4×/week (automated).
- **Reels:** repost Shorts to `@scalewithtech.daily` the same day (all three if you can; at minimum the 19:00 one) using
  the artifact's `instagram-caption.txt` + `reel-cover.jpg` (manual for now;
  see below). Same 9:16 master, no re-edit.
- **Community post:** 2–3×/week using `community_post` from metadata;
  pin `pinned_comment` on every upload within the first hour.
- **Human layer (non-negotiable):** reply to comments daily, one live or
  face-to-camera video a month when possible. Automation scales output;
  a person builds the brand.

This cadence is aggressive by design. Protect it with the quality gates,
the uniqueness gate (no repeat videos/content, checked only against
published/uploaded channel videos — generated-but-unpublished
samples/artifacts never count as duplicates) and `PAUSE_PUBLISHING`;
if retention or subscribers-per-1k-views fall for two straight weeks,
cut to 1–2 Shorts/day rather than lowering quality. Content supply is
not the constraint: every run quality-weighted-randomly selects from a
200-candidate pool of trending topics pulled daily from free sources
(18 pillars, incl. microfrontends/microservices), backed by 99
hand-curated seed topics and a 64,800-combination evergreen catalogue
per format (360 concepts × 10 angles × 3 levels × 6 focuses). Mind YouTube Data API quota (~2,060 units
per publish including thumbnail/captions/history scan, 10,000/day default;
a full 3-Shorts + 1-long day fits): quota errors keep the artifact and
defer publishing instead of retrying blindly. Running cost stays zero by
default — growth spend, when it comes, should be a choice (better voice,
promotion, products), never a requirement to keep publishing.

## First 90 days

**Days 1–30 — consistency + signal.** Publish on schedule, pin comments,
post every Reel, reply to everything. Do not redesign anything. Learn which
3 series get the best retention and shares.
**Days 31–60 — double down.** Shift manual topic picks toward the winning
series, remake the best Short as a long-form lesson, A/B test titles/
thumbnails on long-form (YouTube Test & Compare where available).
**Days 61–90 — package.** Category playlists build themselves (every public video is auto-filed by pillar; coding demos and Shorts get their own lists — docs/SETUP.md section 8); add a channel trailer from
best clips, first lead magnet (free cheat-sheet PDF from checklist cards),
email list capture in descriptions. Review: kill or fix the weakest series.

## Metrics that matter (weekly review, 30 minutes)

| Metric | Why | Healthy direction |
| --- | --- | --- |
| Shorts viewed-vs-swiped / retention curve | Hook quality | More viewers past 3s, replays |
| Long-form CTR | Title/thumbnail promise | Rising per series |
| Average view duration / % viewed | Teaching clarity | >40% on lessons |
| Shares + saves per 1k views | Real value signal | Rising; make more of those |
| Subscribers per 1k views | Conversion | Rising; check CTA placement |
| Returning viewers | Brand forming | Rising month over month |

Ignore vanity spikes. One video's outlier is weather; series medians are
climate. Change one variable at a time.

## A/B testing

- Long-form: alternate two title styles (mechanism vs mistake) across
  comparable topics; compare CTR + retention together, never CTR alone.
- Thumbnails: big-word vs code-card variants per series.
- Shorts hooks: question vs statement openers; compare 3-second retention.
- Keep a simple log (date, video, variant, result). After ~20 tests you
  will know your audience better than any guru.

## Monetisation roadmap (in order)

1. **YouTube Partner Programme** — first milestone; treat as validation,
   not salary. Requires original, advertiser-friendly content at scale.
2. **Affiliate/tools** — only tools genuinely used in videos, disclosed.
3. **Sponsorships** — dev-tool brands pay for trusted niche audiences;
   needs consistent views + media kit from analytics.
4. **Digital products** — cheat-sheets, interview kits, mini-courses built
   from the best-performing series. Highest margin, audience-owned.
5. **Community** — paid Discord/cohort once free community asks for more.
6. **Services/agency** — consulting, audits, sponsored builds; cash-flow
   engine while products mature. Guard the channel's trust fiercely.
7. **SaaS** — only after a repeated pain from your own audience is obvious
   and you can support it. This is the long-term company-scale layer, and
   it is earned last, not first.

A very large company is a decade-scale outcome of compounding trust,
catalogue, products and team — the daily system here is step one, and it
only works if quality and honesty compound with it.

## Policy compliance (protect the channel)

- **Original teaching value:** every video teaches a specific mechanism with
  original commentary, code and visuals — not mass-produced filler. Keep
  topic-specific substance as the catalogue grows; prune weak topics.
- **AI disclosure:** descriptions disclose AI assistance and uploads set
  `containsSyntheticMedia`. Follow YouTube's altered-content rules as they
  evolve; when in doubt, disclose more.
- **Reused content risk:** do not re-upload others' clips, music or text.
  Music here is synthesised in code; code examples are original.
- **Claims:** no invented statistics, income promises, or fake results —
  in videos, titles, or sponsor copy. This is both policy and brand.

## Instagram automation (future)

Today: manual Reel posting from the Shorts artifact (2 minutes/day, and
manual posting lets you reply to early comments). Later, the Meta Graph API
can publish Reels programmatically for a Business/Creator account linked to
a Facebook Page, with an app review and long-lived token stored as a secret.
Add it as a step inside the existing Shorts workflow — still exactly two
workflows — only after manual posting proves the funnel works.

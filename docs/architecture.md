# ScaleWithJS video automation

Goal: original English educational technology videos, generated from the
versioned one-million-idea indexed catalog, with twelve possible two-hour IST
slots per day and the zero-additional-spending guard.

## Production pipeline

1. Read confirmed ScaleWithJS YouTube upload metadata and available free
   technology-demand signals.
2. Randomly rank a bounded catalog shortlist, optionally fetch relevant
   technical documentation, and generate a new catalog-bound script.
   There is no separate technical approval step. Reject reused IDs, families,
   near-duplicate titles, unsupported visual routing and scripts with no
   catalog provenance.
3. Generate Kokoro speech, aligned word timings, persistent Blender scenes
   and original cinema art direction from 1,000 palettes.
4. Render the same timeline in four disjoint CPU frame partitions, validate
   exact frame coverage and combine them with the original narration, captions,
   watermark and ending card into a 1080 × 1920, 24 FPS master.
5. Check media integrity, visual semantics, catalog membership, narration
   digest and fresh upload history before selecting public visibility on
   the authorized YouTube channel. No private preview or regression publishes.
6. Store the upload's topic, family, digest and slot as YouTube tags for
   subsequent duplicate prevention; optionally send an email receipt.

## Cost and security

No paid generation APIs or self-hosted GPU. Owner must configure a zero
additional Actions spending budget and set
`ZERO_SPEND_BUDGET_CONFIRMED=true`. Included usage is finite and GitHub may
skip slots. Temporary intermediate artifacts are cleaned up when possible.
Never place OAuth or email credentials in the repository. Keep publication
restricted to the authorized account and main-branch, first-attempt runs.

See [catalog implementation](topic-catalog.md) and
[GitHub-hosted workflow](github-hosted-video.md) for details and limitations.

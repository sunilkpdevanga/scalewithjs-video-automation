# ScaleWithJS indexed catalog and two-hour production

## Catalog data contract

The supplied 229 MB CSV was scanned locally before integration. It has
1,000,000 distinct title strings but only 20,000 product/feature/scenario
triples (40,000 including perspective). Its original rows explicitly required
research. The compact seed manifest records the source SHA-256, source counts,
all 50 products, 20 features, 20 scenarios and both perspectives. The title
variants are intentionally not imported as independent topics.

The versioned indexed catalog replaces the combinations with 40 curated
technology domain blocks, 2,000 unique product/feature pairs, 20 operational
contexts and 25 distinct learning objectives. Each block has 25,000 addressable
IDs. All 50 supplied products are represented. `catalog_index.lookup` performs
direct ordinal lookup; the runtime never reads or sends a million-row CSV to
the model. The stable IDs and canonical keys are checked exhaustively.

| Category | Indexed candidate ideas |
|---|---:|
| Popular digital products and applications | 150,000 |
| Everyday technology | 150,000 |
| AI and emerging technology | 100,000 |
| Smartphones and hidden features | 75,000 |
| Social media and messaging | 75,000 |
| Internet, networking and connectivity | 75,000 |
| Smart gadgets and IoT | 75,000 |
| Cybersecurity and privacy | 50,000 |
| Digital payments and banking | 50,000 |
| E-commerce and online services | 50,000 |
| Software engineering and system design | 50,000 |
| Gaming and entertainment technology | 50,000 |
| Cloud computing and infrastructure | 25,000 |
| Future technology and innovations | 25,000 |
| **Total** | **1,000,000** |

The structural check establishes a million distinct normalized titles and
canonical keys, not a million independently researched, semantically unrelated
lessons. There are 40,000 broader product/feature/context families. Topic
combinations may overlap conceptually or have weak relevance. To avoid
near-repeat videos, selection and release conservatively exclude previously
published family keys as well as exact IDs, canonical keys, duplicate episode
titles and near-duplicate titles. The number of independently distinct videos
that can actually be published is consequently less than one million.

## Selection and publishing

1. Read the channel upload history and recent free YouTube demand signals.
2. Draw a fresh random pool of 320 indexed topics and rank a maximum of 24 by
   demand overlap, educational objective, practical relevance, a viral-hook
   heuristic and random diversity. No trending headline may create a topic.
3. Try a bounded subset. Fetch relevant first-party documentation where
   available and use its excerpt as context. No separate technical approval
   is required. If no relevant documentation can be verified, report that fact
   in the description, limit the narration to illustrative general mechanisms,
   and avoid unsupported product-specific claims. This is not a factual
   accuracy guarantee.
4. Generate the script using the existing local Qwen model, verify the catalog
   ID, source evidence when present, duplicate keys and narration/visual routing.
   The selected ID and canonical title are kept in the episode and the YouTube
   description. Every visual fallback samples from the same catalog; no news
   or fixed everyday-script fallback is available in the production path.
5. Render using the existing four CPU workers, persistent Blender world,
   exact spoken action timing, 1,000-theme selection, Kokoro narration,
   captions, watermark and closing tagline.
6. Revalidate the catalog membership, narration digest, same-run artifact,
   channel history, semantic/visual audit and public visibility. Tag the
   upload with its topic ID, canonical key and family key. Failed checks skip
   the video rather than substituting a non-catalog topic.

Free signals can be unavailable or quota-limited; in that case ranking uses
local criteria. Viral-hook scoring is a heuristic, not a prediction of views.
Source lookup does not certify technical accuracy or guarantee every
combination is relevant. No paid AI provider or GPU is used.

## Every two hours, zero-spend guard

The production workflow schedules twelve IST start slots daily: 00:00, 02:00,
04:00, 06:00, 08:00, 10:00, 12:00, 14:00, 16:00, 18:00, 20:00, 22:00.
GitHub may delay or skip runs; publication follows successful rendering and
verification, not the exact start time. A manual public generation is extra.

Before enabling production, configure your GitHub account Actions budget
for zero additional expenditure and enable **Stop usage when budget limit is
reached** for compute and storage. From repository Settings → Secrets and
variables → Actions → Variables set `ZERO_SPEND_BUDGET_CONFIRMED=true`.
Leave `FREE_ACTIONS_CONFIRMED` unset or true and `PAUSE_PUBLIC_SHORTS` unset
or false. A new confirmation variable is required rather than assuming an old
workflow flag confirms the new budget. The code cannot verify billing limits;
the owner must configure them in GitHub. When included usage is depleted,
GitHub stops additional usage. Twelve completed videos per day cannot be
guaranteed at zero spend on a private repository. Temporary worker artifacts
are deleted after assembly where possible, otherwise expire after one day.

## Verification

```bash
python catalog_index.py --exhaustive
python -m unittest test_catalog test_episode_generator test_slot_guard test_release_path test_scheduled_release -v
```

The exhaustive report in `catalog/integrity.json` records the measured
structural counts. The catalog tests use simulated documentation and model
responses to prove candidate compilation and release provenance without
spending API quota or publishing. They do not constitute a live million-topic
research or render test. Preview and regression workflows are private
diagnostics, never public-topic generation.

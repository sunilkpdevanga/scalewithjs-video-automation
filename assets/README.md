# Brand assets (generated once, reused forever)

Premium generated media lives here. Each asset is generated **once**
(Muse Image / Muse Video), reviewed by a human, and committed to this
folder; every workflow run then reuses the committed file. Nothing in
this folder is regenerated per video, and no paid credits are spent at
render time. If a slot is missing or invalid, the pipeline silently uses
its procedural fallback (see `scalewithtech/engine_assets.py`) — a render
never fails because an asset is absent.

## Slots

| File | Slot | Spec | Used for | Fallback if absent |
| --- | --- | --- | --- | --- |
| `intro.mp4` | `intro` | 1080×1920 (Shorts) and/or 1920×1080, 1.5–3 s, H.264, no audio (or muted), ≤ 6 s hard limit | Branded opener. Long-form: prepend. Shorts: hook first, intro sting only if it does not delay the hook | Procedural kinetic-typography hook |
| `background-loop.mp4` | `background_loop` | Seamless loop, 6–20 s, dark, low contrast, no text/faces, ≤ 60 s | Ambient plate composited under scenes at low opacity / blended with the procedural gradient | Procedural gradient + orbs + grid/dots |
| `outro.mp4` | `outro` | 2–4 s, ≤ 8 s hard limit, end-card composition with subscribe CTA space | Closing card after the CTA scene | Procedural CTA card |
| `logo.png` | `logo` | Transparent PNG, ≥ 1024×1024, square | Header mark, watermark, thumbnail corner | Procedural gradient "S" tile |
| `thumbnail-bg.png` | `thumbnail_bg` | 1280×720 (long) / 1080×1920 (Shorts cover), no baked-in text | Thumbnail background plate; headline text stays procedural for legibility/SEO variants | Procedural thumbnail background |

Alternate filenames accepted per slot are listed in
`scalewithtech/engine_assets.py` (`ASSET_SPECS`), e.g.
`background_loop.mp4`, `intro.webm`, `logo.webp`. The first **valid**
file wins; a corrupt first file does not block a valid alternate.

## Rules for committing an asset

1. **Review before commit.** Watch/read it full-size. No warped text, no
   extra logos, no faces unless deliberately approved, brand colours
   (electric cyan `#2dd4ff` → violet `#966eff` on deep navy) respected.
2. **No baked-in captions or headlines** in loops/backgrounds — text is
   rendered procedurally so it stays correct, legible and localisable.
3. **Keep files small.** Target < 8 MB per video asset (H.264, CRF 18–20,
   `yuv420p`, faststart). The repo is cloned on every workflow run.
4. **Audio:** strip it (`-an`) unless the asset is deliberately a sound
   sting; narration/music are mixed by the pipeline.
5. **Rights:** only commit media we generated or own the rights to.
   Note the source + date in the commit message.
6. **Validate locally** before committing:

   ```bash
   ffprobe -v error -show_entries stream=width,height,codec_name \
           -show_entries format=duration assets/intro.mp4
   python -c "from scalewithtech.engine_assets import available_assets; print(available_assets())"
   ```

## How the pipeline finds them

```python
from scalewithtech.engine_assets import discover_assets, asset_path

assets = discover_assets()          # {slot: BrandAsset | None}
intro = asset_path("intro")         # Path | None -> procedural fallback
```

Discovery defaults to `<repo>/assets` and can be overridden with the
`SCALEWITHTECH_ASSETS_DIR` environment variable. Validation uses
`ffprobe` when present (always, in the workflows): a file must probe
cleanly, contain a video/image stream with real dimensions, and — for
video slots — have a non-zero duration within the slot limit.

# Cinematic V3

Replace flat slides with actual animated 3D geometry, physically inspired materials, directional lighting, camera dolly and orbit shots, moving request packets, server racks and cache/database state changes. Preserve Kokoro narration and timed captions. Use original procedural assets, no paid APIs or stock footage. Prefer Blender or a lightweight real-time 3D renderer after benchmarking CPU render time. Start with a 5-second preview before full-length rendering. Use a strict render time budget and verify included Actions allowance; do not schedule or publish automatically until reviewed.

Redis storyboard: 0–5s cinematic server-room reveal; 5–15s teal packets hit cache; 15–25s cache expiry and red packet surge; 25–35s database overload; 35–45s single coordinated fetch and waiting requests; final shot recovered system with concise takeaway. Transitions should follow the data flow, not obscure the technical meaning. Captions must remain legible on mobile.

Acceptance: real depth and object motion, varied camera framing, accurate technical behavior, no static-slide fallback, no clipping, 45–60 seconds, 1080x1920 final, review before publishing. Status: Blender implementation under review. Proof mode renders 288×512 at four samples and four frames per second. It is never eligible for upload.


Use Python 3.11, FFmpeg with libass and Blender 4.3 (or bpy as in preview.yml). Run python -m unittest -v and python render.py --proof in a clean checkout. Keep paid overages blocked. Set FREE_ACTIONS_CONFIRMED to false to pause the workflow. Full renders use python render.py on a local machine with sufficient time and disk. They render 720×1280 at 24 fps before 1080×1920 delivery. Review motion, technical accuracy, voice, licensing and timing on the final MP4.

Private staging runs separately on a trusted machine with google-api-python-client and google-auth installed. Supply YT_AUTH_FILE pointing outside the repo to authorized user credentials with youtube.readonly and youtube.upload, YT_LEDGER pointing to a single persistent SQLite file, and REVIEWED_SHA256 for the exact approved MP4. Run python release.py. Reconcile any incomplete ledger row against Studio before retrying. No public visibility changes or social posts are made.

The updated cut uses an aisle fly-through, animated banking and focal length, roughness maps, coated surfaces, particle bursts and a 48 kHz procedural mix. Kokoro token times drive grouped ASS word highlights and individual SRT cues. Missing alignment blocks output. The short transition test used hand-timed reference audio. Confirm generated timing on the full episode before release.

## Full HD master

Use python master.py in a clean checkout for native 1080 × 1920 at 24 fps. The full HD path uses Blender 4.3 to evaluate meshes and camera animation, then a C++17 OpenMP CPU rasterizer for shading, planar reflections and bloom. It requires g++, FFmpeg with libass, DejaVu fonts and the Kokoro dependencies from the workflow. Use only a trusted locally generated model.bin with the internal raster executable. The default narration path uses model timestamps.

The manually timed cache-stampede take can be rendered with python master.py --reference and the exact original 48 kHz mono recording in output/voice.wav. Its hash is checked before using timing.json. Keep private recordings outside version control. Workflow dispatch uses the full director and accepts topic and speed inputs. Neither mode publishes.

## Narration-directed rendering

Run python director.py --rules content/commerce.json to build the shopping episode with Kokoro. The original take can be used with --reference and output/voice.wav. The rules match actual word timestamps. Repeated phrases should use longer contextual matches. The director writes direction.json and emits a single master at output/short.mp4 after technical checks. Human quality review remains separate.

For new subjects run python director.py --topic content/example.json --natural-duration with your own topic file containing id and scenes, where each scene is a three-item array of title, detail and spoken text. Omit --natural-duration for the standard 45–60 second workflow. For recorded speech use --audio recording.wav --words words.json with a chronological list of word, start and end objects in seconds. This path preserves recording length. Use a fresh directory via --out for every render.

Without --rules the director scores spoken phrases against the built-in scene catalog and any library entries on the topic. A library entry maps a unique shot name to an object containing tags (a list of matching phrases), path (a local, licensed video clip), title and detail. Each clip must have enough frames for all uses. An unmatched cue produces missing-scenes.json and stops before rendering. No unseen object or actor is synthesized by keyword matching. For other subjects supply corresponding footage or add scene implementations. Automatic selection, imported media and transcript accuracy need review. The uploader remains private and limited to the cache-stampede package.

## Architecture cutaways

The director matches phrases within eligible technical shots by word timestamps. It leaves product, phone and custom footage intact. Cache hits, independent reads, a shared fetch, distributed locks, load balancing, message queues and CDN delivery each have an explicit directed graph in architecture.py. The animated perspective renderer draws representative nodes and traffic paths. Node counts illustrate the mechanism and do not report production metrics.

Set architecture to false in the topic to disable automatic diagrams. For editorial control, set topology on a technical rule to hit, burst, single, lock, balance, jobs or edge. The director records selected topologies and scene boundaries in direction.json. Review routing semantics against the script before staging. An unfamiliar topic needs a corresponding graph or another visual.

## GitHub Actions

ScaleWithJS HD video renders the narration-directed Full HD version on same-repository PR changes to the pipeline or content, and on content changes pushed to main. Once the workflow is on the default branch, manual runs accept a topic filename relative to content and a Kokoro speed from 0.85 to 1.25. VIDEO_TOPIC and NARRATION_SPEED set defaults for event-driven runs. A topic can declare a rules filename relative to its own directory. Without a rules file, the catalog selects clips and diagrams by matching spoken phrases.

The director measures Kokoro timings per word. It keeps the selected pace for a body of 38 to 52 seconds in the fixed short format, adjusts out-of-range durations within bounded limits, and reserves 7.5 seconds for the narrated like, subscribe and thank-you line. Motion uses the time elapsed within each shot. The job stops if it cannot match narration, assemble the timeline, verify the media, or confirm the closing line. A successful run retains the review ZIP for one day. Check short.mp4, captions.srt, direction.json, review.json and summary.md before approval. There is no publishing step.

# ScaleWithJS video automation

Goal: original English vertical engineering Shorts, 45–60 seconds, one per day at 20:00 Asia/Kolkata.

## Pipeline
1. Select an original topic from a versioned editorial queue; reject previously published topic IDs.
2. Produce a reviewed script, scene timeline and captions.
3. Render diagrams using code and synthesize narration using a locally installed, appropriately licensed offline voice. Encode with FFmpeg at 1080x1920.
4. Validate duration, resolution, audio, captions and topic uniqueness.
5. Upload privately for initial review using YouTube Data API OAuth; public publishing remains disabled until explicitly enabled and API eligibility verified.
6. Record video ID and topic in a durable ledger to prevent duplicate uploads.

## Cost and security
No paid APIs or paid assets. Check private GitHub Actions included minutes and storage before enabling schedules; disable paid overages in account settings. Keep credentials in GitHub Actions secrets, never in source or logs. Avoid retaining large video artifacts indefinitely. Use least privilege OAuth and pinned dependencies.

## Acceptance gates
- Render and inspect first video, including narration and factual accuracy.
- Confirm voice and asset licenses.
- Verify OAuth and private upload; unverified API projects may be restricted to private uploads.
- Verify idempotency and failure handling before scheduling.
- Confirm free usage budget and explicitly authorize public publishing.

Status: architecture only; rendering and publishing are not implemented or tested yet.

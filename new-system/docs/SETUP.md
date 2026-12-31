# Setup

## 1. YouTube OAuth secret (`YOUTUBE_OAUTH_JSON`)

Publishing uses the official YouTube Data API v3 with the channel owner's
OAuth refresh token. The secret is a JSON object:

```json
{"client_id": "...", "client_secret": "...", "refresh_token": "..."}
```

To create it (one time, on your own machine — never in chat or in the repo):

1. In [Google Cloud Console](https://console.cloud.google.com/), create or
   select a project and enable **YouTube Data API v3**.
2. Configure the OAuth consent screen. If the app is in *Testing*, add the
   channel owner's Google account as a test user. Note: refresh tokens for
   testing-mode apps can expire; publishing the consent screen avoids that.
3. Create an OAuth client of type **Desktop app** and download its JSON
   outside the repository.
4. Run a local OAuth flow with scopes
   `https://www.googleapis.com/auth/youtube.upload` and
   `https://www.googleapis.com/auth/youtube.force-ssl`, signing in as the
   **ScaleWithTech channel owner**, and capture the refresh token.
5. Store the JSON as the repository Actions secret `YOUTUBE_OAUTH_JSON`
   (Settings → Secrets and variables → Actions), e.g. with GitHub CLI:
   `gh secret set YOUTUBE_OAUTH_JSON < oauth.json` from a trusted machine.

The uploader verifies the signed-in channel ID against
`EXPECTED_CHANNEL_ID` (default: the ScaleWithTech channel) before uploading,
so a wrong-account token fails safely instead of posting elsewhere.

## 2. Paid LLM keys (optional, off by default — zero-cost guarantee)

The shipped workflows pass **no** LLM keys and never set
`ENABLE_PAID_LLM`, so scheduled/manual runs cannot spend API credits.
Curated/evergreen/trending-grounded scripts are used. Only if you
deliberately want paid script generation in your own environment: set
`ENABLE_PAID_LLM=true` plus `OPENAI_API_KEY` or `GEMINI_API_KEY`. A key
alone, without the explicit enable flag, is ignored by the code.

## 3. Pause switch

Set repository variable `PAUSE_PUBLISHING=true` to stop scheduled public
publishing while keeping daily renders as artifacts. Remove it (or set
`false`) to resume.

## 4. First run checklist

1. Actions → **ScaleWithTech Shorts** → Run workflow (publish unticked).
   Download the artifact and watch the video end to end.
2. Run again with *publish* ticked and visibility **private**. Check the
   video, thumbnail, captions and description in YouTube Studio.
3. Delete the private test video (or keep it private), then let the
   schedule take over. Remember the duplicate marker: re-publishing the
   same day/topic is intentionally blocked.

## Running costs & limits

**Default cost per video: zero.** Every component is free:

| Component | Cost |
| --- | --- |
| GitHub Actions (public repo, standard runners) | Free, unlimited minutes for public repositories |
| Scripts (curated / evergreen / trending-grounded) | Free; paid LLM is off unless you explicitly enable it |
| Trending sources (HN, dev.to, GitHub search, RSS) | Free public APIs/feeds, no keys |
| Voice (edge-tts, espeak-ng fallback) | Free |
| Rendering (Pillow + ffmpeg), music (synthesised) | Free |
| YouTube upload (Data API v3) | Free within daily quota (below) |

No credits, subscriptions or new auth tokens are needed to keep the jobs
running. Keep the repository **public**: private-repo Actions minutes are
metered and would eventually cost money at this cadence.

**Honest limits** — nobody can promise "no limitations for 100 years";
these are the external ones, and how the design handles each:

1. **YouTube Data API quota** (default 10,000 units/day, resets midnight
   Pacific). Estimated cost per publish: `videos.insert` ~1,600 +
   `thumbnails.set` ~50 + `captions.insert` ~400 + uniqueness history scan
   ~9 (capped at 200 uploads, fetched once per run) ≈ **2,060 units**. A
   full day (3 Shorts + 1 long-form) ≈ 8,240 units — inside the default
   quota, with headroom. If quota is ever exhausted (other API use,
   retries), the pipeline keeps the artifact, reports clearly, and never
   retries the insert blindly; publish manually after reset or request a
   free quota increase (Google Cloud Console → APIs & Services → YouTube
   Data API v3 → Quotas; audit form explaining legitimate publishing use).
   Separately, YouTube may apply a channel upload limit; same handling.
2. **OAuth refresh token** (`YOUTUBE_OAUTH_JSON`): normally long-lived and
   self-refreshing — no new tokens needed. It can be revoked if the Google
   password changes, access is withdrawn, the consent screen stays in
   Testing mode, or the token is unused for a long period. Fix is a
   one-time re-authorisation (section 1); renders keep working meanwhile.
3. **Free-source drift**: trending feeds/APIs and edge-tts are free public
   services whose endpoints or policies can change over years. Multiple
   independent sources plus the fully offline evergreen backup mean the
   job still publishes; a yearly human review of sources is recommended.
4. **Platform policy**: GitHub, YouTube and Instagram terms can change
   over decades. Nothing in the design depends on loopholes: official
   APIs, public RSS, original teaching content, AI disclosure.

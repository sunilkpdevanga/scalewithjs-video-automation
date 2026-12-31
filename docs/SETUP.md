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

## 2. Instagram Reels dual-publish (`IG_USER_ID` + `IG_ACCESS_TOKEN`)

Every public Short is also published as a Reel on **@scalewithtech.daily**
by the GitHub Shorts workflow, using Meta's official Graph API resumable
upload. This is optional: until the two secrets below exist, runs report
`Instagram: skipped — secrets not configured` in the job summary and
YouTube publishing is completely unaffected. Private/unlisted/manual
preview runs never publish to Instagram (Reels have no private mode);
Instagram publishes only alongside a public YouTube release.

**Where the credentials live:** only in GitHub repository secrets, used
only by the Shorts workflow in GitHub Actions. They are never in code,
never in chat, and Instagram is **not** linked to Muse or any other
tool — no connector is involved anywhere in this design.

### From-scratch setup (one time, ~30 minutes)

Starting point: @scalewithtech.daily exists, but there is **no Facebook
Page yet**. The Graph API content-publishing flow requires a
professional Instagram account linked to a Facebook Page.

1. **Create the Facebook Page.** Go to
   [facebook.com/pages/create](https://www.facebook.com/pages/create),
   name it **ScaleWithTech**, pick a category such as *Education* or
   *Science & Technology*, and finish the wizard (bio/photo optional).
2. **Switch Instagram to a professional account.** In the Instagram app:
   profile → ☰ → **Settings and privacy → Account type and tools →
   Switch to professional account** → choose **Creator** (or Business)
   and a category. (Skip if already professional.)
3. **Link Instagram to the Page.** In
   [Meta Accounts Centre](https://accountscenter.facebook.com/):
   **Profiles** → add/confirm both the Page and @scalewithtech.daily in
   the same Accounts Centre. Alternatively on Facebook: Page →
   **Settings → Linked accounts → Instagram → Connect account** and sign
   in as @scalewithtech.daily. Verify the Page shows the Instagram
   account as linked.
4. **Create a free Meta developer app.** Go to
   [developers.facebook.com](https://developers.facebook.com/) →
   **My Apps → Create App**. Choose the **Business** app type (or
   *Other* if Business is not offered), name it e.g. `ScaleWithTech
   Publisher`, and create it. In the app dashboard, **Add product →
   Instagram Graph API** (set up). Keep the app in **Development mode**;
   make sure your Facebook account has an Admin role on the app
   (**App roles → Roles**). Publishing to your own account with an
   app-role user works in development mode; if Meta ever asks for App
   Review for `instagram_content_publish`, submit it explaining
   first-party scheduled publishing — do not work around it.
5. **Generate a user access token.** Open the
   [Graph API Explorer](https://developers.facebook.com/tools/explorer/),
   select your app (top-right dropdown), click **Get User Access
   Token**, tick these permissions, and generate:
   `instagram_basic`, `instagram_content_publish`, `pages_show_list`,
   `pages_read_engagement`. Sign in as the Facebook account that admins
   the Page and approve. This token is short-lived (~1–2 hours) — next
   step exchanges it.
6. **Exchange for a long-lived token (60 days).** You need the app ID
   and app secret from **App settings → Basic**. On your own machine
   (never in chat):
   `GET https://graph.facebook.com/v23.0/oauth/access_token?grant_type=fb_exchange_token&client_id=<APP_ID>&client_secret=<APP_SECRET>&fb_exchange_token=<SHORT_LIVED_TOKEN>`
   (paste into a browser or use curl). The JSON response contains
   `access_token` (the long-lived token) and `expires_in` (seconds,
   ~5,184,000 = 60 days). Note the expiry date — you will store it as a
   repository *variable* in step 8 and set a calendar reminder.
7. **Find the Instagram user ID.** In Graph API Explorer with the
   long-lived token: `GET /me/accounts` → find the ScaleWithTech Page
   and copy its `id`. Then
   `GET /<PAGE_ID>?fields=instagram_business_account` → the returned
   `instagram_business_account.id` is your `IG_USER_ID` (a long number,
   not the @handle).
8. **Add the GitHub secrets.** In the repository: **Settings → Secrets
   and variables → Actions → New repository secret**, twice:
   - `IG_ACCESS_TOKEN` = the long-lived token from step 6
   - `IG_USER_ID` = the numeric ID from step 7

   Also add a repository **variable** (same screen, *Variables* tab):
   `IG_TOKEN_EXPIRES_AT` = the expiry date from step 6 (e.g.
   `2027-03-01`). Optional: `IG_APP_ID` + `IG_APP_SECRET` secrets enable
   an automatic refresh *attempt* when expiry is near (see below);
   without them, rotation is fully manual. Secrets live only in GitHub
   — never commit them, never paste them into chat or Muse.

### Token refresh and expiry (read this — it is the main upkeep)

Long-lived tokens expire after ~60 days. There is no way around a
human touching this periodically:

- **Calendar reminder:** set one for **50 days** after each rotation.
- **Manual rotation:** repeat steps 5–6 (generate a fresh short-lived
  token in Graph API Explorer, exchange it), then update the
  `IG_ACCESS_TOKEN` secret and the `IG_TOKEN_EXPIRES_AT` variable.
  Refresh must happen **before** expiry; an already-expired token
  cannot be exchanged and you start again from step 5.
- **Automatic attempt (optional):** if `IG_APP_ID`/`IG_APP_SECRET`
  secrets are set and `IG_TOKEN_EXPIRES_AT` is within 7 days, the
  workflow attempts an `fb_exchange_token` refresh and uses the fresh
  token for that run, logging a warning. **Actions cannot write the
  refreshed token back into GitHub secrets** (that would need an extra
  personal access token with secrets-write permission — deliberately
  not used), so manual rotation is still required.
- **Warning:** with `IG_TOKEN_EXPIRES_AT` set, every run inside the
  last 7 days logs `IG_ACCESS_TOKEN expires in … days` and the job
  summary/result carry the warning.
- **On expiry:** Instagram reports `failed` in the job summary with
  "Instagram access token expired or invalid … update the
  IG_ACCESS_TOKEN secret". YouTube publishing, rendering and artifacts
  are unaffected; missed Reels are not backfilled automatically (the
  duplicate guard keys on each episode's marker, so a deliberate manual
  re-run of the same slot is safe once the token is rotated).

### How publishing behaves

- **Duplicate guard:** before uploading, recent @scalewithtech.daily
  captions are searched for the episode marker (`swt-short-…`, embedded
  subtly at the end of every caption). Found → skipped, never re-posted.
- **Cover:** the Reel cover is designed to survive the profile-grid
  centre crop. The API `cover_url` parameter is only sent when a public
  HTTPS cover URL is configured (`IG_COVER_URL`); otherwise Instagram
  picks a frame. The local `reel-cover.jpg` artifact cannot be a
  `cover_url` (Graph fetches it server-side).
- **Rate limit:** Meta caps content publishing at **25 posts per 24
  hours** per Instagram account. At 3 Shorts/day this is never the
  bottleneck unless many manual re-runs pile up; a rate-limit response
  is reported in the summary and the next slot proceeds normally.
- **API version:** pinned to Graph `v23.0` in `instagram.py`; override
  with the `IG_GRAPH_API_VERSION` variable when Meta deprecates it
  (versions live ~2 years — check Meta for Developers at rotation time).

### Instagram troubleshooting

| Symptom in job summary | Likely cause / fix |
| --- | --- |
| `skipped — secrets not configured` | `IG_USER_ID`/`IG_ACCESS_TOKEN` secrets missing (step 8) |
| `token expired or invalid` (code 190) | 60-day expiry or revoked token: rotate (steps 5–6, 8) |
| Permission error (code 10/200) | Missing `instagram_content_publish`, app not in development mode with your account as app admin, or App Review required |
| "not a professional account" / no IG account found | Steps 2–3 not done: Creator/Business account linked to the Page in Accounts Centre |
| Container `error` after upload | Video spec rejected (must be MP4/H.264, 9:16, ≤60s for this pipeline's Shorts — normally fine); check the artifact plays |
| Rate limit | 25 posts/24h cap hit; wait, next slot retries a fresh episode |
| Published on YouTube, `skipped` on Instagram | Expected for private/unlisted/manual-preview runs; public runs dual-publish |

**Honest limit:** this Graph API path is implemented against Meta's
documented resumable-upload contract and covered by fake-opener tests,
but it is **untested against the real API** until the secrets above
exist and a first public run goes through. Watch the first run's job
summary end to end.

## 3. Paid LLM keys (optional, off by default — zero-cost guarantee)

The shipped workflows pass **no** LLM keys and never set
`ENABLE_PAID_LLM`, so scheduled/manual runs cannot spend API credits.
Curated/evergreen/trending-grounded scripts are used. Only if you
deliberately want paid script generation in your own environment: set
`ENABLE_PAID_LLM=true` plus `OPENAI_API_KEY` or `GEMINI_API_KEY`. A key
alone, without the explicit enable flag, is ignored by the code.

## 4. Pause switch

Set repository variable `PAUSE_PUBLISHING=true` to stop scheduled public
publishing while keeping daily renders as artifacts. Remove it (or set
`false`) to resume.

## 5. First run checklist

1. Actions → **ScaleWithTech Shorts** → Run workflow (publish unticked).
   Download the artifact and watch the video end to end.
2. Run again with *publish* ticked and visibility **private**. Check the
   video, thumbnail, captions and description in YouTube Studio. The
   job summary should show `Instagram: skipped` (private runs never
   publish a Reel).
3. Delete the private test video (or keep it private), then let the
   schedule take over. On the first **public** run, verify both lines
   in the job summary: the YouTube URL and `Instagram: published` with
   the Reel permalink (once section 2 secrets exist). Remember the duplicate marker: re-publishing the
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
3. **Instagram token** (`IG_ACCESS_TOKEN`): long-lived tokens expire
   every ~60 days and only a human can rotate the GitHub secret
   (section 2). Expiry degrades Instagram only — YouTube and renders
   continue, and the job summary says exactly what to rotate.
4. **Free-source drift**: trending feeds/APIs and edge-tts are free public
   services whose endpoints or policies can change over years. Multiple
   independent sources plus the fully offline evergreen backup mean the
   job still publishes; a yearly human review of sources is recommended.
5. **Platform policy**: GitHub, YouTube and Instagram terms can change
   over decades. Nothing in the design depends on loopholes: official
   APIs, public RSS, original teaching content, AI disclosure.

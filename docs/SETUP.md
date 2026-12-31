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

**No rotation, ever, in normal operation:** the refresh token mints a
fresh access token automatically on every run and does not expire while
it is used regularly (this pipeline uses it daily) and the OAuth consent
screen is **published** (not left in Testing mode — publish it in Google
Cloud Console → APIs & Services → OAuth consent screen). Every publish
run health-checks the token first and reports `youtube_token_health` in
`result.json`; only if Google reports it **revoked** (password change,
access withdrawn, Testing-mode expiry, very long disuse) does the job
summary warn, and the one manual fix is repeating the authorisation
above once. See section 6.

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
   `access_token` (the long-lived *user* token) and `expires_in`
   (seconds, ~5,184,000 = 60 days).
7. **Prefer the non-expiring Page token.** A Page access token minted
   from a long-lived user token **does not expire**, which ends the
   60-day rotation cycle. In Graph API Explorer with the long-lived
   user token: `GET /me/accounts?fields=id,name,access_token,instagram_business_account`
   → find the ScaleWithTech Page; its `access_token` is the token to
   store as `IG_ACCESS_TOKEN`, its `id` is the Page ID, and its
   `instagram_business_account.id` is your `IG_USER_ID` (a long number,
   not the @handle). If you store the 60-day user token instead, the
   workflow derives the Page token itself on the next public run and,
   with `GH_SECRETS_PAT` configured (section 6), writes it back to the
   secret automatically.
8. **Add the GitHub secrets.** In the repository: **Settings → Secrets
   and variables → Actions → New repository secret**:
   - `IG_ACCESS_TOKEN` = the Page token from step 7 (preferred) or the
     long-lived user token from step 6
   - `IG_USER_ID` = the numeric ID from step 7
   - `IG_APP_ID` + `IG_APP_SECRET` = from App settings → Basic; these
     enable the `debug_token` health check and automatic exchange
     before expiry (section 6)
   - `GH_SECRETS_PAT` = optional but recommended for fully automatic
     secret rotation (section 6)

   Optional repository **variables** (same screen, *Variables* tab):
   `IG_PAGE_ID` = the Page ID (disambiguates Page-token derivation if
   the account admins several Pages) and `IG_TOKEN_EXPIRES_AT` = expiry
   date if you stored a 60-day user token (fallback signal; kept in
   sync automatically when the PAT can write variables). Secrets live
   only in GitHub — never commit them, never paste them into chat or
   Muse.

### Token refresh and expiry (automatic — see section 6)

With the Page token stored (step 7), there is **no expiry and no
rotation**: the token does not expire, and every run's health check
confirms it (`IG token: non-expiring Page token` in the job summary).

If a 60-day user token is stored instead, the workflow still handles
upkeep by itself on every public Short run, before uploading:

1. **Health check** via `debug_token` (needs `IG_APP_ID`/`IG_APP_SECRET`;
   otherwise `GET /me` + the `IG_TOKEN_EXPIRES_AT` variable).
2. **Page-token upgrade:** derives the non-expiring Page token from
   `/me/accounts` and uses it immediately.
3. **Auto-exchange:** if expiry is within **10 days**, exchanges the
   token (`fb_exchange_token`) and derives a Page token from the fresh
   user token.
4. **Write-back:** with `GH_SECRETS_PAT` set, the resulting token is
   written back to the `IG_ACCESS_TOKEN` secret automatically
   (libsodium sealed box, GitHub REST API) and `IG_TOKEN_EXPIRES_AT`
   synced. Without the PAT, the fresh token serves that run only and
   the summary warns — add the PAT (section 6) or rotate manually
   before expiry.

**On expiry/revocation:** Instagram reports `failed` in the job summary
with a clear reason. YouTube publishing, rendering and artifacts are
unaffected; missed Reels are not backfilled automatically (the
duplicate guard keys on each episode's marker, so a deliberate manual
re-run of the same slot is safe once the token is fixed).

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
| `token expired or invalid` (code 190) | Revoked token, or a 60-day user token that expired before auto-refresh could run: redo steps 5–8, storing the Page token; check `IG_APP_ID`/`IG_APP_SECRET`/`GH_SECRETS_PAT` (section 6) |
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

## 6. Zero-manual token upkeep (auto-refresh for everything)

Goal: nobody touches tokens again after one-time setup. What happens
automatically, what never expires, and the only manual cases:

| Credential | Expiry | Automatic behaviour |
| --- | --- | --- |
| `YOUTUBE_OAUTH_JSON` refresh token | **Never**, while used regularly + consent screen published | Fresh access token minted every run; health-checked before publishing; summary warns only if revoked |
| `IG_ACCESS_TOKEN` as **Page token** (preferred) | **Never** | Health-checked via `debug_token` every public Short run; nothing to rotate |
| `IG_ACCESS_TOKEN` as 60-day user token | ~60 days | Auto-upgraded to the Page token on the next run; auto-exchanged within 10 days of expiry (`IG_APP_ID`/`IG_APP_SECRET`); written back to the secret when `GH_SECRETS_PAT` is set |
| `GH_SECRETS_PAT` (optional) | **Never**, if created with no expiration | Only used to write refreshed IG tokens back to repo secrets/variables |
| `IG_APP_ID` / `IG_APP_SECRET` | Never (until reset in Meta app settings) | Enable `debug_token` health checks + `fb_exchange_token` refresh |

### Optional but recommended: `GH_SECRETS_PAT`

The default `GITHUB_TOKEN` in Actions cannot write repository secrets,
so fully automatic write-back needs one extra free credential:

1. GitHub → Settings → Developer settings → **Fine-grained personal
   access tokens** → Generate new token.
2. **Resource owner:** the repo owner. **Repository access:** *Only
   select repositories* → this repository only.
3. **Permissions:** Repository permissions → **Secrets: Read and
   write**; optionally **Variables: Read and write** (keeps
   `IG_TOKEN_EXPIRES_AT` in sync). Nothing else.
4. **Expiration:** *No expiration* (so the PAT itself never needs
   rotating). Name it e.g. `scalewithtech-secret-rotation`.
5. Store it as the repository secret `GH_SECRETS_PAT`. Never commit it
   or paste it into chat.

Scope is deliberately minimal: this one repository, secrets/variables
only — it cannot read code, push, or touch other repos. Secret values
are encrypted client-side with libsodium sealed boxes (PyNaCl, pinned
in `requirements.txt`) before being sent to the GitHub API; values and
the PAT are never logged or shown in summaries.

Without the PAT everything still works: refresh/upgrade happens for
the current run and the summary explains that persistence is manual.
With it, rotation is fully hands-off.

### The only manual cases left

No automation can survive these; each is a one-time re-setup, and the
job summary says exactly which one happened:

- **Revocation:** Google/Meta access withdrawn, account password
  changed (can revoke tokens), app secret reset, or the Facebook Page
  / Instagram link removed. Fix: repeat section 1 (YouTube) or
  section 2 steps 5–8 (Instagram) once.
- **Policy/platform change:** Meta or Google changes API terms, app
  review requirements, or token rules; Graph API version deprecation
  (bump `IG_GRAPH_API_VERSION`, ~every 2 years).
- **Long total disuse:** refresh tokens can lapse after many months
  unused — irrelevant while the schedule runs daily.

In all cases rendering continues, artifacts are kept, the other
platform still publishes, and nothing fails silently.

## 7. Owner email notifications (`GMAIL_APP_PASSWORD`, `MAIL_FROM`, `MAIL_TO`)

Both workflows email the owner at two moments, for every video:

1. **After generation completes** (render + QA done, before
   publishing): title, format, topic/source, duration, QA verdict,
   workflow-run link and artifact name.
2. **After YouTube publishing succeeds**: the same details plus the
   **YouTube link**, visibility, and — for Shorts — the Instagram
   status and Reel permalink when available.

Mail is sent over Gmail SMTP (`smtp.gmail.com:465`, implicit TLS)
from the shared pipeline (`scalewithtech/notify.py`), so Shorts and
long-form behave identically. It is **fail-soft**: a mail failure
never fails generation or publishing; each attempt's outcome
(`sent` / `skipped` / `failed` + reason) is recorded under
`email_notifications` in `result.json` and shown in the job summary.

### One-time setup

1. **Create a Gmail App Password** for the sending Google account:
   Google Account → Security → 2-Step Verification (must be on) →
   **App passwords** → create one named e.g. `ScaleWithTech Actions`.
   Google shows a 16-character password (spaces are cosmetic and are
   stripped automatically). This is *not* the account password and
   can be revoked independently.
2. **Add the repository secret** (Settings → Secrets and variables →
   Actions → *Secrets* tab → New repository secret):
   - `GMAIL_APP_PASSWORD` = the app password from step 1.
     (This secret may already exist from the earlier platform — if
     so, nothing to add, as long as it is still valid for the
     sending account.)
3. **Addresses (optional — defaults already set).** Sender and
   recipient both default to **sunilkpdevanga@gmail.com**, so with
   only the `GMAIL_APP_PASSWORD` secret in place, notifications mail
   that inbox from itself. To use different addresses, add (same
   screen, *Variables* tab — or as secrets if you prefer; the
   workflows accept either):
   - `MAIL_FROM` = the Gmail address that owns the app password
     (Gmail requires the sender to be that account or a verified
     alias).
   - `MAIL_TO` = where notifications should land.
   - Either one may be omitted: the other is then used for both
     sender and recipient (mailing yourself).

Until `GMAIL_APP_PASSWORD` exists, runs simply report
`Email (generated): skipped — … not configured` in the summary and
everything else proceeds normally. The password itself is never
hardcoded anywhere — only the default address above is.

**Notes:** the app password lives only in GitHub secrets — never in
code, chat, `result.json` or summaries (the recipient is masked
there). Gmail's free sending limits (~500 recipients/day) are far
above this pipeline's maximum of 8 mails/day. If the Google account
password changes or the app password is revoked, mail reports
`failed` with the SMTP error while videos keep publishing; fix by
creating a fresh app password and updating the secret.

## 8. Automatic YouTube playlists (no setup needed)

Every **public** publish is filed into a playlist automatically, so
videos are never scattered. Playlists are created (public, with a
channel/website description) on first use and reused after that;
nothing to configure.

| Video | Playlist(s) |
| --- | --- |
| Long-form | Its category list — e.g. `JavaScript \| ScaleWithTech`, `React \| ScaleWithTech`, `Node.js & Backend \| ScaleWithTech` (Node.js/Backend/APIs grouped), `System Design \| ScaleWithTech`, `AI Engineering \| ScaleWithTech`; all 18 pillars are mapped |
| Coding-demo long-form | Its category list **plus** `Coding Demos \| ScaleWithTech` |
| Short | `Shorts \| ScaleWithTech` |

Private/unlisted previews are never filed. A cheap duplicate check
(`playlistItems.list` filtered by video, ~1 unit) prevents double
inserts, so re-runs/backfills are safe. Playlist failure is fail-soft:
the video stays published, and the status (with playlist links) is
reported in `result.json`, the job summary and the publish email.
Opt out with repo variable `SWT_PLAYLISTS=0` (all) or
`SWT_SHORTS_PLAYLIST=0` (Shorts only) if ever needed.

Quota: `playlists.list` ~1 unit once per run, `playlists.insert`
~50 (first use only), `playlistItems.insert` ~50 per playlist —
about **52 units per Short** and **52-102 per long-form** on top of
the upload cost below.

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
   ~9 (capped at 200 uploads, fetched once per run) + automatic
   playlist filing ~52-102 (section 8) ≈ **2,110-2,160 units**. A
   full day (3 Shorts + 1 long-form) ≈ 8,500 units — inside the default
   quota, with headroom. If quota is ever exhausted (other API use,
   retries), the pipeline keeps the artifact, reports clearly, and never
   retries the insert blindly; publish manually after reset or request a
   free quota increase (Google Cloud Console → APIs & Services → YouTube
   Data API v3 → Quotas; audit form explaining legitimate publishing use).
   Separately, YouTube may apply a channel upload limit; same handling.
2. **OAuth refresh token** (`YOUTUBE_OAUTH_JSON`): self-refreshing and
   non-expiring while used regularly with a published consent screen —
   no rotation (section 6). It can be revoked if the Google password
   changes, access is withdrawn, the consent screen stays in Testing
   mode, or the token is unused for a long period. Fix is a one-time
   re-authorisation (section 1); renders and Instagram keep working.
3. **Instagram token** (`IG_ACCESS_TOKEN`): stored as a Page token it
   never expires; stored as a 60-day user token it is auto-upgraded /
   auto-exchanged and written back to the secret when `GH_SECRETS_PAT`
   is configured (section 6). Only revocation or policy change needs a
   human, and expiry degrades Instagram only — YouTube and renders
   continue, with the exact fix in the job summary.
4. **Free-source drift**: trending feeds/APIs and edge-tts are free public
   services whose endpoints or policies can change over years. Multiple
   independent sources plus the fully offline evergreen backup mean the
   job still publishes; a yearly human review of sources is recommended.
5. **Platform policy**: GitHub, YouTube and Instagram terms can change
   over decades. Nothing in the design depends on loopholes: official
   APIs, public RSS, original teaching content, AI disclosure.

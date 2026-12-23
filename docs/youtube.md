# Upload a reviewed Short privately

The ScaleWithJS HD video workflow defaults to rendering. Only a manual upload-private dispatch on main can use the channel credential. Pushes and pull requests cannot upload. The private uploader currently accepts the cache-stampede editorial package only.

## One-time authorization

1. In Google Cloud enable YouTube Data API v3 for your project. Configure Google Auth Platform and add your Google account as a test user if the app is in testing. Create a Desktop app OAuth client and download the JSON outside your repository.
2. From a trusted checkout of main on your own machine, sign in with GitHub CLI as an administrator of sunilkpdevanga/scalewithjs-video-automation. Use Python 3.11 or newer.
3. Run the commands below and choose @scalewithjs in the browser. The helper checks the channel ID and passes the offline authorization to GitHub CLI through stdin. It sets the repository Actions secret YOUTUBE_OAUTH_JSON. Never send the JSON or token in chat or commit it.

```sh
gh auth login
python3 -m venv .venv
.venv/bin/python -m pip install google-auth-oauthlib google-api-python-client
.venv/bin/python authorize_youtube.py /absolute/path/to/client_secret.json
```

## Each reviewed video

Open Actions, ScaleWithJS HD video, Run workflow. Select main. Use check-upload to validate without a Google credential, or upload-private to validate and upload. Supply the numeric artifact ID from the successful render and the SHA-256 of the exact reviewed MP4. The hash in summary.md must match your own reviewed file. Leave the rendering options alone for either upload mode.

The job checks the archived ZIP, original workflow, MP4, manifest, captions, duration and channel. It checks the channel uploads playlist for the digest tag before inserting, requests private visibility without subscriber notifications and checks the returned video in YouTube. The job summary contains the Studio link. No scheduled or public release is configured.

Artifacts expire after one day. An expired artifact needs a fresh render and review. If an upload times out or its final check fails, inspect Studio before retrying. The per-run SQLite ledger is temporary and playlist indexing can lag. Do not remove the digest tag. Keep paid GitHub overages blocked. Reauthorize if Google revokes the grant.

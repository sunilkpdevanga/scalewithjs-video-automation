# Reconnect ScaleWithJS to YouTube

Google rejected the token exchange in run 52823046901. The old log showed only HTTP 400.
New runs report a sanitized OAuth code in the summary. Temporary failures get up to three attempts.
An authorization outage allows a review render with partial or unavailable public title history.
Check for duplicates before manual upload. Automatic publication requires fresh authenticated history.

## Restore access

1. Use the Google Cloud project that owns the channel OAuth client. Check [Google Auth Platform → Audience](https://console.cloud.google.com/auth/audience). External apps in Testing can issue refresh tokens that expire after seven days for YouTube scopes. Review [Google's requirements](https://developers.google.com/identity/protocols/oauth2#expiration) before moving to production. For an invalid client, verify the project and client first.
2. From [Clients](https://console.cloud.google.com/auth/clients), download a Desktop app client JSON to a private folder outside this checkout. Keep the file and tokens out of Git, chat and logs.
3. On a trusted desktop with Python 3.11 and [GitHub CLI](https://cli.github.com/), sign in to GitHub with permission to set Actions secrets for sunilkpdevanga/scalewithjs-video-automation. From a trusted checkout of main, run the following commands. Replace the last path with your file.

```sh
gh auth login
python -m pip install google-auth-oauthlib
python reconnect_youtube.py /path/to/desktop-client.json
```

4. In the browser select **ScaleWithJS** and grant access. The command verifies the new refresh token and channel ID before replacing YOUTUBE_OAUTH_JSON through GitHub CLI standard input. It neither prints the token nor starts a workflow.
5. Check the next scheduled run for a public receipt. A downloadable render alone does not confirm an upload.

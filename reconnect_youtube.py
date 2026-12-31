"""Owner-run desktop authorization. No video writes or plaintext token files."""
import argparse
import json
import subprocess
from youtube_interest import CHANNEL, refresh, uploads

REPO = "sunilkpdevanga/scalewithjs-video-automation"
SCOPES = ["https://www.googleapis.com/auth/" + name for name in
          ("youtube.readonly", "youtube.upload", "yt-analytics.readonly", "yt-analytics-monetary.readonly")]


def install(credentials):
    info = {key: getattr(credentials, key) for key in ("client_id", "client_secret", "refresh_token")}
    # Check the actual refresh grant, owner and complete uploads playlist before replacing anything.
    history = uploads(refresh(info))
    print(f"Verified {CHANNEL} and {len(history)} uploads.")
    subprocess.run(["gh", "secret", "set", "YOUTUBE_OAUTH_JSON", "--repo", REPO],
                   input=json.dumps(info), text=True, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("desktop_client_json")
    args = parser.parse_args()
    from google_auth_oauthlib.flow import InstalledAppFlow
    subprocess.run(["gh", "auth", "status"], check=True)
    flow = InstalledAppFlow.from_client_secrets_file(args.desktop_client_json, SCOPES)
    credentials = flow.run_local_server(host="127.0.0.1", port=0, prompt="consent",
                                        access_type="offline", authorization_prompt_message=None)
    if not credentials.has_scopes(SCOPES) or (credentials.granted_scopes and
                                               not set(SCOPES) <= set(credentials.granted_scopes)):
        raise ValueError("Missing consent")
    install(credentials)
    print("Updated the repository secret. No upload was requested.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(f"Reconnect failed ({type(exc).__name__}). Check Google consent, channel and GitHub permissions.") from None

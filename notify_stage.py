"""Send a receipt only for a completed ScaleWithJS milestone."""
from email.message import EmailMessage
import os
import re
import smtplib
import ssl
import sys

ADDRESS = "sunilkpdevanga@gmail.com"
BASE = "https://github.com/sunilkpdevanga/scalewithjs-video-automation/actions/runs/"


def receipt(stage, run, value):
    if not re.fullmatch(r"[1-9][0-9]*", run):
        raise ValueError("Invalid run")
    if stage == "render" and re.fullmatch(r"[1-9][0-9]*", value):
        label = "HD video saved for review"
        link = BASE + run + "/artifacts/" + value
    elif stage == "public" and re.fullmatch(r"[A-Za-z0-9_-]{11}", value):
        from episode_policy import watch_url
        kind=os.environ.get("VIDEO_FORMAT","short")
        label = "Public YouTube Short confirmed" if kind=="short" else "Public YouTube video confirmed"
        link = watch_url(value,kind)
    else:
        raise ValueError("Missing or invalid milestone")
    msg = EmailMessage()
    msg["From"] = msg["To"] = ADDRESS
    msg["Subject"] = f"ScaleWithJS | {label} | {run}"
    msg.set_content(f"{label}\n{link}\n\nGitHub Actions\n{BASE}{run}\n")
    return msg


def send(msg):
    password = os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "")
    if not password:
        raise RuntimeError("GMAIL_APP_PASSWORD missing")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20,
                          context=ssl.create_default_context()) as smtp:
        smtp.login(ADDRESS, password)
        smtp.send_message(msg)


if __name__ == "__main__":
    try:
        send(receipt(sys.argv[1], os.environ["GITHUB_RUN_ID"], os.environ["RESULT_ID"]))
    except Exception:
        print("::warning::Email unavailable. Check GMAIL_APP_PASSWORD and Gmail access. Do not retry the upload.")
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write("Email delivery unconfirmed. Check Gmail configuration.\n")
        sys.exit(1)
    print("Gmail accepted the milestone email.")

"""Draft limits are guardrails. Final delivery uses measured media duration."""
import re

MIN_WORDS, MAX_WORDS, MAX_BEAT = 60, 620, 68
MIN_SECONDS, SHORT_SECONDS, MAX_SECONDS = 25, 180, 240


def video_format(seconds):
    if not MIN_SECONDS <= seconds <= MAX_SECONDS:
        raise ValueError("Episode duration outside 25–240 seconds")
    return "short" if seconds <= SHORT_SECONDS else "video"


def apply_format(topic, seconds):
    kind = video_format(seconds)
    topic["format"] = kind
    if kind == "video":
        for key in ("title","description"):
            topic[key] = re.sub(r"(?i)(?<!\S)#shorts?\b", "", topic[key]).strip()
            topic[key] = re.sub(r"[ \t]+\n","\n",topic[key])
    return kind


def watch_url(video, kind):
    if kind not in ("short","video"):
        raise ValueError("Invalid video format")
    return "https://www.youtube.com/" + ("shorts/" if kind=="short" else "watch?v=") + video

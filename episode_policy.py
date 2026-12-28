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
    if kind=="short" and topic.get("narration_policy")=="concept-qa-v1":
        suffix=" #Shorts"
        title=re.sub(r"(?i)(?<!\S)#shorts?\b","",topic["title"]).strip()
        if len(title+suffix)<=100:topic["title"]=title+suffix
        else:
            alternatives=[v for v in topic.get("title_candidates",[]) if len(v+suffix)<=100]
            if alternatives:topic["title"]=alternatives[0]+suffix
    if kind == "video":
        for key in ("title","description"):
            topic[key] = re.sub(r"(?i)(?<!\S)#shorts?\b", "", topic[key]).strip()
            topic[key] = re.sub(r"[ \t]+\n","\n",topic[key])
    return kind


def watch_url(video, kind):
    if kind not in ("short","video"):
        raise ValueError("Invalid video format")
    return "https://www.youtube.com/" + ("shorts/" if kind=="short" else "watch?v=") + video


def long_form_policy():
    """Explicit opt-in targets; existing autonomous Shorts limits remain unchanged."""
    return dict(min_seconds=300,max_seconds=600,min_words=650,max_words=1400,
                width=1920,height=1080,chapters=6)

def validate_long_form(seconds,words):
    policy=long_form_policy()
    if not policy["min_seconds"]<=seconds<=policy["max_seconds"]:
        raise ValueError("Long-form duration outside 300–600 seconds")
    if not policy["min_words"]<=words<=policy["max_words"]:
        raise ValueError("Long-form narration outside 650–1400 words")
    return "video"

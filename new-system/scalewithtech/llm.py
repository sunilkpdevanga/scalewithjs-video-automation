"""Optional PAID LLM script enhancement (OpenAI or Gemini) via stdlib HTTP.

Zero-cost by default: this path runs ONLY when ENABLE_PAID_LLM=true is set
explicitly AND a provider key is present. The shipped GitHub workflows pass
neither, so scheduled/manual runs can never spend API credits. Without it,
or on any error/invalid output, the caller uses the curated script. Keys are
read from the environment and are never logged.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request

from .config import env_flag
from .models import Scene, Script, Topic

log = logging.getLogger(__name__)

_ALLOWED_KINDS = {"hook", "point", "code", "diagram", "fact", "pitfall",
                  "chapter", "recap", "cta", "roadmap", "exercise"}


def _prompt(topic: Topic, fmt: str, angle: str = "core") -> str:
    if fmt == "short":
        shape = ("a YouTube Short script of 115-150 spoken words across 6-8 scenes: "
                 "hook, three key ideas, code, pitfall, fact, call to action")
    else:
        shape = ("a YouTube long-form teaching script of 1250-1550 spoken words across "
                 "11-14 scenes: hook, roadmap, why it matters, four deep-dive parts, code "
                 "walkthrough, pitfalls, context, checklist, exercise, recap")
    return (
        "You write scripts for ScaleWithTech, a premium tech-teaching YouTube channel. "
        f"Write {shape} about this topic.\n"
        f"Title: {topic.title}\nCategory: {topic.category}\nHook: {topic.hook}\n"
        f"Key points: {list(topic.points)}\nCode ({topic.language}):\n{topic.code}\n"
        f"Common trap: {topic.misconception}\nFact: {topic.fact}\n"
        f"Editorial angle: {angle} (frame title, hook and structure around it; "
        "this episode must not read like a generic repeat of the topic)\n"
        "Rules: technically accurate; never invent statistics, dates, or quotes; conversational "
        "spoken English; strong first sentence; no filler phrases like 'delve into' or "
        "'game-changer'. Return ONLY JSON: {\"title\": str, \"scenes\": [{\"kind\": str, "
        "\"heading\": str, \"narration\": str, \"body\": str, \"bullets\": [str], "
        "\"code\": str, \"chapter\": str}]}. Kinds allowed: "
        + ", ".join(sorted(_ALLOWED_KINDS)) + ". First scene kind must be 'hook'."
    )


def _post_json(url: str, payload: dict, headers: dict, timeout: int = 60) -> dict:
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **headers}, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode())


def _call_openai(topic: Topic, fmt: str, api_key: str, angle: str = "core") -> str:
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    data = _post_json(
        "https://api.openai.com/v1/chat/completions",
        {"model": model, "temperature": 0.7,
         "response_format": {"type": "json_object"},
         "messages": [{"role": "user", "content": _prompt(topic, fmt, angle)}]},
        {"Authorization": f"Bearer {api_key}"})
    return data["choices"][0]["message"]["content"]


def _call_gemini(topic: Topic, fmt: str, api_key: str, angle: str = "core") -> str:
    model = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
    data = _post_json(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        {"contents": [{"parts": [{"text": _prompt(topic, fmt, angle)}]}],
         "generationConfig": {"temperature": 0.7, "responseMimeType": "application/json"}},
        {"x-goog-api-key": api_key})
    return data["candidates"][0]["content"]["parts"][0]["text"]


def _validate(raw_text: str, topic: Topic, fmt: str, source: str,
              angle: str = "core", cycle: int = 0) -> Script | None:
    try:
        data = json.loads(raw_text)
        scenes = []
        for item in data["scenes"]:
            kind = str(item["kind"]).strip().lower()
            narration = " ".join(str(item["narration"]).split())
            if kind not in _ALLOWED_KINDS or len(narration.split()) < 5:
                return None
            scenes.append(Scene(
                kind=kind,
                heading=str(item.get("heading", ""))[:80] or topic.title,
                narration=narration,
                body=str(item.get("body", ""))[:300],
                bullets=tuple(str(b)[:90] for b in item.get("bullets", [])[:5]),
                code=str(item.get("code", ""))[:1200],
                language=topic.language,
                chapter=str(item.get("chapter", ""))[:60],
            ))
        title = " ".join(str(data.get("title", topic.title)).split())[:100]
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    if not scenes or scenes[0].kind != "hook":
        return None
    script = Script(format=fmt, topic_slug=topic.slug, title=title or topic.title,
                    scenes=scenes, source=source, angle=angle, cycle=cycle)
    words = script.word_count
    bounds = (100, 175) if fmt == "short" else (1050, 1800)
    if not bounds[0] <= words <= bounds[1]:
        log.info("LLM script rejected: %d words outside %s", words, bounds)
        return None
    # Guarantee the curated code snippet appears even if the model omitted it.
    if topic.code.strip() and not any(s.code.strip() for s in scenes):
        scenes.insert(len(scenes) - 1, Scene(
            kind="code", heading="See it in code", code=topic.code,
            language=topic.language,
            narration="Here is the code that shows the idea working end to end."))
    return script


def paid_llm_enabled() -> bool:
    """Paid LLM is opt-in only; default off even if a key is present."""
    return env_flag("ENABLE_PAID_LLM", default=False)


def maybe_llm_script(topic: Topic, fmt: str, angle: str = "core",
                     cycle: int = 0) -> Script | None:
    """Return an LLM script only if paid LLM is explicitly enabled, a key
    is configured, and the output validates. Otherwise None (curated)."""
    if not paid_llm_enabled():
        return None
    providers = []
    if os.environ.get("OPENAI_API_KEY"):
        providers.append(("openai", _call_openai, os.environ["OPENAI_API_KEY"]))
    if os.environ.get("GEMINI_API_KEY"):
        providers.append(("gemini", _call_gemini, os.environ["GEMINI_API_KEY"]))
    for name, call, key in providers:
        try:
            script = _validate(call(topic, fmt, key, angle), topic, fmt, name,
                               angle=angle, cycle=cycle)
        except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            log.warning("LLM provider %s failed (%s); using curated script",
                        name, type(exc).__name__)
            continue
        if script is not None:
            log.info("Using %s-generated script (%d words)", name, script.word_count)
            return script
        log.warning("LLM provider %s returned invalid script; using curated script", name)
    return None

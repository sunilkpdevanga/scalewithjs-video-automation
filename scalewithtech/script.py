"""Script generation: curated fallback first, optional LLM enhancement.

The curated builder is the reliability floor — it always works offline and
never fabricates statistics. If an LLM API key is configured, llm.py may
produce a richer script, but only after strict validation; any failure falls
back here silently (with a log line).
"""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .config import ANGLE_IDS, FORMATS
from .models import Scene, Script, Topic

BANNED_PHRASES = (
    "in today's fast-paced world",
    "delve into",
    "game-changer",
    "game changer",
    "revolutionize",
    "unlock the power",
    "as an ai",
    "in conclusion, it is important to note",
    "without further ado",
)

_HOOK_OPENERS = (
    "Stop scrolling. {hook}",
    "Here is something most developers get wrong. {hook}",
    "{hook} And it takes less than a minute to understand.",
    "Quick test. {hook}",
)
_POINT_LEADS = (
    "First, {point}",
    "Second, {point}",
    "Third, {point}",
    "And finally, {point}",
)
_CTAS_SHORT = (
    "Save this for your next project. Which part surprised you? Tell me in the comments, "
    "and follow ScaleWithTech for one clear tech idea every day.",
    "That is the whole idea. Have you hit this in real code? Comment below, and follow "
    "ScaleWithTech. Tomorrow we go one level deeper.",
    "Share this with a developer who needs it, save it for later, and follow "
    "ScaleWithTech for daily tech, explained clearly.",
)

# Editorial angles (config.ANGLE_IDS). Cycle 0 teaches the core idea; when a
# topic returns in a later catalogue cycle it is re-taught from the next
# angle with a different title, hook and framing, so content never repeats.
ANGLES = {
    "core": {
        "label": "Core idea",
        "title_suffix": "",
        "opener": None,  # rotates _HOOK_OPENERS
        "pitfall_lead": "Watch out for this trap. ",
        "long_frame": "We will build the idea from first principles, in the order "
                      "you would actually meet it in a codebase.",
    },
    "common-mistake": {
        "label": "Common mistake",
        "title_suffix": ": The Common Mistake",
        "opener": "Most developers learn this backwards. {hook}",
        "pitfall_lead": "Here is the mistake. ",
        "long_frame": "This time we start from the mistake almost everyone makes, "
                      "watch it fail, and then rebuild the idea correctly.",
    },
    "interview": {
        "label": "Interview answer",
        "title_suffix": " — Interview Answer",
        "opener": "Interviewers love this question. {hook}",
        "pitfall_lead": "The mark-losing answer: ",
        "long_frame": "We will treat this the way a strong interview answer does: "
                      "mechanism first, trade-offs second, examples throughout.",
    },
    "real-world": {
        "label": "Real-world scenario",
        "title_suffix": " in Real Projects",
        "opener": "In production, this bites hard. {hook}",
        "pitfall_lead": "The real-project trap: ",
        "long_frame": "We will follow this idea through a realistic production "
                      "scenario, including the parts tutorials usually skip.",
    },
    "comparison": {
        "label": "Comparison",
        "title_suffix": ": What to Choose and When",
        "opener": "The question is when, not how. {hook}",
        "pitfall_lead": "Choosing blindly is the trap. ",
        "long_frame": "We will compare the realistic options honestly: what each "
                      "one gives you, what it costs, and when to pick it.",
    },
    "myth-busting": {
        "label": "Myth vs reality",
        "title_suffix": ": Myth vs Reality",
        "opener": "A popular myth is costing developers time. {hook}",
        "pitfall_lead": "The myth sounds plausible because of this. ",
        "long_frame": "We will separate the myth from the mechanism, with "
                      "evidence you can reproduce yourself.",
    },
    "performance": {
        "label": "Performance guide",
        "title_suffix": " — Performance Guide",
        "opener": "This is quietly costing you performance. {hook}",
        "pitfall_lead": "The performance trap is subtle. ",
        "long_frame": "We will look at this through a performance lens: what "
                      "to measure, what to change, and what to leave alone.",
    },
    "security": {
        "label": "Security guide",
        "title_suffix": " — Security Guide",
        "opener": "This is where security bugs hide. {hook}",
        "pitfall_lead": "The security trap looks harmless. ",
        "long_frame": "We will examine the security angle: the threat model, "
                      "the safe default, and the review checklist.",
    },
    "career": {
        "label": "Career guide",
        "title_suffix": " — Career Guide",
        "opener": "Senior developers treat this differently. {hook}",
        "pitfall_lead": "The career-limiting habit is this. ",
        "long_frame": "We will connect this idea to career growth: how it "
                      "shows up in interviews, reviews and promotions.",
    },
    "checklist": {
        "label": "Practical checklist",
        "title_suffix": ": The Practical Checklist",
        "opener": "Save this checklist. {hook}",
        "pitfall_lead": "The skipped item: ",
        "long_frame": "We will turn this into a checklist you can run through "
                      "before shipping, and explain why every item earns its place.",
    },
}


def angle_spec(angle: str) -> dict:
    return ANGLES.get(angle, ANGLES["core"])


def angle_title(topic: Topic, angle: str) -> str:
    title = topic.title.strip() + angle_spec(angle)["title_suffix"]
    return title[:100].rstrip()


def _pick(options: tuple[str, ...], seed_text: str) -> str:
    digest = int(hashlib.sha256(seed_text.encode()).hexdigest(), 16)
    return options[digest % len(options)]


def _sentence(text: str) -> str:
    text = " ".join(text.strip().split())
    if text and text[-1] not in ".!?":
        text += "."
    return text


def _cap_words(text: str, limit: int) -> str:
    """Cap spoken text at a clause boundary (full text stays on screen)."""
    words = text.split()
    if len(words) <= limit:
        return text
    clipped = " ".join(words[:limit])
    for sep in ("; ", ", ", " — ", " - "):
        if sep in clipped:
            head = clipped.rsplit(sep, 1)[0]
            if len(head.split()) >= limit // 2:
                return head.rstrip(",;") + "."
    return clipped.rstrip(",;") + "."


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:] if text else text


def build_short(topic: Topic, angle: str = "core", cycle: int = 0) -> Script:
    spec_angle = angle_spec(angle)
    hook = _sentence(topic.hook)
    opener = spec_angle["opener"] or _pick(_HOOK_OPENERS, topic.slug)
    scenes = [
        Scene(
            kind="hook",
            heading=angle_title(topic, angle),
            body=topic.category.upper(),
            # Open loop: promise the payoff (the trap) to hold retention.
            narration=opener.format(hook=hook)
                      + " Stay to the end for the trap that catches most developers.",
            bullets=("3 key ideas",
                     "Real code" if topic.code.strip() else "Clear diagram",
                     "The trap"),
        )
    ]
    for i, point in enumerate(topic.points[:3]):
        lead = _POINT_LEADS[i].format(
            point=_lower_first(_cap_words(_sentence(point), 22)))
        scenes.append(Scene(kind="point", heading=f"Key idea {i + 1}",
                            body=_sentence(point), narration=lead,
                            bullets=(f"{i + 1} / 3",)))
    if topic.code.strip():
        scenes.append(Scene(
            kind="code", heading="See it in code", code=topic.code,
            language=topic.language,
            narration="Look at the code. This is the smallest version that shows the idea working, "
                      "and every line here earns its place.",
        ))
    scenes.append(Scene(
        kind="pitfall", heading="The common trap", body=_sentence(topic.misconception),
        narration=_cap_words(
            spec_angle["pitfall_lead"] + _sentence(topic.misconception), 27),
    ))
    scenes.append(Scene(
        kind="fact", heading="Worth knowing", body=_sentence(topic.fact),
        narration=_cap_words(
            "One thing worth knowing. " + _sentence(topic.fact), 27),
    ))
    scenes.append(Scene(
        kind="cta", heading="ScaleWithTech", body="Tech, explained clearly.",
        narration=_pick(_CTAS_SHORT, topic.slug + "cta"),
    ))
    script = Script(format="short", topic_slug=topic.slug,
                    title=angle_title(topic, angle), scenes=scenes,
                    source="curated", angle=angle, cycle=cycle)
    # Angle framing must never push a long topic over the Short word cap:
    # shorten the open-loop tail first, then the fact lead-in.
    if script.word_count > 160:
        scenes[0].narration = scenes[0].narration.replace(
            " Stay to the end for the trap that catches most developers.",
            " Stay for the trap.")
    if script.word_count > 163:
        for scene in scenes:
            if scene.kind == "fact":
                scene.narration = scene.narration.replace(
                    "One thing worth knowing. ", "Also: ")
    return script


_POINT_EXPANSIONS = (
    "Why does this matter in practice? Because {point} When you ignore it, the bug rarely "
    "shows up in your first test. It shows up later, under real data, real users, and real "
    "timing. So treat this as a design decision, not a detail you clean up at the end. "
    "A useful habit is to ask, for every line you write, what assumption am I making here, "
    "and what happens when that assumption is false? That single question catches most "
    "production surprises before your users do.",
    "Let us slow down on this one. {point} The mental model is simple: name what goes in, "
    "name what comes out, and name what can fail in between. If you can say those three "
    "things out loud, you understand the mechanism, not just the syntax. Draw it on paper "
    "if you have to. Boxes and arrows are not childish; they are how senior engineers "
    "make invisible behaviour visible before they argue about implementations.",
    "Here is how experienced engineers check this. {point} They write the smallest possible "
    "example, run it, and watch the actual output instead of trusting their memory. That "
    "thirty-second experiment prevents hours of guessing later. Then they change exactly "
    "one thing and run it again. Small, controlled experiments are the fastest debugger "
    "ever invented, and they work in every language and every framework.",
    "This is also where interviews separate memorisation from understanding. {point} A strong "
    "answer explains the trade-off: what you gain, what it costs, and when you would choose "
    "the alternative. Keep that framing and you will sound senior, because you are thinking "
    "like one. And if you do not know an edge case, say how you would find out. That honesty, "
    "plus a method, beats a confident guess every single time.",
)


def build_long(topic: Topic, angle: str = "core", cycle: int = 0) -> Script:
    points = list(topic.points)
    spec_angle = angle_spec(angle)
    scenes: list[Scene] = [
        Scene(kind="hook", heading=angle_title(topic, angle),
              body=topic.category.upper(),
              chapter="Introduction",
              narration=_sentence(topic.hook) + " " + spec_angle["long_frame"]
                        + " In this video we will build a clear mental "
                        "model, walk through real code, look at the traps that catch working "
                        "developers, and finish with an exercise you can do today. "
                        "No fluff, just the mechanism and how to use it well."),
        Scene(kind="roadmap", heading="What we will cover", chapter="Roadmap",
              bullets=tuple(p.rstrip(".") for p in points),
              narration="Here is the roadmap. " + " ".join(
                  f"Part {i + 1}: {_lower_first(_sentence(p))}" for i, p in enumerate(points))
                        + " Then code, pitfalls, and a recap."),
        Scene(kind="point", heading="Why this matters", chapter="Why it matters",
              body=_sentence(topic.hook),
              narration="Why spend ten minutes on this? Because this idea sits underneath a lot "
                        "of everyday " + topic.category + " work. Teams rarely break production "
                        "with exotic mistakes. They break it with small misunderstandings of "
                        "exactly this kind of mechanism, repeated across a codebase until the "
                        "behaviour surprises everyone. Understanding it once, properly, pays "
                        "rent on every project after that."),
        Scene(kind="diagram", heading="The mental model", chapter="Mental model",
              bullets=("Input", "Mechanism", "Output", "Failure mode"),
              narration="Before the details, hold this picture in your head. Something goes "
                        "in, a mechanism transforms it, something comes out, and there is "
                        "always a failure mode waiting at the edge. Every part of this video "
                        "fills in one of those four boxes for " + topic.title.lower() + ". "
                        "When you get stuck in real code, come back to this picture and ask "
                        "which box you are actually confused about. Most debugging sessions "
                        "get shorter the moment the question gets that specific."),
    ]
    for i, point in enumerate(points):
        expansion = _POINT_EXPANSIONS[(i + cycle) % len(_POINT_EXPANSIONS)].format(
            point=_lower_first(_sentence(point)))
        scenes.append(Scene(
            kind="point", heading=f"Part {i + 1}", chapter=f"Part {i + 1}",
            body=_sentence(point), narration=_sentence(point) + " " + expansion,
            bullets=(f"{i + 1} / {len(points)}",),
        ))
    if topic.code.strip():
        code_lines = [ln for ln in topic.code.strip().splitlines() if ln.strip()]
        scenes.append(Scene(
            kind="code", heading="Code walkthrough", chapter="Code walkthrough",
            code=topic.code, language=topic.language,
            narration="Now the code. Read it top to bottom with me. "
                      f"There are {len(code_lines)} lines that matter, and none of them are "
                      "decoration. Notice what is declared first, what depends on it, and where "
                      "the result is produced. Then ask the most useful question in programming: "
                      "what happens if this input is empty, late, or wrong? If the code still "
                      "behaves sensibly, the design is doing its job. Try changing one value "
                      "and predicting the output before you run it. Prediction is where learning "
                      "actually happens.",
        ))
    scenes += [
        Scene(kind="pitfall", heading="The common trap", chapter="Pitfalls",
              body=_sentence(topic.misconception),
              narration=spec_angle["pitfall_lead"] + _sentence(topic.misconception)
                        + " This survives code review because it looks reasonable. The fix is "
                          "boring and effective: make the behaviour explicit, add a test that "
                          "would fail if it regressed, and leave a short comment explaining why, "
                          "not what. Future you is a different person; write for them."),
        Scene(kind="point", heading="In real projects", chapter="Real-world use",
              body="Where this shows up at work, and how teams handle it.",
              narration="Where will you actually meet this at work? In code reviews, in "
                        "incident reports, and in that one legacy file nobody wants to touch. "
                        "Healthy teams handle it three ways. First, they make the behaviour "
                        "explicit in code instead of relying on everyone remembering it. "
                        "Second, they cover the edge case with a test named after the "
                        "failure, not the function. Third, they document the why in one or "
                        "two sentences where the next engineer will actually look. None of "
                        "that is glamorous, and all of it is what separates a codebase that "
                        "scales from one that merely grows."),
        Scene(kind="fact", heading="Worth knowing", chapter="Context",
              body=_sentence(topic.fact),
              narration="Some context worth knowing. " + _sentence(topic.fact)
                        + " Knowing where an idea came from tells you what problem it was "
                          "solving, and that tells you when it is the wrong tool today."),
        Scene(kind="recap", heading="Best-practice checklist", chapter="Checklist",
              bullets=tuple(p.rstrip(".") for p in points),
              narration="Before the recap, a checklist you can steal. "
                        + " ".join(f"{i + 1}. {_sentence(p)}" for i, p in enumerate(points))
                        + " Print that in your head next time you touch this area of a codebase."),
        Scene(kind="exercise", heading="Try this today", chapter="Exercise",
              body="Rebuild the example from scratch, then break it on purpose.",
              narration="Your exercise takes fifteen minutes. Rebuild the example from this "
                        "video without looking, then deliberately break it in two ways and "
                        "observe the failures. Write down what surprised you. That note, in your "
                        "own words, is worth more than rewatching this video three times."),
        Scene(kind="cta", heading="Recap", chapter="Recap",
              bullets=tuple(p.rstrip(".") for p in points),
              narration="Let us recap. " + " ".join(_sentence(p) for p in points)
                        + " If this made the idea clearer, subscribe to ScaleWithTech and "
                          "watch the next lesson in this series; it builds directly on what "
                          "you just learned. We publish short daily lessons and deeper "
                          "long-form videos like this one, always with code you can run. "
                          "Tell me in the comments which part you want expanded next, and "
                          "I will see you in the next video."),
    ]
    return Script(format="long", topic_slug=topic.slug,
                  title=angle_title(topic, angle), scenes=scenes,
                  source="curated", angle=angle, cycle=cycle)


def build_script(topic: Topic, fmt: str, angle: str = "core",
                 cycle: int = 0) -> Script:
    if angle not in ANGLE_IDS:
        angle = "core"
    if fmt == "short":
        return build_short(topic, angle=angle, cycle=cycle)
    return build_long(topic, angle=angle, cycle=cycle)


# --------------------------------------------------------------------------- QA

def check_code_syntax(code: str, language: str) -> tuple[bool, str]:
    """Syntax-check plain JavaScript snippets with node when available."""
    if language != "javascript" or not code.strip():
        return True, "skipped (not plain JavaScript)"
    node = shutil.which("node")
    if not node:
        return True, "skipped (node not available)"
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "snippet.js"
        path.write_text(code, encoding="utf-8")
        proc = subprocess.run([node, "--check", str(path)],
                              capture_output=True, text=True, timeout=20)
    if proc.returncode == 0:
        return True, "node --check passed"
    return False, "node --check failed: " + (proc.stderr.strip().splitlines() or [""])[0][:200]


def qa_script(script: Script, topic: Topic) -> dict:
    spec = FORMATS[script.format]
    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    words = script.word_count
    add("word_count", spec.min_words <= words <= spec.max_words,
        f"{words} words (target {spec.min_words}-{spec.max_words})")
    seconds = script.estimated_seconds()
    add("estimated_duration", spec.target_seconds[0] * 0.8 <= seconds <= spec.target_seconds[1] * 1.25,
        f"~{seconds:.0f}s estimated")
    lowered = script.narration.lower()
    banned = [p for p in BANNED_PHRASES if p in lowered]
    add("no_banned_phrases", not banned, ", ".join(banned) or "clean")
    add("has_hook", bool(script.scenes) and script.scenes[0].kind == "hook", "first scene is hook")
    add("scene_count", len(script.scenes) >= (6 if script.format == "short" else 10),
        f"{len(script.scenes)} scenes")
    ok, detail = check_code_syntax(topic.code, topic.language)
    add("code_syntax", ok, detail)
    add("title_length", 10 <= len(script.title) <= 100, f"{len(script.title)} chars")
    narration_ok = all(len(s.narration.split()) >= 5 for s in script.scenes)
    add("scene_narration", narration_ok, "every scene has narration")
    return {"passed": all(c["ok"] for c in checks), "checks": checks,
            "word_count": words, "estimated_seconds": round(seconds, 1)}


def clean_narration(text: str) -> str:
    """Normalise text for TTS: expand symbols that voices read badly."""
    replacements = {"=>": " arrow ", "===": " strictly equals ", "!==": " not strictly equals ",
                    "&&": " and ", "||": " or ", "`": "", "*": "", "#": " number "}
    for old, new in replacements.items():
        text = text.replace(old, new)
    text = re.sub(r"\s+", " ", text)
    return text.strip()

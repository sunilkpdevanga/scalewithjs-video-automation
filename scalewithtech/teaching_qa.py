"""Teaching-quality gates shared by script generation and video QA.

Born from the 2027-01-01 review of Short UDxoj0Q9toQ (3/10): numbered
points 2 and 3 were meaningless fragments ("In Testing work, the test
of Performance Test."), the title promised "what to choose and when"
without teaching a decision, and a generic category code snippet was
shown. These pure checks make that class of failure unshippable:

- every numbered point is a complete, meaningful teaching sentence;
- a title promise (choice/comparison/how/why/checklist/...) is
  delivered in the narration, with decision criteria for comparisons;
- code is relevant to the lesson or absent — never generic filler;
- the outro carries Subscribe (YouTube) + website, Instagram secondary;
- Shorts teach densely: concrete points, no meta filler sentences;
- points are taught in order (sample23): the hook never previews a
  later point ("Third: ...") before point 1, and numbered point
  scenes run 1, 2, 3, ... in scene order.
"""

from __future__ import annotations

import re

WEBSITE = "scalewithtech.pages.dev"

DANGLING_ENDINGS = frozenset({
    "the", "a", "an", "and", "or", "but", "to", "of", "with",
    "for", "which", "is", "are", "as", "can", "could", "will",
    "would", "should", "may", "might", "must", "was", "were",
    "be", "been", "being", "has", "have", "had", "do", "does",
    "did", "while", "when", "than", "then", "that", "into",
    "from", "by", "on", "in", "at", "per", "via", "over",
    "under", "after", "before", "during", "without", "within",
    "about", "against", "through", "your", "their", "our",
    "each", "every", "any", "all", "no", "not", "it", "its",
    "this", "these", "those"})

# Generic template points that teach nothing about the concept. The
# evergreen catalogue used to emit category/level/focus templates as
# points 2-3; word-capping then stranded them as fragments.
GENERIC_POINT_PATTERNS = (
    r"ideas like this change",
    r"understanding the mechanism early",
    r"\bin \w+(?: & \w+)? work, the test of\b",
    r"\bthe trade-off with .+ is deliberate\b",
    r"\bthe next step is edge cases\b",
    r"\bstart with the smallest example that shows\b",
    r"\bthe fundamentals to lock in are\b",
    r"\bseparates suites that catch\b",
    r"\bfrom the (?:fundamentals|debugging|performance|testing|"
    r"production|interview prep) angle\b",
    r"\bfor (?:beginner|intermediate|advanced) developers\b",
    r"\bname the input, the transformation, and the output\b",
    r"\bmakes the next decision easier: the interface states\b",
    r"\bthat is the whole mechanism\b",
    r"\bas a mechanism you can reason about\b",
)

# Placeholder code that could belong to any lesson — the exact failure
# in UDxoj0Q9toQ (a generic parse("") test under performance tests).
GENERIC_CODE_PATTERNS = (
    r"\bfunction demonstrate\b",
    r"\btransform\(input\)",
    r"\bloadData\(req\.params",
    r"\bservice\.execute\(request\)",
    r"\bexpect\(\(\) => parse\(\"\"\)\)",
    r"\bconst result = transform\b",
    r"\bdeps\.cache\.get\(request\.key\)",
    r"\bmodel\.generate\(\{ question, docs \}\)",
    r"\brenderPage\(data\)",
    r"\bresource\.ownerId === user\.id\b",
    r"\bFROM records\b",
    r"\bPerformanceObserver\b.*\bentry\.duration\b",
)

_VERBS = frozenset("""
is are was were be been being has have had do does did can could will
would should may might must measure measures measured test tests reveal
reveals show shows prove proves catch catches find finds hide hides
break breaks fail fails cost costs save saves keep keeps make makes
take takes give gives need needs use uses used choose chooses run runs
hold holds store stores return returns capture captures remember
remembers spread spreads handle handles avoid avoids prevent prevents
cause causes create creates build builds write writes read reads send
sends receive receives check checks verify verifies compare compares
decide decides depend depends matter matters work works behave behaves
stay stays remain remains become becomes grow grows shrink shrinks
change changes move moves add adds remove removes replace replaces
protect protects expose exposes leak leaks exhaust exhausts sustain
sustains push pushes pull pulls block blocks wait waits retry retries
share shares isolate isolates group groups sort sorts anchor anchors
fetch fetches insert inserts update updates delete deletes validate
validates reject rejects accept accepts allow allows deny denies
render renders paint paints load loads stress soak soaks expect expects generate keep reproduce teach publish scope verify hash assign look looks see sees watch watches fetch fetches anchor anchors sort sorts encode encodes decode decodes compare compares match matches pair pairs
""".split())

_DETAIL_MARKERS = frozenset("""
when if because so before after under without with within beyond
expected sustained extreme peak hours minutes seconds production
empty duplicate late maximum minimum instead rather than against
through during until once every each only first second third in on
from into over per via always never not no is are to for by inside default
""".split())

_STOP = frozenset(
    "the a an and or of to in for with on is are be as at by from that "
    "this it its you your we our they their when what which who how why "
    "one two three number point points lesson video".split())


def _stem(word: str) -> str:
    if word.endswith("ies") and len(word) > 5:
        word = word[:-3] + "y"
    for suffix in ("ing", "edly", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) > len(suffix) + 3:
            word = word[:-len(suffix)]
            break
    if word.endswith("ing") and len(word) > 6:
        word = word[:-3]
    if word.endswith("ur"):
        word += "e"
    return word


def content_words(text: str) -> set[str]:
    return {_stem(w.strip(".-")) for w in re.findall(r"[a-z][a-z0-9+#.-]*",
                                         (text or "").lower())
            if w not in _STOP and len(w) > 2}


def _strip_lead(text: str) -> str:
    text = " ".join((text or "").split())
    text = re.sub(r"^(?:one|two|three|four|five|\d+)[.:]\s+", "",
                  text, flags=re.IGNORECASE)
    return text


# Phrasal-verb endings ("narrow on", "opt out") are complete
# sentences; only true stranded function words/modal endings fail.
_POINT_DANGLING = DANGLING_ENDINGS - {
    "on", "in", "at", "over", "under", "after", "before",
    "during", "through", "against", "about", "within", "without",
    "any", "each", "every", "all", "it", "this", "that", "those",
    "these", "from", "with", "for", "by", "to", "of",
    "did", "do", "does", "has", "have", "had", "not", "no"}


def point_fragment_reasons(text: str,
                           topic_terms: set[str] | None = None) -> list[str]:
    """Why a numbered point is not a complete teaching sentence."""
    sentence = _strip_lead(text)
    words = sentence.rstrip(".!?").split()
    lowered = sentence.lower()
    reasons: list[str] = []
    if re.match(r"^(?:them|they)\b", lowered):
        reasons.append("pronoun fragment without antecedent")
    if re.match(r"^(?:is|are|was|were) (?:why|how|what)\b", lowered):
        reasons.append("auxiliary fragment without subject")
    if len(words) < 7:
        reasons.append(f"only {len(words)} words")
    if not sentence.endswith((".", "!", "?")):
        reasons.append("no sentence ending")
    if words and words[-1].strip(".,;:!?()[]").lower() \
            in _POINT_DANGLING:
        reasons.append(f"dangling ending '{words[-1]}'")
    word_set = {w.strip(".,;:!?()[]").lower() for w in words}
    if not (word_set & _VERBS) and not any(
            w.endswith(("ed", "es", "s")) and len(w) > 3
            for w in word_set):
        reasons.append("no finite verb")
    for pattern in GENERIC_POINT_PATTERNS:
        if re.search(pattern, lowered):
            reasons.append("generic template point")
            break
    if (len(words) < 8 and not (word_set & _DETAIL_MARKERS)
            and not re.search(r"\d", sentence)):
        reasons.append("no condition, consequence, or concrete detail")
    if topic_terms:
        overlap = content_words(sentence) & topic_terms
        # A point about the lesson shares vocabulary with it; a purely
        # generic point shares at most the concept name itself.
        if len(overlap) < 1:
            reasons.append("not grounded in the lesson topic")
    return reasons


def is_complete_point(text: str,
                      topic_terms: set[str] | None = None) -> bool:
    return not point_fragment_reasons(text, topic_terms)


def _options_in_title(title: str) -> list[str]:
    """Named alternatives in a comparison title, e.g. Load/Stress/Soak."""
    head = re.split(r"[:—-]", title or "", maxsplit=1)[0]
    options: list[str] = []
    if re.search(r"\bor\b|\bvs\.?\b", head, re.IGNORECASE):
        for part in re.split(r",|\bor\b|\bvs\.?\b", head, flags=re.IGNORECASE):
            words = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9+#.-]*", part)
                     if w.lower() not in _STOP]
            if words:
                options.append(words[-1].lower())
    return options


def title_promise_reasons(title: str, narration: str,
                          angle: str = "") -> list[str]:
    """A title must deliver what it promises, in the narration."""
    title_l = (title or "").lower()
    text = (narration or "").lower()
    reasons: list[str] = []
    choice = bool(re.search(
        r"what to choose|which (?:one|test|option)|choose .* when|"
        r"comparison|difference between",
        title_l)) or angle == "comparison"
    if "myth vs" in title_l and angle != "comparison":
        choice = False  # myth-vs-reality is a correction, not a choice
    if choice:
        options = _options_in_title(title)
        named = [o for o in options if o in text]
        criteria = len(re.findall(
            r"\bchoose\b[^;]{0,80}\bwhen\b|\buse\b[^;]{0,60}\bwhen\b|"
            r"\bwhen\b[^;]{0,80}\bchoose\b|\btrade-off\b|\bthreshold\b|"
            r"\bexpected\b|\bbeyond\b|\bsustained\b|"
            r"\bchoose\b[^;]{0,60}\botherwise\b|"
            r"\bsimpler path\b[^;]{0,40}\botherwise\b", text))
        if len(options) >= 2 and len(named) < min(2, len(options)):
            reasons.append(
                f"title options {options} not taught (named: {named})")
        if criteria < 2:
            reasons.append(
                "comparison title without decision criteria "
                f"(found {criteria}, need >=2 choose/when rules)")
    if re.search(r"\bhow to\b", title_l):
        if not re.search(r"\bfirst\b|\bstep\b|\bthen\b|\bchecklist\b|"
                         r"\bcomment 1\b", text):
            reasons.append("'how to' title without steps")
    if re.search(r"\bwhy\b", title_l):
        if not re.search(r"\bbecause\b|\bso\b|\btherefore\b|that is why|"
                         r"\bbefore\b|\bafter\b|\bfirst\b|\bmakes\b|"
                         r"\bcauses\b", text):
            reasons.append("'why' title without a cause")
    if "checklist" in title_l or angle == "checklist":
        if text.count("check") < 1 and "comment 1" not in text:
            reasons.append("checklist title without checks")
    if "myth" in title_l or angle == "myth-busting":
        if "wrong" not in text and "actually" not in text:
            reasons.append("myth title without a correction")
    return reasons


def code_relevance_reasons(code: str,
                           topic_terms: set[str] | None = None) -> list[str]:
    """Generic placeholder code is worse than no code scene."""
    if not (code or "").strip():
        return []
    reasons: list[str] = []
    for pattern in GENERIC_CODE_PATTERNS:
        if re.search(pattern, code, re.DOTALL):
            reasons.append("generic placeholder code")
            break
    # Vocabulary overlap is not required: relevant code often teaches
    # through identifiers (Result<T>, profiles.load) that never name
    # the concept. Generic placeholder patterns above are the gate.
    return reasons


# Labelled choice: each number carries its meaning in narration
# ("Comment 1 for X, 2 for Y, or 3 for Z"), sample22 — a bare
# "Comment 1, 2 or 3" left viewers guessing what they were picking.
LABELLED_COMMENT_RE = re.compile(
    r"comment 1 for .+?, 2 for .+?, (?:or )?3 for .+?[.?:]",
    re.IGNORECASE)


def cta_reasons(narration: str, fmt: str = "short") -> list[str]:
    """Outro: thank-you, labelled choice, Subscribe, website,
    Instagram — in that order, nothing after the handle.

    Sample18 ended "...scalewithtech.daily. Myth checked." — a
    meaningless loop slogan after the CTA. Sample22: the numbers
    must say what they mean, and the outro thanks the viewer."""
    text = (narration or "").lower()
    reasons: list[str] = []
    if "subscribe" not in text:
        reasons.append("outro says Follow, not Subscribe")
    if WEBSITE not in text:
        reasons.append(f"outro missing website {WEBSITE}")
    if "scalewithtech.daily" not in text:
        reasons.append("outro missing Instagram scalewithtech.daily")
    if "thank you" not in text:
        reasons.append("outro missing thank-you")
    if not LABELLED_COMMENT_RE.search(narration or ""):
        reasons.append(
            "outro comment 1/2/3 meanings not labelled "
            "('Comment 1 for ..., 2 for ..., or 3 for ...')")
    positions = [text.find(marker) for marker in
                 ("subscribe", WEBSITE, "scalewithtech.daily")]
    if all(pos >= 0 for pos in positions) \
            and positions != sorted(positions):
        reasons.append(
            "outro order must be Subscribe, website, Instagram")
    tail = text.rsplit("scalewithtech.daily", 1)[-1] \
        if "scalewithtech.daily" in text else ""
    if tail.strip(" .!?"):
        reasons.append(
            f"loop padding after Instagram CTA: '{tail.strip()}'")
    return reasons


_META_FILLER = (
    "that is the whole mechanism", "now the fix. read the code",
    "here is the bad version. it looks fine",
    "number three breaks production",
    "as a mechanism you can reason about",
    "worth knowing. worth knowing",
)

# Generic template filler named in the 2027-01-01 sample17 review
# (6.5/10): sentences that fit any concept teach none. Regexes so
# concept-name interpolation cannot evade the gate.
GENERIC_FILLER_PATTERNS = (
    r"\bthird (?:matters|decides|traps|answers|ships|checks|"
    r"corrects|protects)\b",
    r"\bsmallest concrete case\b",
    r"\bone input, one expected output\b",
    r"\bwhen its guarantee matters\b",
    r"\bthe failure hides until real users arrive\b",
    r"\bwrong .{0,60} choices hide until real users\b",
    r"\btest empty, duplicate, and late inputs before shipping\b",
    r"\bthat mistake breaks production\b",
    r"\bwatch the boundary case in code\b",
    # Loop-slogan padding (sample18: CTA ended "Myth checked.").
    # Word count comes from meaningful teaching, never a slogan.
    r"\bmyth (?:checked|busted|debunked)\b",
    r"\b(?:case closed|lesson learned|now you know|"
    r"done and dusted)\b",
    r"\bstop (?:\w+ )?guessing\b",
    r"\bstart checking\b",
    r"\bthat(?:'s| is) the whole trick\b",
)


def generic_filler_hits(text: str) -> list[str]:
    lowered = (text or "").lower()
    return [p for p in GENERIC_FILLER_PATTERNS
            if re.search(p, lowered)]


def label_fragment_reasons(text: str) -> list[str]:
    """Why an on-screen label/chip/recap bullet reads truncated.

    Sample17 recap: "Fetch requests in server components can" — a
    double word-cap stranded the modal. Any label ending on a modal,
    auxiliary, preposition, article or conjunction is a mid-phrase
    cut, ellipsis or not."""
    label = re.sub(r"^\d+\s*[·.)]\s*", "", " ".join(
        (text or "").split())).strip()
    reasons: list[str] = []
    if not label:
        return ["empty label"]
    if label.endswith(("...", "…")):
        reasons.append("ellipsis truncation")
    words = label.rstrip(".!?").split()
    if words and words[-1].strip(".,;:!?()[]").lower() \
            in DANGLING_ENDINGS:
        reasons.append(f"label ends on '{words[-1]}'")
    if len(words) < 2:
        reasons.append("label under two words")
    return reasons


_CONTRAST_PAIRS = (("fresh", "stale"), ("fast", "slow"),
                   ("safe", "vulnerable"), ("correct", "wrong"),
                   ("empty", "full"), ("cached", "fresh"))


def hook_grammar_reasons(text: str) -> list[str]:
    """Confusing hook grammar, sample17: "Data is fresh while a
    cached fetch keeps serving stale responses." A false belief that
    asserts X *while* not-X reads as a contradiction, not a myth;
    it must be framed as appearance vs reality ("looks fresh, but
    the cache is serving stale responses")."""
    lowered = (text or "").lower()
    reasons: list[str] = []
    for good, bad in _CONTRAST_PAIRS:
        if re.search(rf"\bis {good} while\b[^.]*\b{bad}\b", lowered):
            reasons.append(
                f"hook asserts 'is {good} while ... {bad}' — "
                "frame as looks-vs-reality with 'but'")
    if re.search(r"\bfalse belief:\s*(?:data|it|this) is \w+ while\b",
                 lowered):
        reasons.append("false-belief clause joined by 'while'")
    return reasons


def _field(scene, name: str, default=""):
    if isinstance(scene, dict):
        return scene.get(name, default)
    return getattr(scene, name, default)


_STRETCHED_CONSEQUENCE_RE = re.compile(
    r"\b(?:attackers?|hackers?|criminals?|thieves|scammers?)\b",
    re.IGNORECASE)
_SECURITY_CONTEXT_RE = re.compile(
    r"\b(?:security|password|phishing|scam|fraud|breach|stolen|"
    r"attack|hack|credential|malware|spam|spoof\w*|privacy|"
    r"tracking|surveillance|strangers?|encrypt\w*|weak|expos\w*|risk|danger|fake|hotspot)\b", re.IGNORECASE)


def stretched_point_reasons(scenes: list) -> list[str]:
    """Sample22 point-3 defect: a numbered point that wanders into
    an attacker/security consequence the lesson never set up
    (username point 3: predictable numbers -> attackers guessing).
    The mechanism must stay grounded in the title/hook/other
    scenes; a security consequence is only grounded when the rest
    of the script is actually about security."""
    points = [s for s in scenes
              if str(_field(s, "kind", "")) == "point"]
    reasons: list[str] = []
    for scene in points:
        narration = _strip_lead(
            str(_field(scene, "narration", "") or ""))
        opening = re.split(r"(?<=[.!?])\s+", narration.strip())[0] \
            if narration.strip() else ""
        if not _STRETCHED_CONSEQUENCE_RE.search(opening):
            continue
        context = " ".join(
            str(_field(other, field, "") or "")
            for other in scenes if other is not scene
            for field in ("narration", "heading", "body"))
        context += " " + " ".join(
            str(bullet) for other in scenes if other is not scene
            for bullet in (_field(other, "bullets", ()) or ()))
        if not _SECURITY_CONTEXT_RE.search(context):
            reasons.append(
                "stretched point consequence not grounded in the "
                f"lesson: '{opening[:70]}'")
    return reasons


# Sample23 hook-order ban: the hook used to end with a preview of
# the third takeaway ("Third: new names collide.") before point 1
# was ever taught. Viewers hear point 3 first, then 1, 2, 3 — the
# numbering stops meaning anything. The hook may state the belief /
# stakes / question; later points are taught only in their turn.
# Ordinary ordinal language is NOT a preview and stays legal:
# "third-party cookies", "one third of requests", "the third
# request fails" name no numbered point.
_LATER_ORDINAL = r"(?:second|third|fourth|fifth)"
_HOOK_PREVIEW_PATTERNS = (
    # Label form, incl. angle tag: "Third: ...", "Third (myth): ..."
    rf"\b{_LATER_ORDINAL}(?:\s*\([^)]*\))?\s*:",
    # Sentence-initial enumeration label: "Third. ...", "Third, ..."
    rf"(?:^|[.!?]\s+){_LATER_ORDINAL}\s*[.,]",
    # Named later point: "the third point/takeaway/step/...",
    # "the third one is ..."
    rf"\b{_LATER_ORDINAL}\s+(?:point|takeaway|step|rule|lesson|"
    rf"check|reason|thing|idea|one)\b",
    # "point three", "point 3", "number three"
    r"\bpoint\s+(?:two|three|four|five|[2-9])\b",
    r"\bnumber\s+(?:two|three|four|five)\b",
)
_HOOK_PREVIEW_RES = tuple(
    re.compile(p, re.IGNORECASE) for p in _HOOK_PREVIEW_PATTERNS)

_ORDINAL_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4,
                  "five": 5}


def hook_preview_reasons(scenes: list) -> list[str]:
    """Later-point preview in narration before point 1 (sample23).

    Every scene before the first point scene is checked (the hook
    above all); with no point scenes at all, hook scenes are still
    checked, since a "Third:" preview with no point 1 is worse, not
    better. Narration only: on-screen 1/2/3 chips are a roadmap,
    not a spoken preview.
    """
    first_point = next(
        (i for i, s in enumerate(scenes)
         if str(_field(s, "kind", "")) == "point"), None)
    if first_point is None:
        pre_point = [s for s in scenes
                     if str(_field(s, "kind", "")) == "hook"]
    else:
        pre_point = scenes[:first_point]
    reasons: list[str] = []
    for scene in pre_point:
        narration = str(_field(scene, "narration", "") or "")
        for pattern in _HOOK_PREVIEW_RES:
            match = pattern.search(narration)
            if match:
                kind = str(_field(scene, "kind", "") or "scene")
                reasons.append(
                    f"{kind} narration previews a later point "
                    f"before point 1: '{match.group(0).strip()}' "
                    f"in '{narration.strip()[:70]}' (sample23: "
                    "teach points in order, no 'Third:' hook "
                    "preview)")
                break
    return reasons


def _point_numbers(scene) -> dict[str, int]:
    """Point numbers a scene declares: heading/chapter, narration
    lead ("One. ..."), or progress bullet ("1 / 3")."""
    numbers: dict[str, int] = {}
    for field in ("heading", "chapter"):
        match = re.match(r"\s*(\d+)\s*[.)]",
                         str(_field(scene, field, "") or ""))
        if match:
            numbers[field] = int(match.group(1))
            break
    lead = re.match(r"\s*(one|two|three|four|five|[1-9])[.:]\s",
                    str(_field(scene, "narration", "") or ""),
                    re.IGNORECASE)
    if lead:
        token = lead.group(1).lower()
        numbers["narration"] = _ORDINAL_WORDS.get(
            token, int(token) if token.isdigit() else 0)
    for bullet in (_field(scene, "bullets", ()) or ()):
        match = re.match(r"\s*(\d+)\s*/\s*\d+\s*$", str(bullet))
        if match:
            numbers["bullet"] = int(match.group(1))
            break
    return numbers


def points_order_reasons(scenes: list) -> list[str]:
    """Numbered point scenes must run 1, 2, 3, ... in scene order.

    A point that declares a number (heading, narration lead, or
    progress bullet) must declare its own position, and all of its
    declarations must agree. Wholly unnumbered point scenes are
    left to the other gates; they cannot be out of order.
    """
    points = [s for s in scenes
              if str(_field(s, "kind", "")) == "point"]
    reasons: list[str] = []
    for position, scene in enumerate(points, start=1):
        numbers = _point_numbers(scene)
        if not numbers:
            continue
        declared = set(numbers.values())
        heading = str(_field(scene, "heading", "") or "")
        if len(declared) > 1:
            reasons.append(
                f"point at position {position} declares "
                f"conflicting numbers {numbers} ('{heading}')")
        elif declared != {position}:
            reasons.append(
                f"points out of order: point scene {position} is "
                f"numbered {declared.pop()} ('{heading}'), "
                f"expected {position}")
    return reasons


def hook_point_order_reasons(scenes: list) -> list[str]:
    """Sample23 combined gate: no hook preview + points in order."""
    return hook_preview_reasons(scenes) + points_order_reasons(scenes)


def teaching_density_reasons(scenes: list, fmt: str = "short") -> list[str]:
    """Both formats teach concretely: no generic template filler,
    clear hook grammar, complete recap/hook labels, grounded
    points, no later-point hook preview and points in order
    (sample23). Shorts: three numbered points and a brief
    one-sentence recap (decision/bridge), never a repeat of all
    three points."""
    reasons: list[str] = []
    narration = " ".join(str(_field(s, "narration", "") or "")
                         for s in scenes)
    lowered = narration.lower()
    for phrase in _META_FILLER:
        if phrase in lowered:
            reasons.append(f"meta filler: '{phrase}'")
    for pattern in generic_filler_hits(narration):
        reasons.append(f"generic filler: /{pattern}/")
    if scenes:
        hook = scenes[0]
        hook_text = " ".join(str(_field(hook, f, "") or "")
                             for f in ("narration", "body", "heading"))
        reasons += hook_grammar_reasons(hook_text)
    for scene in scenes:
        if str(_field(scene, "kind", "")) in ("recap", "hook", "cta"):
            for bullet in (_field(scene, "bullets", ()) or ()):
                if re.match(r"^\d+\s*[·.)]", str(bullet)):
                    for reason in label_fragment_reasons(str(bullet)):
                        reasons.append(
                            f"truncated recap label '{bullet}': {reason}")
    reasons += stretched_point_reasons(scenes)
    # Sample23: no later-point preview in the hook, points in
    # order. Here (not only in quality.py) so script QA, which
    # calls teaching_density_reasons, enforces the same ban.
    reasons += hook_point_order_reasons(scenes)
    if fmt == "short":
        points = [s for s in scenes
                  if str(_field(s, "kind", "")) == "point"]
        if len(points) < 3:
            reasons.append(f"only {len(points)} teaching points")
        for scene in scenes:
            if str(_field(scene, "kind", "")) != "recap":
                continue
            recap = str(_field(scene, "narration", "") or "").strip()
            sentences = [s for s in re.split(
                r"(?<=[.!?])\s+", recap) if s.strip()]
            if len(sentences) > 1 or len(recap.split()) > 16:
                reasons.append(
                    "short recap must be one brief decision/bridge "
                    f"sentence, not a repeat ({len(recap.split())} "
                    f"words, {len(sentences)} sentences)")
    return reasons

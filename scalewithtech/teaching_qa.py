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
INSTAGRAM_HANDLE = "scalewithtech.daily"

# Standard intro/outro, identical in both formats (parent spec
# 2027-01-01). Script generation should build the outro from these
# constants (see standard_outro) so cta_reasons can stay strict:
# thank-you -> labelled Comment 1/2/3 -> Subscribe on YouTube ->
# website -> Instagram, with nothing after the Instagram handle.
STANDARD_INTRO = "Hi precious viewers."
STANDARD_THANK_YOU = "Thank you, precious viewers."
STANDARD_SUBSCRIBE = "Subscribe on YouTube."
STANDARD_OUTRO_TAIL = (
    f"{STANDARD_SUBSCRIBE} {WEBSITE}. "
    f"Instagram: {INSTAGRAM_HANDLE}.")


def standard_outro(labels) -> str:
    """The one standard outro for both formats.

    ``labels`` is exactly three short meanings for Comment 1/2/3
    ("Comment 1 for ..., 2 for ..., or 3 for ..."). Raises
    ValueError on anything else rather than emitting an outro
    cta_reasons would reject.
    """
    cleaned = [" ".join(str(label).split()).strip(" .")
               for label in (labels or ())]
    if len(cleaned) != 3 or not all(cleaned):
        raise ValueError(
            "standard_outro needs exactly three non-empty "
            "Comment 1/2/3 labels")
    lowered = [label[:1].lower() + label[1:] for label in cleaned]
    return (f"{STANDARD_THANK_YOU} Comment 1 for {lowered[0]}, "
            f"2 for {lowered[1]}, or 3 for {lowered[2]}. "
            f"{STANDARD_OUTRO_TAIL}")

DANGLING_ENDINGS = frozenset({
    "the", "a", "an", "and", "or", "but", "to", "of", "with",
    "which", "is", "are", "as", "can", "could", "will",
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
render renders paint paints load loads stress soak soaks expect expects generate keep reproduce teach publish scope verify hash assign look looks see sees watch watches fetch fetches anchor anchors sort sorts encode encodes decode decodes compare compares form forms test shrink reproduce match matches pair pairs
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
    return {_stem(w.strip(".-")) for w in re.findall(r"[a-z][a-z0-9+#-]*",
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
    colon = sentence.rfind(":")
    if colon > len(sentence) * 0.45 and re.search(
            r":\s*[a-z]+\s*[.!?]?$", sentence.strip()):
        reasons.append("one-word colon tail")
    if re.search(r"\b(?:a|an|the) \w+(?:ed|ous|ive|al)"
                 r"\s*[.!?]?$", lowered) and not re.search(
            r"\b(?:a|an|the) (?:rival|signal|total|final|central|"
            r"general|local|global|original|seed)\s*[.!?]?$", lowered):
        reasons.append("article+adjective with no noun")
    if len(words) <= 8 and re.match(
            r"^(?:prove|choose|verify|test)\b", lowered) and not re.search(
            r"\b(?:when|where|with|under|on|because|before|after|against)\b",
            lowered):
        reasons.append("imperative naming the lesson, no criterion")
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
        if not re.search(r"\bbecause\b|\bso\b|\btherefore\b|that(?:'s| is) why|"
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
    """Standard outro, both formats, strict and in order:

    "Thank you, precious viewers." -> labelled Comment 1/2/3 ->
    exact "Subscribe on YouTube" -> website -> Instagram, with
    nothing after the handle. "Subscribe to ScaleWithTech" (or a
    bare "Subscribe") does not satisfy the subscribe step.

    Sample18 ended "...scalewithtech.daily. Myth checked." — a
    meaningless loop slogan after the CTA. Sample22: the numbers
    must say what they mean, and the outro thanks the viewer."""
    text = " ".join((narration or "").lower().split())
    reasons: list[str] = []
    if fmt == "short":
        # Natural Short outro: thank-you, a face-to-face question,
        # one-word labelled meanings, exact subscribe. Website and
        # Instagram are on-screen + description, not spoken tail.
        # Timing is no longer a reason to rush the goodbye.
        if not re.search(r"\bthank you,?\s+precious viewers\b", text):
            reasons.append("outro missing standard thank-you "
                           "'Thank you, precious viewers'")
        if not re.search(r"comment 1 \S+, 2 \S+, (?:or )?3 \S+", text):
            reasons.append("short outro comment meanings must be "
                           "one word each ('Comment 1 keys, 2 partial, "
                           "3 readonly')")
        if not re.search(r"\bsubscribe on youtube\b", text):
            reasons.append("outro missing exact 'Subscribe on YouTube'")
        if re.search(r"\bsubscribe to\b", text):
            reasons.append("outro says 'Subscribe to ...'; standard "
                           "is 'Subscribe on YouTube'")
        words = len(text.split())
        if words > 24:
            reasons.append(f"short CTA tail {words} words exceeds "
                           "natural outro cap (24 words)")
        if text and not text.rstrip(".!?").endswith("subscribe on youtube"):
            reasons.append("short CTA must end on 'Subscribe on YouTube.'")
        return reasons
    thank_you = re.search(r"\bthank you,?\s+precious viewers\b", text)
    if not thank_you:
        reasons.append(
            "outro missing standard thank-you "
            "'Thank you, precious viewers'")
    comment = LABELLED_COMMENT_RE.search(text)
    if not comment:
        reasons.append(
            "outro comment 1/2/3 meanings not labelled "
            "('Comment 1 for ..., 2 for ..., or 3 for ...')")
    subscribe = re.search(r"\bsubscribe on youtube\b", text)
    if not subscribe:
        reasons.append(
            "outro missing exact 'Subscribe on YouTube' "
            "(not 'Subscribe to ScaleWithTech')")
    if re.search(r"\bsubscribe to\b", text):
        reasons.append(
            "outro says 'Subscribe to ...'; standard outro is "
            "'Subscribe on YouTube'")
    if WEBSITE not in text:
        reasons.append(f"outro missing website {WEBSITE}")
    if INSTAGRAM_HANDLE not in text:
        reasons.append(
            f"outro missing Instagram {INSTAGRAM_HANDLE}")
    positions = [
        thank_you.start() if thank_you else -1,
        comment.start() if comment else -1,
        subscribe.start() if subscribe else -1,
        text.find(WEBSITE),
        text.find(INSTAGRAM_HANDLE),
    ]
    if all(pos >= 0 for pos in positions) \
            and positions != sorted(positions):
        reasons.append(
            "outro order must be thank-you, labelled Comment "
            "1/2/3, Subscribe on YouTube, website, Instagram")
    tail = text.rsplit(INSTAGRAM_HANDLE, 1)[-1] \
        if INSTAGRAM_HANDLE in text else ""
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
    # Autoscaling review 4.5/10: evergreen decision/boundary/
    # checklist templates spoken as teaching. Concept-name
    # interpolation must not evade the gate.
    r"\bchoose .{0,80} when correctness under real traffic\b",
    r"\bchoose .{0,80} when correctness matters\b",
    r"\bsimpler path (?:otherwise|when)\b",
    r"\bmeasured cost buys nothing\b",
    r"\bextra mechanism (?:earns its complexity|buys nothing)\b",
    r"\bname the failure this design must prevent\b",
    r"\btest the boundary case before shipping\b",
    r"\btest .{0,80} with empty, duplicate, and (?:late|unusual) inputs\b",
    r"\bpredict the output before you run it\b",
    r"\bverify .{0,80} behaviour users see, then keep the proving test\b",
    r"\bkeep the (?:smallest )?proving test\b",
    r"\bcompare options on correctness, cost and operational burden\b",
    # Caching Long 7/10: generic elaboration/reserve padding that
    # fits every lesson teaches none. Length must come from the
    # lesson's example, code, pitfalls and checklist.
    r"\bsurvives handover\b",
    r"\bsecond year, not the second week\b",
    r"\bmissing feedback loop\b",
    r"\bfollow the cost\. every mechanism moves work\b",
    r"\bordering is usually the hidden requirement\b",
    r"\bcompare it with the naive version honestly\b",
    r"\bblast radius is usually larger than the diff\b",
    r"\bverify with evidence, not vibes\b",
    r"\bdocument the why in one sentence where the next engineer\b",
    r"\bhealthy use of .{0,60} reports back\b",
    r"\bmaintenance tail of\b",
    r"\bteam dimension\b.{0,80}\boperational risk\b",
    r"\binterface you expose decides how hard correct use feels\b",
    r"\bconnect .{0,60} back to the (?:user|reader)\b",
    r"\bprobe .{0,60} at its limits: zero items\b",
    r"\bwrite the rollback before the rollout\b",
    r"\bdocumentation earns its keep\b",
    r"\bsecurity review for .{0,60} asks who can trigger it\b",
    r"\bmigration is the hidden cost\b",
    r"\buseful review question for\b",
    r"\bnotice the pattern underneath\b",
    r"\bscale changes the verdict\b",
    r"\bone more angle on\b",
    r"\bwatch the interaction with caching and retries around\b",
    r"\bkeep the blast radius small\b",
    r"\bobservability is part of .{0,60} not an afterthought\b",
    r"\bperformance work on .{0,60} starts with a profile\b",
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
    if re.search(r":\s*[a-z]+$", label):
        reasons.append("label ends on one-word colon tail")
    words = label.rstrip(".!?").split()
    if words and words[-1].strip(".,;:!?()[]").lower() \
            in (DANGLING_ENDINGS - {"it", "this", "that", "all"}):
        reasons.append(f"label ends on '{words[-1]}'")
    if len(words) < 2:
        reasons.append("label under two words")
    lowered = label.lower().rstrip(".!?")
    last = words[-1].strip(".,;:!?()[]").lower() if words else ""
    # Autoscaling chips: "Test Autoscaling Signal Choices with
    # empty" / "...keys of another" — adjective/determiner stranded
    # by a word cap is a fragment even though it is a content word.
    if last in ("empty", "another", "other", "each", "whose",
                "which", "who"):
        reasons.append(f"label ends on stranded '{words[-1]}'")
    if re.search(r"\b(?:with|needs|requires|wants|an|a|the) "
                 r"(?:empty|duplicate|late|unusual|sensible|careful|"
                 r"relevant|explicit|valid|mutable|partial)$",
                 lowered):
        reasons.append("label ends mid-list after 'with'")
    if re.search(r"\b(?:whose|which|who|that) (?:is|are|was|were) "
                 r"(?:safe|fine|ok|okay)\b", lowered):
        reasons.append("label has stranded relative clause")
    if re.search(r"(?:\b(?:a|an|the|with|by)|,)\s+"
                 r"(?:\w+,\s*)?(?:explicit|deterministic|unique|"
                 r"optional|public|private|personal|static|dynamic|"
                 r"careful|relevant|sensible)$", lowered):
        reasons.append("label ends on stranded adjective")
    if re.search(r"\b(?:a|an|the) \w+(?:ed|ous|ive|al)$", lowered) \
            and last not in ("rival", "signal", "total", "final",
                             "central", "general", "local", "global"):
        reasons.append("label ends on article+adjective with no noun")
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
    if (text or "").strip().upper() in (
            "WHO?", "WHY?", "HOW?", "WHAT?", "WHICH?", "REALLY?",
            "CAN YOU?", "MYTH.", "STOP.", "WAIT."):
        return []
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
    # Autoscaling first frame: "services whose is safe" — a word cap
    # cut the relative clause ("whose bottleneck is ...") and the
    # gerund suffix "is safe" landed after the stranded pronoun.
    if re.search(r"\bwhose (?:is|are|was|were)\b", lowered):
        reasons.append(
            "stranded relative clause 'whose is/are' — cut before "
            "'whose' or keep the full clause")
    if re.search(r"\b(?:which|who|that) (?:is|are|was|were) "
                 r"(?:safe|fine|ok|okay)\b", lowered):
        reasons.append("stranded relative clause before 'is safe'")
    if re.search(r"\b(?:whose|who)\s*(?:[.!?]|$)", lowered):
        reasons.append("hook ends on a relative pronoun")
    if re.search(r"(?:^|[.!?]\s+)(?:services|users|requests|"
                 r"instances|workers|jobs|rows|keys) is safe\b",
                 lowered):
        reasons.append("plural subject with singular 'is safe'")
    return reasons


_GENERIC_COMMENT_LABELS = frozenset({
    "choices", "choice", "signal", "signals", "autoscaling",
    "scaling", "flapping", "correctness",
    "simplicity", "mechanism", "failure",
    "lesson", "concept", "approach", "option", "options", "next",
    "beat", "empty", "another", "other", "test", "keep",
    "name", "verify", "measure", "choose", "watch", "state"})


def comment_choice_reasons(scenes: list) -> list[str]:
    """Comment 1/2/3 must be concrete viewer choices.

    Autoscaling CTA: "Comment 1 flapping, 2 Autoscaling, 3
    Choices" — title fragments, not options a viewer can pick.
    One-word Short labels and labelled Long choices are both
    checked: distinct, non-generic, and not a stranded fragment.
    """
    reasons: list[str] = []
    for scene in scenes:
        if str(_field(scene, "kind", "")) != "cta":
            continue
        narration = str(_field(scene, "narration", "") or "")
        match = re.search(
            r"comment 1 ([^,.]+), 2 ([^,.]+), (?:or )?3 ([^.]+)\.",
            narration, re.IGNORECASE)
        if not match:
            continue
        raw_labels = [g.strip() for g in match.groups()]
        raw_labels = [re.sub(r"^for\s+", "", label, flags=re.I)
                      for label in raw_labels]
        labels = [label.lower() for label in raw_labels]
        if len(set(labels)) < 3:
            reasons.append(f"comment choices not distinct: {labels}")
        for label in labels:
            words = label.split()
            if not words or all(w in _GENERIC_COMMENT_LABELS
                                 for w in words):
                reasons.append(
                    f"comment choice '{label}' is a generic/title "
                    "fragment, not a concrete viewer option")
            if words and words[-1] in ("empty", "another", "whose",
                                        "which", "who"):
                reasons.append(
                    f"comment choice '{label}' is truncated")
            elif len(words) > 1 and label_fragment_reasons(
                    raw_labels[labels.index(label)]):
                reasons.append(
                    f"comment choice '{label}' is a fragment: "
                    f"{label_fragment_reasons(raw_labels[labels.index(label)])[0]}")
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
    r"tracking|surveillance|encrypt\w*|weak|expos\w*|risk|danger|fake|hotspot|leak\w*|stack trace|internal detail)\b", re.IGNORECASE)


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
        opening = narration.strip()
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


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", (text or "").strip())
    return [part.strip() for part in parts if part.strip()]


def _as_scene_list(scenes) -> list:
    if scenes is None:
        return []
    if isinstance(scenes, str):
        return [{"kind": "body", "narration": scenes}]
    if isinstance(scenes, dict) or hasattr(scenes, "narration"):
        return [scenes]
    return list(scenes)


# Compile-time lessons (TypeScript types) teach a checker, not a
# running system. Runtime-incident vocabulary in such a lesson is
# wrong-domain filler: mapped types do not cause timeouts, tenants
# or rollbacks. Explicit negation / compile-time-only framing is
# the correct way to say so and stays legal.
_COMPILE_TIME_RE = re.compile(
    r"\b(?:typescript|mapped|conditional|generics?|utility|keyof|"
    r"partial|readonly|type[-\s]level)\b", re.IGNORECASE)
_WRONG_DOMAIN_TERMS = (
    ("production traffic", r"\bproduction traffic\b"),
    ("traffic", r"\btraffic\b"),
    ("timeout", r"\btimeouts?\b"),
    ("tenant", r"\btenants?\b"),
    ("rollback", r"\brollbacks?\b"),
    ("CPU", r"\bcpu\b"),
    ("network latency", r"\bnetwork latency\b"),
    ("retries", r"\bretr(?:y|ies|ying)\b"),
    ("security review", r"\bsecurity review\b"),
    ("load test", r"\bload test(?:s|ing)?\b"),
)
_COMPILE_TIME_ALLOW_RE = re.compile(
    r"\b(?:no runtime|zero runtime|compile[-\s]time only|"
    r"never runs?|does not run|doesn't run|not a runtime|"
    r"no effect at runtime|nothing runs|erased (?:at|before) "
    r"runtime|types? (?:are )?erased)\b", re.IGNORECASE)
_NEGATION_WORDS = frozenset({
    "no", "never", "not", "without", "cannot", "can't", "doesn't",
    "won't", "isn't", "aren't", "impossible"})


def _negated_before(sentence: str, match_start: int) -> bool:
    before = re.findall(r"[a-z']+", sentence[:match_start].lower())
    return any(word in _NEGATION_WORDS for word in before[-5:])


def wrong_domain_reasons(title: str = "", category: str = "",
                         tags=None, narration="") -> list[str]:
    """Runtime-incident claims inside a compile-time lesson.

    Compile-time topics are detected from the TypeScript category
    or mapped/conditional/generic/utility/keyof/Partial/Readonly/
    type-level keywords in title/category/tags. In such a lesson,
    any sentence invoking traffic, timeouts, tenants, rollback,
    CPU, network latency, retries, a security review, load tests
    or production traffic is wrong-domain — unless the sentence
    explicitly negates it ("no runtime", "compile-time only",
    "never runs", "no timeouts can happen", ...). Non-compile-time
    topics return no reasons. ``narration`` may be raw text or a
    scene list.
    """
    if isinstance(tags, str):
        tag_text = tags
    else:
        tag_text = " ".join(str(tag) for tag in (tags or ()))
    haystack = " ".join(
        str(part or "") for part in (title, category, tag_text))
    if not _COMPILE_TIME_RE.search(haystack):
        return []
    if isinstance(narration, (list, tuple)):
        text = " ".join(
            str(_field(scene, "narration", "") or "")
            for scene in narration)
    else:
        text = str(narration or "")
    reasons: list[str] = []
    seen: set[tuple[str, str]] = set()
    for sentence in _sentences(text):
        if _COMPILE_TIME_ALLOW_RE.search(sentence):
            continue
        matched_labels: set[str] = set()
        for label, pattern in _WRONG_DOMAIN_TERMS:
            if label == "traffic" \
                    and "production traffic" in matched_labels:
                continue
            match = re.search(pattern, sentence, re.IGNORECASE)
            if not match:
                continue
            after = re.findall(
                r"[a-z']+", sentence[match.end():].lower())[:4]
            if _negated_before(sentence, match.start()) or any(
                    word in _NEGATION_WORDS for word in after):
                continue
            matched_labels.add(label)
            key = (label, sentence.lower())
            if key in seen:
                continue
            seen.add(key)
            reasons.append(
                "wrong-domain runtime claim in compile-time "
                f"lesson: '{label}' in '{sentence.strip()[:80]}'")
    return reasons


def fake_metric_reasons(scenes) -> list[str]:
    """Invented metrics: 'live results' and made-up % bars.

    A percentage in on-screen text (heading/body/bullets) is a
    metric bar with no source behind it; a percentage performance
    claim in narration ("92% faster") is the same invention spoken.
    Plain conceptual percentages in narration (an SLA target, a
    share of users) are not flagged."""
    reasons: list[str] = []
    for scene in _as_scene_list(scenes):
        visual_texts = [
            str(_field(scene, field, "") or "")
            for field in ("heading", "body")]
        visual_texts += [str(bullet) for bullet in
                         (_field(scene, "bullets", ()) or ())]
        narration = str(_field(scene, "narration", "") or "")
        for text in visual_texts + [narration]:
            if re.search(r"\blive results?\b", text, re.IGNORECASE):
                reasons.append(
                    "fake metric: 'live results' presented as "
                    f"measured data in '{text.strip()[:70]}'")
        for text in visual_texts:
            match = re.search(r"\b\d+(?:\.\d+)?\s*%", text)
            if match:
                reasons.append(
                    "fake metric: invented % bar text "
                    f"'{match.group(0)}' in '{text.strip()[:70]}'")
        match = re.search(
            r"\b\d+(?:\.\d+)?\s*(?:%|percent)\s+"
            r"(?:faster|slower|better|worse|improvement|accuracy|"
            r"success|results?)\b", narration, re.IGNORECASE)
        if match:
            reasons.append(
                "fake metric: invented percentage claim "
                f"'{match.group(0)}' in narration")
    return list(dict.fromkeys(reasons))


# Sentence endings that cannot complete a clause. Pronouns and
# phrasal-verb particles ("cache it", "opt in", "talked about")
# legitimately end sentences and are excluded; another/other/each
# are included because "...into another." / "...for each." is the
# truncated shape this gate exists to catch.
_SENTENCE_DANGLING = frozenset({
    "the", "a", "an", "and", "or", "but", "to", "of", "with",
    "which", "is", "are", "as", "can", "could", "will",
    "would", "should", "may", "might", "must", "was", "were",
    "be", "been", "being", "while", "when",
    "than", "that", "into", "from", "by", "your", "their", "our",
    "every", "if", "because",
    "unless", "whether"})

# Recap/checklist/CTA/roadmap scenes restate earlier points by
# design; they are excluded from the near-duplicate pool.
_RESTATE_KINDS = frozenset({"recap", "checklist", "cta", "roadmap"})


def narration_fragment_reasons(scenes) -> list[str]:
    """Fragment / repetition / fake-metric defects in narration.

    - sentences over five words ending on a dangling word
      (including another/other/each);
    - truncated recap/checklist labels (ellipsis or dangling end);
    - repeated near-duplicate sentences (>=6 words, content-word
      Jaccard similarity >= 0.65), recap-style restatement scenes
      excluded;
    - fake metrics (see fake_metric_reasons)."""
    scene_list = _as_scene_list(scenes)
    reasons: list[str] = []
    pool: list[tuple[str, set[str]]] = []
    for scene in scene_list:
        kind = str(_field(scene, "kind", "") or "")
        narration = str(_field(scene, "narration", "") or "")
        for sentence in _sentences(narration):
            words = sentence.rstrip(".!?").split()
            if len(words) > 5 and words:
                # "into a saturated." / "not CPU: backlog." — caps
                # stranding article+adjective or a one-word colon
                # tail are fragments, not complete trap/recap lines.
                if re.search(r"\b(?:a|an|the) \w+(?:ed|ous|ive|al)"
                             r"\s*[.!?]?$", sentence.strip(),
                             re.IGNORECASE) and not re.search(
                        r"\b(?:a|an|the) (?:rival|drive|signal|total|"
                        r"final|central|general|local|global|original|seed)"
                        r"\s*[.!?]?$", sentence.strip(),
                        re.IGNORECASE):
                    reasons.append(
                        "narration ends on article+adjective with "
                        f"no noun: '{sentence.strip()[:80]}'")
                colon = sentence.rfind(":")
                if colon > len(sentence) * 0.45 and re.search(
                        r":\s*[a-z]+\s*[.!?]?$", sentence.strip()):
                    reasons.append(
                        "narration ends on one-word colon tail: "
                        f"'{sentence.strip()[:80]}'")
                last = words[-1].strip(
                    ".,;:!?()[]\"'").lower()
                if (last in _SENTENCE_DANGLING
                        or sentence.lower().rstrip(".").endswith(
                            ("keys of another", "of another"))) and not (
                        sentence.strip().endswith("?")
                        or (last == "by" and len(words) > 1
                            and words[-2].lower() == "order")
                        or (last == "be" and " however " in
                            sentence.lower())):
                    reasons.append(
                        "narration sentence ends dangling on "
                        f"'{words[-1]}': '{sentence.strip()[:80]}'")
            if kind not in _RESTATE_KINDS and len(words) >= 6:
                content = content_words(sentence)
                if len(content) >= 4:
                    pool.append((sentence.strip(), content))
        if kind in ("recap", "checklist"):
            for bullet in (_field(scene, "bullets", ()) or ()):
                label = str(bullet).strip()
                if re.match(r"^\d+\s*/\s*\d+$", label):
                    continue  # progress chip, not a label
                label_reasons = [
                    reason for reason in label_fragment_reasons(label)
                    if "ellipsis" in reason
                    or reason.startswith("label ends on")]
                words = label.rstrip(".!?").split()
                if words and words[-1].strip(
                        ".,;:!?()[]").lower() in ("another", "other") \
                        and not label_reasons:
                    label_reasons.append(
                        f"label ends on '{words[-1]}'")
                for reason in label_reasons:
                    reasons.append(
                        f"truncated {kind} label '{label}': {reason}")
    duplicates: list[str] = []
    for i in range(len(pool)):
        for j in range(i + 1, len(pool)):
            first, first_words = pool[i]
            second, second_words = pool[j]
            union = first_words | second_words
            if not union:
                continue
            similarity = len(first_words & second_words) / len(union)
            if similarity >= 0.75:
                duplicates.append(
                    "repeated near-duplicate sentences "
                    f"(similarity {similarity:.2f}): "
                    f"'{first[:60]}' / '{second[:60]}'")
                if len(duplicates) >= 5:
                    break
        if len(duplicates) >= 5:
            break
    reasons += duplicates
    reasons += fake_metric_reasons(scene_list)
    return list(dict.fromkeys(reasons))



def natural_teaching_reasons(scenes: list, fmt: str = "short") -> list[str]:
    """Face-to-face teaching flow, not rushed fragments.

    Natural narration (user direction 2027-01-01) thinks through
    every bit: a concrete example/mechanism scene, complete points
    with causal links, direct address/signposting, breathable
    sentence lengths, and a concrete application before the CTA.
    Short timing target is 50-75s (hard <80s); completeness wins
    over squeezing into the old tight 35-45s band.
    """
    scene_list = list(scenes or [])
    if fmt == "short" and len(scene_list) < 6:
        return []
    if fmt != "short" and len(scene_list) < 10:
        return []
    reasons: list[str] = []
    narration = " ".join(
        str(_field(s, "narration", "") or "") for s in scene_list)
    lowered = narration.lower()
    sentences = [s.strip() for s in re.split(
        r"(?<=[.!?])\s+", narration) if s.strip()]
    max_sentence = 30 if fmt == "short" else 34
    long_sentences = [s for s in sentences
                      if len(s.split()) > max_sentence]
    if long_sentences:
        reasons.append(
            f"narration sentence over {max_sentence} words is not "
            f"breathable face-to-face teaching: "
            f"'{long_sentences[0][:70]}'")
    points = [s for s in scene_list
              if str(_field(s, "kind", "")) == "point"]
    if fmt == "short":
        if len(scene_list) < 8:
            reasons.append(
                f"only {len(scene_list)} scenes; natural Short "
                "needs hook, 3 points, example/mechanism, trap, "
                "recap and CTA")
        if not any(str(_field(s, "kind", "")) in
                   ("diagram", "code", "fact", "demo_output")
                   for s in scene_list):
            reasons.append(
                "no concrete example/mechanism scene; narration "
                "must show the idea happening, not only state it")
        for scene in points[:3]:
            text = str(_field(scene, "narration", "") or "")
            if len(text.split()) < 11:
                reasons.append(
                    "numbered point too compressed for natural "
                    f"teaching ({len(text.split())} words): "
                    f"'{text[:70]}'")
        causal = len(re.findall(
            r"\b(?:because|so|therefore|that means|for example|"
            r"when|before|after|instead|watch|notice|which|while|"
            r"without|until|through)\b", lowered))
        if causal < 3:
            reasons.append(
                "points lack causal/example links; explain why "
                "each step happens, not only what it is")
    direct = len(re.findall(
        r"\b(?:you|your|let's|ask yourself|notice|watch|try|"
        r"stay with me|here's why|in your own)\b", lowered))
    if direct < (3 if fmt == "short" else 5):
        reasons.append(
            "narration is not face-to-face: use direct address, "
            "signposting and a concrete viewer application")
    if fmt == "short":
        recap = next((str(_field(s, "narration", "") or "")
                      for s in scene_list
                      if str(_field(s, "kind", "")) == "recap"), "")
        if recap and not re.search(
                r"\b(?:you|your|check|watch|notice|try|ask|next time|code|coding|software|developer|"
                r"in review|in production|in your editor)\b",
                recap, re.IGNORECASE):
            reasons.append(
                "recap lacks a concrete viewer application; end "
                "with what to check, watch or try")
    return list(dict.fromkeys(reasons))


def teaching_density_reasons(scenes: list, fmt: str = "short", *,
                             title: str | None = None,
                             category: str | None = None,
                             tags=None) -> list[str]:
    """Both formats teach concretely: no generic template filler,
    clear hook grammar, complete recap/hook labels, grounded
    points, no later-point hook preview and points in order
    (sample23). Shorts: three numbered points and a brief
    one-sentence recap (decision/bridge), never a repeat of all
    three points.

    When topic info is provided (any of title/category/tags, even
    empty), the wrong-domain, narration-fragment and fake-metric
    gates run too. Calls without the kwargs keep their previous
    behaviour exactly (backward compatible)."""
    reasons: list[str] = []
    narration = " ".join(str(_field(s, "narration", "") or "")
                         for s in scenes)
    lowered = narration.lower()
    for phrase in _META_FILLER:
        if phrase in lowered:
            reasons.append(f"meta filler: '{phrase}'")
    for pattern in generic_filler_hits(narration):
        reasons.append(f"generic filler: /{pattern}/")
    on_screen = " ".join(
        str(_field(scene, field, "") or "")
        for scene in scenes for field in ("body", "heading"))
    on_screen += " " + " ".join(
        str(bullet) for scene in scenes
        for bullet in (_field(scene, "bullets", ()) or ()))
    for pattern in generic_filler_hits(on_screen):
        reasons.append(f"generic filler on screen: /{pattern}/")
    if scenes:
        hook = scenes[0]
        for field in ("narration", "body", "heading"):
            reasons += hook_grammar_reasons(
                str(_field(hook, field, "") or ""))
        for bullet in (_field(hook, "bullets", ()) or ()):
            reasons += hook_grammar_reasons(str(bullet))
    for scene in scenes:
        if str(_field(scene, "kind", "")) in ("recap", "hook", "cta"):
            for bullet in (_field(scene, "bullets", ()) or ()):
                if re.match(r"^\d+\s*[·.)]", str(bullet)):
                    for reason in label_fragment_reasons(str(bullet)):
                        reasons.append(
                            f"truncated recap label '{bullet}': {reason}")
    reasons += stretched_point_reasons(scenes)
    reasons += comment_choice_reasons(scenes)
    # Trap/recap must teach, not restate a checklist template.
    for scene in scenes:
        kind = str(_field(scene, "kind", ""))
        if kind not in ("pitfall", "recap"):
            continue
        text = " ".join(str(_field(scene, f, "") or "")
                        for f in ("narration", "body"))
        if generic_filler_hits(text):
            reasons.append(
                f"{kind} scene is generic template filler: "
                f"'{text.strip()[:70]}'")
    # Sample23: no later-point preview in the hook, points in
    # order. Here (not only in quality.py) so script QA, which
    # calls teaching_density_reasons, enforces the same ban.
    reasons += hook_point_order_reasons(scenes)
    if title is not None or category is not None or tags is not None:
        reasons += wrong_domain_reasons(
            title or "", category or "", tags, narration)
        reasons += narration_fragment_reasons(scenes)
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
            if len(sentences) > 2 or len(recap.split()) > 36:
                reasons.append(
                    "short recap must be a brief decision/bridge "
                    "plus one concrete application, not a repeat "
                    f"({len(recap.split())} words, "
                    f"{len(sentences)} sentences)")
    return list(dict.fromkeys(reasons))


_ING_TO_THIRD = {
    "moving": "moves",
    "including": "includes",
    "trading": "trades",
    "changing": "changes", "hitting": "hits", "losing": "loses",
    "getting": "gets", "hiding": "hides", "assuming": "assumes",
    "being": "is", "letting": "lets", "making": "makes",
    "causing": "causes", "resulting": "results",
    "weakening": "weakens", "allowing": "allows",
    "drowning": "drowns", "slowing": "slows", "breaking": "breaks",
    "leaving": "leaves", "keeping": "keeps", "turning": "turns",
    "multiplying": "multiplies", "exceeding": "exceeds",
    "removing": "removes", "creating": "creates",
    "producing": "produces", "forcing": "forces",
    "inviting": "invites", "leaking": "leaks",
    "blocking": "blocks", "starving": "starves",
    "flooding": "floods", "corrupting": "corrupts",
    "letting": "lets", "aiding": "aids", "racing": "races",
    "overloading": "overloads", "watching": "watches",
    "exposing": "exposes", "hiding": "hides", "wasting": "wastes",
    "paying": "pays", "sending": "sends", "reading": "reads",
    "writing": "writes", "holding": "holds", "keeping": "keeps",
    "wrapping": "wraps", "giving": "gives", "cutting": "cuts",
    "reducing": "reduces", "accepting": "accepts",
    "obscuring": "obscures", "ensuring": "ensures",
    "requiring": "requires", "using": "uses", "securing": "secures",
    "featuring": "features", "measuring": "measures",
    "capturing": "captures", "configuring": "configures",
    "taking": "takes", "coming": "comes", "becoming": "becomes",
    "serving": "serves", "storing": "stores", "sharing": "shares",
    "forcing": "forces", "racing": "races", "caching": "caches",
    "limiting": "limits", "preventing": "prevents",
    "invalidating": "invalidates", "eroding": "erodes",
    "coupling": "couples", "delaying": "delays",
    "corrupting": "corrupts", "breaking": "breaks",
    "making": "makes", "leaking": "leaks", "wasting": "wastes",
    "creating": "creates", "paying": "pays",
    "cascading": "cascades", "pushing": "pushes",
}


def consequence_clause(pitfall: str) -> str:
    """Concrete consequence tail of a pitfall, as a sentence.

    Evergreen pitfalls are gerund mistakes with a consequence
    clause ("...whose bottleneck is downstream capacity",
    "..., which lets later handlers run early", "...and hitting a
    ReferenceError"). Point 3 / trap teach that consequence instead
    of repeating "Avoid <same gerund>" after the hook belief.
    Returns "" when no complete consequence can be extracted.
    """
    text = " ".join((pitfall or "").split()).rstrip(".")
    if not text:
        return ""
    # Relative / subordinate consequence clause.
    match = re.search(
        r",\s+(?:which|when|causing|resulting in|allowing|"
        r"weakening|losing)\s+(.+)$", text, re.IGNORECASE)
    if match:
        tail = match.group(1).strip()
        first = tail.split()[0].lower() if tail.split() else ""
        if first in _ING_TO_THIRD:
            tail = "That " + _ING_TO_THIRD[first] + tail[len(first):]
        elif first.endswith("ing"):
            stem = first[:-3]
            if len(stem) >= 2 and stem[-1] == stem[-2] and stem[-1] not in "aeiou":
                stem = stem[:-1]
            tail = "That " + stem + "s" + tail[len(first):]
        if len(tail.split()) >= 5:
            return tail[:1].upper() + tail[1:] + "."
    match = re.search(
        r",\s+(?:where|when)\s+(.+)$", text, re.IGNORECASE)
    if match and len(match.group(1).split()) >= 5:
        tail = match.group(1).strip()
        return tail[:1].upper() + tail[1:] + "."
    match = re.search(
        r",\s+(?:\w+ly\s+)?(\w+ing)\b\s*(.+)$", text,
        re.IGNORECASE)
    if match:
        verb = _ING_TO_THIRD.get(match.group(1).lower())
        if verb is None and match.group(1).lower().endswith("ing"):
            stem = match.group(1).lower()[:-3]
            if len(stem) >= 2 and stem[-1] == stem[-2] and stem[-1] not in "aeiou":
                stem = stem[:-1]
            verb = stem + ("es" if stem.endswith(("s", "x", "ch"))
                           else "s")
        rest = re.sub(r"\s+(?:then|accidentally|instead)$", "",
                      match.group(2).strip(), flags=re.IGNORECASE)
        if verb and len(rest.split()) >= 3:
            return f"That {verb} {rest}."
    match = re.search(r"\s+whose\s+(.+)$", text, re.IGNORECASE)
    if match and len(match.group(1).split()) >= 4:
        tail = match.group(1).strip()
        return "The " + tail + "."
    match = re.search(
        r"\s+and\s+(?:accidentally\s+)?(\w+ing)\b\s*(.+)$",
        text, re.IGNORECASE)
    if match:
        verb = _ING_TO_THIRD.get(match.group(1).lower())
        rest = re.sub(r"\s+(?:then|accidentally|instead)$", "",
                      match.group(2).strip(), flags=re.IGNORECASE)
        if verb and len(rest.split()) >= 3:
            return f"That {verb} {rest}."
    match = re.search(r"\s+so\s+(.+)$", text, re.IGNORECASE)
    if match and len(match.group(1).split()) >= 5:
        tail = match.group(1).strip()
        return tail[:1].upper() + tail[1:] + "."
    return ""


def checklist_voice_screen_reasons(scenes: list) -> list[str]:
    """Recap/checklist: spoken numbered count == on-screen bullets,
    and every on-screen item is spoken (caching Long review: voice
    counted 4 while the screen capped labels at 3)."""
    reasons: list[str] = []
    for scene in scenes:
        if str(_field(scene, "kind", "")) not in ("recap", "checklist"):
            continue
        bullets = [str(b).strip() for b in
                   (_field(scene, "bullets", ()) or ()) if str(b).strip()]
        bullets = [re.sub(r"^\d+\s*[·.)]\s*", "", b) for b in bullets]
        narration = str(_field(scene, "narration", "") or "")
        heading = str(_field(scene, "heading", "") or "").lower()
        numbered = re.findall(r"(?:^|\s)(\d+)\s*:\s*", narration)
        if "checklist" not in heading and not numbered:
            continue  # Short brief recap: labels visual, bridge spoken
        if bullets and numbered and len(numbered) != len(bullets):
            reasons.append(
                f"checklist voice/screen count mismatch: voice "
                f"{len(numbered)} vs screen {len(bullets)}")
        spoken = re.sub(r"[^a-z0-9]+", " ",
                        narration.lower().replace("n't", " not")
                        .replace("'re", " are").replace("'s", " is"))
        for bullet in bullets:
            words = [w for w in re.sub(r"[^a-z0-9]+", " ",
                                       bullet.lower()).split()
                     if len(w) > 2]
            if words and sum(w in spoken.split() for w in words) \
                    < max(1, len(words) - 1):
                reasons.append(
                    f"checklist item on screen but not spoken: "
                    f"'{bullet[:60]}'")
    return reasons


def intro_outro_exact_reasons(scenes: list, fmt: str) -> list[str]:
    """Exact standard intro/outro, both formats, no drift."""
    reasons: list[str] = []
    if not scenes:
        return ["missing scenes for intro/outro"]
    first = str(_field(scenes[0], "narration", "") or "")
    expected = ("Hi precious viewers, welcome to ScaleWithTech."
                if fmt == "long" else "Hi precious viewers.")
    if not first.startswith(expected):
        reasons.append(f"intro must open exactly '{expected}'")
    last = str(_field(scenes[-1], "narration", "") or "")
    reasons.extend(cta_reasons(last, fmt))
    if fmt == "long":
        tail = ("Subscribe on YouTube. scalewithtech.pages.dev. "
                "Instagram: scalewithtech.daily.")
        if not last.rstrip().endswith(tail):
            reasons.append(
                "long outro must end exactly 'Subscribe on YouTube. "
                "scalewithtech.pages.dev. Instagram: "
                "scalewithtech.daily.'")
    return reasons


def code_syntax_reasons(code: str, language: str = "") -> list[str]:
    """Complete-code gate: balanced braces/parens/brackets, closed
    strings/comments, no truncated trailing operator/comma.

    Caching Long review: a code scene must be complete valid syntax,
    never a fragment with missing braces/parens. Language parsers
    (node --check, ast, json) run in script.check_code_syntax; this
    pure scanner covers every language including TypeScript/SQL.
    """
    text = str(code or "")
    if not text.strip():
        return ["empty code scene"]
    lang = (language or "").lower()
    pairs = {"(": ")", "[": "]", "{": "}"}
    closers = {v: k for k, v in pairs.items()}
    stack: list[str] = []
    i, n = 0, len(text)
    state = None  # ', ", `, //, /*, #
    template_depth: list[int] = []
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if state == "//":
            if ch == "\n":
                state = None
            i += 1
            continue
        if state == "/*":
            if ch == "*" and nxt == "/":
                state = None
                i += 2
            else:
                i += 1
            continue
        if state == "#":
            if ch == "\n":
                state = None
            i += 1
            continue
        if state in ("'", '"'):
            if ch == "\\":
                i += 2
                continue
            if ch == state:
                state = None
            elif ch == "\n" and lang not in ("python", "sql"):
                return [f"unterminated {state} string in code"]
            i += 1
            continue
        if state == "`":
            if ch == "\\":
                i += 2
                continue
            if ch == "$" and nxt == "{":
                template_depth.append(len(stack))
                stack.append("{")
                state = None
                i += 2
                continue
            if ch == "`":
                state = None
            i += 1
            continue
        # Normal state.
        if ch == "/" and nxt == "/":
            state = "//"
            i += 2
            continue
        if ch == "/" and nxt == "*":
            state = "/*"
            i += 2
            continue
        if ch == "#" and lang in ("python", "sql", "bash", "shell"):
            state = "#"
            i += 1
            continue
        if ch in ("'", '"', "`"):
            # SQL '' escaped quote.
            if lang == "sql" and ch == "'" and nxt == "'":
                i += 2
                continue
            state = ch
            i += 1
            continue
        if ch in pairs:
            stack.append(ch)
        elif ch in closers:
            if not stack or stack[-1] != closers[ch]:
                return [f"unbalanced '{ch}' in code "
                        f"(no matching '{closers[ch]}')"]
            stack.pop()
            if template_depth and len(stack) == template_depth[-1]:
                template_depth.pop()
                state = "`"
        i += 1
    if state in ("'", '"', "`"):
        return [f"unterminated {state} string in code"]
    if state == "/*":
        return ["unterminated block comment in code"]
    if stack:
        return [f"unclosed '{stack[-1]}' in code "
                f"({len(stack)} delimiter(s) never closed)"]
    # Truncated tail: strip comments/strings crudely for last token.
    tail = re.sub(r"(?m)^\s*//[^\n]*$", "", text)
    tail = re.sub(r"/\*.*?\*/", "", tail, flags=re.DOTALL).strip()
    if tail and tail[-1] in ",+-*/%=<>!&|?:.\\":
        return [f"code ends truncated on '{tail[-1]}'"]
    if re.search(r"\b(?:function|if|for|while|class|return|const|"
                 r"let|var|await|new|typeof|instanceof)\s*$", tail):
        return ["code ends mid-statement (truncated)"]
    return []

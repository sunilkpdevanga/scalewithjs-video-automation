"""Inexhaustible evergreen backup catalogue (fully offline, embedded).

Layers, in selection order (see pipeline.py):
1. Trending topics from free public sources (trending.py): a
   200-candidate quality pool, quality-weighted random selection,
   evergreen top-up only when trending falls short. Duplicate
   exclusion is against published/uploaded channel videos only —
   generated-but-unpublished samples/artifacts never count.
2. This evergreen engine: concept entries across the pillars with
   real definitions/pitfalls/facts (concepts_data.py), combinatorially
   expanded by editorial angle x level x focus into a virtual
   catalogue of tens of thousands of distinct episodes. Automatic
   selection draws only the 320 coding concepts (16 coding pillars);
   Career/Tech Facts concepts are manual-only so coding slots in the
   70/30 content mix stay genuinely coding (see topics.py).
3. The hand-curated coding seed topics (topics_data.py, 89 of 99 in
   coding pillars), interleaved into the backup rotation so the
   premium seeds keep appearing with rotating angles.

Maths: 320 coding concepts x 10 angles x 3 levels x 6 focuses =
57,600 distinct combinations per format — decades of coding slots
before a combination repeats, and the trending layer means most
coding days use a fresh topic anyway. Selection is a deterministic
hash permutation over the virtual space (Feistel + cycle-walking),
so episodes never repeat within the space and re-runs are
reproducible. Curiosity slots draw from curiosity_data.py instead.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from functools import lru_cache
from datetime import date

from .config import ANGLE_IDS
from .concepts_data import CONCEPTS
from .models import Topic
from .teaching_qa import consequence_clause, point_fragment_reasons
from .topics import CODING_CATEGORIES, EPOCH, rotation_pick

LEVELS = ("beginner", "intermediate", "advanced")
FOCUSES = ("fundamentals", "debugging", "performance", "testing",
           "production", "interview-prep")

_CATEGORY_APPLICATION = {
    "JavaScript": "You meet {name} in everyday JavaScript, and understanding it explains behaviour that otherwise looks like magic in reviews and debugging",
    "TypeScript": "In a TypeScript codebase, {name} is where type safety either protects you or quietly stops helping",
    "React": "In React, {name} shapes how components render, update and stay predictable as an app grows",
    "Next.js": "In Next.js, {name} affects what runs on the server, what ships to the browser, and how fast pages feel",
    "Microfrontends": "In a microfrontend system, {name} decides whether independently deployed UI pieces compose into one fast, coherent product or fight each other in the browser",
    "Node.js": "On the server with Node.js, {name} influences throughput, reliability and how failures behave under load",
    "Backend": "In backend engineering, {name} is a design decision with consequences for correctness, scale and operability",
    "Microservices": "In a microservices system, {name} decides whether independently deployed services stay loosely coupled and observable or fail together as one distributed monolith",
    "Databases": "With databases, {name} decides whether queries stay fast and data stays correct as tables grow",
    "APIs": "In API design, {name} determines whether clients can evolve safely or break with every release",
    "Security": "For security, {name} is about safe defaults: the protection must hold even when developers are in a hurry",
    "Testing": "In testing, {name} separates suites that catch real bugs from suites that only slow the team down",
    "Browser & Performance": "In the browser, {name} directly affects how fast and responsive a page feels to real users",
    "DevOps & Cloud": "In DevOps and cloud work, {name} is what keeps deployments boring, observable and reversible",
    "System Design": "In system design, {name} is a trade-off you choose deliberately, with costs you can explain",
    "AI Engineering": "In AI engineering, {name} separates demos that impress from systems that behave reliably in production",
    "Career": "For your career, {name} is visible in interviews, code reviews and the work senior engineers trust you with",
    "Tech Facts": "Knowing {name} explains why modern tools behave the way they do, instead of treating them as magic",
}

_LEVEL_POINT = {
    "beginner": "Start with the smallest example that shows {name} working, run it, and change one thing at a time until the behaviour is predictable",
    "intermediate": "The next step is edge cases: where {name} breaks, what it costs, and how it interacts with the code around it",
    "advanced": "At senior level the discussion is trade-offs: when {name} is the right tool, when it is not, and how you would prove it",
}

_FOCUS_POINT = {
    "fundamentals": "The fundamentals to lock in are the mechanism, the inputs and outputs, and the failure mode at the edge",
    "debugging": "When {name} misbehaves, shrink the problem to the smallest reproduction and inspect actual values instead of guessing",
    "performance": "For performance, measure before optimising: {name} only matters where profiling shows real cost",
    "testing": "Test {name} at the boundary: the happy path, the empty case, and the failure you most fear in production",
    "production": "In production, make {name} explicit in code, observable in logs, and covered by a test named after the failure",
    "interview-prep": "In an interview, explain {name} as mechanism, trade-off and example, in that order, without memorised definitions",
}

_ANGLE_POINT = {
    "core": "Keep the mental model simple: what goes in, what the mechanism does, what comes out, and what can fail",
    "common-mistake": "The mistake survives code review because it looks reasonable, so name it explicitly and test against it",
    "interview": "A strong answer adds the trade-off and an example; that is what separates memorisation from understanding",
    "real-world": "Real projects add messy data, deadlines and legacy code, so the robust version matters more than the clever one",
    "comparison": "Compare the named options on the failure each one prevents, then choose for your constraints, not fashion",
    "checklist": "Turn it into a checklist you run before shipping, so quality does not depend on memory or mood",
    "myth-busting": "Check the claim against documentation and a tiny experiment; folklore is not evidence",
    "performance": "Profile first, optimise the measured bottleneck, and re-measure; intuition about speed is often wrong",
    "security": "Assume hostile input and tired developers: safe defaults and explicit validation beat good intentions",
    "career": "Being able to explain this clearly is itself a career skill, in reviews, interviews and design discussions",
}


@dataclass(frozen=True)
class Concept:
    category: str
    name: str
    definition: str
    pitfall: str
    fact: str
    source: str

    @property
    def slug(self) -> str:
        return re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-")


@lru_cache(maxsize=1)
def all_concepts() -> tuple[Concept, ...]:
    """All 360 concepts incl. manual-only Career/Tech Facts."""
    concepts: list[Concept] = []
    for category, (source, entries) in CONCEPTS.items():
        for name, definition, pitfall, fact in entries:
            concepts.append(Concept(category, name, definition, pitfall, fact, source))
    return tuple(concepts)


@lru_cache(maxsize=1)
def coding_concepts() -> tuple[Concept, ...]:
    """Concepts eligible for automatic coding slots (320)."""
    return tuple(c for c in all_concepts()
                 if c.category in CODING_CATEGORIES)


def virtual_catalogue_size() -> int:
    """Distinct selectable evergreen combinations per format."""
    return (len(coding_concepts()) * len(ANGLE_IDS)
            * len(LEVELS) * len(FOCUSES))


def _feistel(index: int, bits: int, seed: int) -> int:
    half = bits // 2
    left, right = index >> half, index & ((1 << half) - 1)
    for round_no in range(6):
        digest = hashlib.sha256(f"{seed}:{round_no}:{right}".encode()).digest()
        f = int.from_bytes(digest[:4], "big") & ((1 << half) - 1)
        left, right = right, left ^ f
    return (left << half) | right


def permute(index: int, size: int, seed: int = 20261231) -> int:
    """Deterministic permutation of range(size) via Feistel + cycle-walking."""
    if size <= 1:
        return 0
    bits = max(2, (size - 1).bit_length())
    if bits % 2:
        bits += 1
    value = index % size
    while True:
        value = _feistel(value, bits, seed)
        if value < size:
            return value


@dataclass(frozen=True)
class EvergreenPick:
    topic: Topic
    angle: str
    cycle: int
    combination: int  # index into the virtual catalogue


_COMPILE_TIME_MARKERS = (
    "typescript", "mapped type", "conditional type", "utility type",
    "keyof", "partial", "readonly", "generic", "type guard",
    "discriminated union", "structural type", "template literal type",
    "satisfies operator", "declaration file", "module augmentation",
    "variance", "never type", "unknown versus any", "strict null",
    "interface versus type", "enum")
_RUNTIME_CATEGORIES = frozenset({
    "Node.js", "Backend", "Microservices", "Databases", "APIs",
    "DevOps & Cloud", "System Design", "Browser & Performance",
    "Security", "Microfrontends", "Next.js"})


def _concept_domain(concept: Concept) -> str:
    """compile-time | runtime | code-craft for decision/boundary points.

    A TypeScript concept must never be taught with traffic/rollback
    language (Mapped Types long review, 4/10): its decision is about
    what the compiler rejects, and its boundary test is a valid versus
    invalid assignment. Runtime categories keep the traffic framing;
    everything else gets neutral code-craft wording."""
    text = f"{concept.category} {concept.name}".lower()
    if concept.category == "TypeScript" or any(
            marker in text for marker in _COMPILE_TIME_MARKERS):
        return "compile-time"
    if concept.category in _RUNTIME_CATEGORIES:
        return "runtime"
    return "code-craft"


def _topic_for(concept: Concept, angle: str, level: str, focus: str) -> Topic:
    slug = f"ev-{concept.slug}-{angle}-{level}-{focus}"
    definition = concept.definition.rstrip(".")
    pitfall = concept.pitfall.rstrip(".")
    fact = concept.fact.rstrip(".")
    # Complete, concept-grounded teaching points only. The old
    # category/level/focus templates became meaningless fragments once
    # a Short capped them to 14 words (UDxoj0Q9toQ review, 3/10):
    # definition -> consequence -> failure to avoid -> decision rule.
    avoid = f"Avoid {pitfall[:1].lower() + pitfall[1:]}"
    domain = _concept_domain(concept)
    # Decision/boundary grounded in THIS concept's fact/pitfall.
    # The old templates ("correctness under real traffic... simpler
    # path when measured cost buys nothing", "test with empty,
    # duplicate, and late inputs") were spoken as point 3 / chips
    # and rejected 4.5/10 (autoscaling): they fit every concept and
    # teach none. Short points are definition -> fact -> avoid;
    # decision/boundary only serve comparison/long, still concrete.
    fact_clause = re.split(r",|;|\\s+—\\s+", fact, maxsplit=1)[0]
    fact_clause = fact_clause[:1].lower() + fact_clause[1:]
    pitfall_clause = re.split(r",|;|\\s+—\\s+", pitfall,
                              maxsplit=1)[0]
    pitfall_clause = pitfall_clause[:1].lower() + pitfall_clause[1:]
    if domain == "compile-time":
        decision = (
            f"Choose {concept.name} when {fact_clause}; "
            f"avoid {pitfall_clause}")
        boundary = (
            f"Test one valid {concept.name} assignment, then one "
            f"invalid assignment the compiler must reject")
    elif domain == "runtime":
        decision = (
            f"Choose {concept.name} when {fact_clause}; "
            f"avoid {pitfall_clause}")
        boundary = (
            f"Test {pitfall_clause} first, then verify the "
            f"result changes")
    else:
        decision = (
            f"Choose {concept.name} when {fact_clause}; "
            f"avoid {pitfall_clause}")
        boundary = (
            f"Test {pitfall_clause} first, then verify the "
            f"result changes")
    consequence = consequence_clause(pitfall).rstrip(".")
    third = consequence if len(consequence.split()) >= 8 and not \
        point_fragment_reasons(consequence) else avoid
    points = [definition, fact, third, decision, boundary]
    # Comparison uses the same distinct order; the recap carries
    # both choose/when rules. Putting decision+avoid in points 2/3
    # repeated fact/pitfall and emptied point 3 on dedupe.
    return Topic(
        slug=slug[:90],
        category=concept.category,
        title=f"{concept.name} ({level.title()})",
        hook=definition + ".",
        points=tuple(points),
        code="",
        language=("typescript" if domain == "compile-time"
                  else "javascript"),
        misconception=concept.pitfall.rstrip("."),
        fact=concept.fact.rstrip("."),
        sources=(concept.source,),
        tags=(concept.category.lower(), level, focus.replace("-", " ")),
        origin="evergreen",
        content_kind="coding",
    )


def resolve_evergreen_slug(slug: str) -> tuple[Topic, str] | None:
    """Resolve a manual evergreen --topic slug, or None.

    Accepts every form a human/workflow would paste:
    - base:  ``ev-deterministic-time-control``
    - full:  ``ev-deterministic-time-control-core-advanced-production``
      (the exact slug a generated episode carries in result.json)
    - partial suffixes: ``-core``, ``-core-advanced`` (defaults fill
      the rest: angle core, level intermediate, focus fundamentals)
    - bare concept slug without the ``ev-`` prefix.
    The encoded angle is returned so the manual episode is taught
    with the angle its slug names, not the rotation angle of the day.
    """
    text = (slug or "").strip().lower()
    if not text:
        return None
    body = text[3:] if text.startswith("ev-") else text
    # Longest concept slug first: concept names can prefix each other,
    # and angle/level/focus words can also appear inside a name.
    for concept in sorted(all_concepts(), key=lambda c: -len(c.slug)):
        if body != concept.slug and not body.startswith(concept.slug + "-"):
            continue
        rest = body[len(concept.slug):].lstrip("-")
        angle, level, focus = "core", "intermediate", "fundamentals"
        if rest:
            # Angle (may be hyphenated, e.g. common-mistake).
            for candidate in sorted(ANGLE_IDS, key=len, reverse=True):
                if rest == candidate or rest.startswith(candidate + "-"):
                    angle = candidate
                    rest = rest[len(candidate):].lstrip("-")
                    break
            else:
                return None
            if rest:
                for candidate in LEVELS:
                    if rest == candidate or rest.startswith(candidate + "-"):
                        level = candidate
                        rest = rest[len(candidate):].lstrip("-")
                        break
                else:
                    return None
            if rest:
                # Generated slugs are truncated to 90 chars, so a
                # pasted slug may end mid-focus; accept a prefix.
                for candidate in FOCUSES:
                    if rest == candidate or candidate.startswith(rest):
                        focus = candidate
                        rest = ""
                        break
                else:
                    return None
        return _topic_for(concept, angle, level, focus), angle
    return None


def evergreen_pick(fmt: str, on: date, slot: int = 0,
                   attempt: int = 0) -> EvergreenPick:
    """Deterministic evergreen episode for a date/slot (+ uniqueness attempt)."""
    concepts = coding_concepts()
    size = virtual_catalogue_size()
    steps_per_day = 3 if fmt == "short" else 1
    steps = (on - EPOCH).days * steps_per_day + slot + attempt
    if fmt == "long":
        steps += size // 2  # formats never collide on the same combination
    cycle, position = divmod(steps, size)
    combination = permute(position, size, seed=20261231 + cycle)
    # Mixed-radix decode: concept x angle x level x focus.
    rest, focus_i = divmod(combination, len(FOCUSES))
    rest, level_i = divmod(rest, len(LEVELS))
    concept_i, angle_i = divmod(rest, len(ANGLE_IDS))
    concept = concepts[concept_i % len(concepts)]
    angle = ANGLE_IDS[angle_i]
    topic = _topic_for(concept, angle, LEVELS[level_i], FOCUSES[focus_i])
    return EvergreenPick(topic=topic, angle=angle, cycle=cycle,
                         combination=combination)


@dataclass(frozen=True)
class BackupPick:
    topic: Topic
    angle: str
    cycle: int
    source_kind: str  # curated | evergreen


def backup_pick(fmt: str, on: date, slot: int = 0,
                attempt: int = 0) -> BackupPick:
    """Backup rotation: curated seeds interleaved with evergreen episodes.

    Every fourth backup slot uses the hand-curated catalogue (with rotating
    angles per cycle); the rest draw from the virtual evergreen space, so
    backup content effectively never runs out.
    """
    steps_per_day = 3 if fmt == "short" else 1
    steps = (on - EPOCH).days * steps_per_day + slot + attempt
    if steps % 4 == 0:
        pick = rotation_pick(fmt, on, slot=slot, attempt=attempt)
        return BackupPick(topic=pick.topic, angle=pick.angle,
                          cycle=pick.cycle, source_kind="curated")
    pick = evergreen_pick(fmt, on, slot=slot, attempt=attempt)
    return BackupPick(topic=pick.topic, angle=pick.angle, cycle=pick.cycle,
                      source_kind="evergreen")

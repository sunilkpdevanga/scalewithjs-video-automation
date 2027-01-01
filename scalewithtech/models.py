"""Core data models shared across the pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Topic:
    slug: str
    category: str
    title: str
    hook: str
    points: tuple[str, ...]
    code: str
    language: str
    misconception: str
    fact: str
    sources: tuple[str, ...]
    tags: tuple[str, ...]
    origin: str = "curated"  # curated | evergreen | trending | coding-demo | curiosity
    source_name: str = ""    # trending source, e.g. "Hacker News"
    source_url: str = ""     # trending source article URL
    # Content mix (70% coding / 30% generic curiosity for Shorts):
    # every topic is exactly one kind, decided at catalogue level so
    # selection can enforce the ratio deterministically per slot.
    content_kind: str = "coding"  # coding | curiosity
    tradeoff: str = ""       # curiosity: "choose X when ...; choose Y when ..."
    bridge: str = ""         # curiosity: one sentence bridging to coding
    diagram: tuple[str, ...] = ()  # curiosity: diagram/UI-mock labels
    domain: str = ""         # curiosity domain, e.g. "Phone Cameras"

    @classmethod
    def from_dict(cls, raw: dict) -> "Topic":
        return cls(
            slug=raw["slug"],
            category=raw["category"],
            title=raw["title"],
            hook=raw["hook"],
            points=tuple(raw["points"]),
            code=raw.get("code", ""),
            language=raw.get("language", "javascript"),
            misconception=raw["misconception"],
            fact=raw["fact"],
            sources=tuple(raw.get("sources", ())),
            tags=tuple(raw.get("tags", ())),
            origin=raw.get("origin", "curated"),
            source_name=raw.get("source_name", ""),
            source_url=raw.get("source_url", ""),
            content_kind=raw.get("content_kind", "coding"),
            tradeoff=raw.get("tradeoff", ""),
            bridge=raw.get("bridge", ""),
            diagram=tuple(raw.get("diagram", ())),
            domain=raw.get("domain", ""),
        )


@dataclass
class Scene:
    kind: str  # hook|point|code|diagram|fact|pitfall|chapter|recap|cta|roadmap|exercise|demo_code|demo_output
    heading: str
    narration: str
    body: str = ""
    bullets: tuple[str, ...] = ()
    code: str = ""
    language: str = "javascript"
    chapter: str = ""  # chapter label for long-form description markers
    output: tuple[str, ...] = ()   # demo_output: exact terminal/UI lines
    filename: str = ""             # demo_code: editor tab filename
    highlight_from: int = 0        # demo_code: first newly-typed line (0-based)
    output_kind: str = "terminal"  # demo_output: terminal | browser

    @property
    def words(self) -> int:
        return len(self.narration.split())


@dataclass
class Script:
    format: str
    topic_slug: str
    title: str
    scenes: list[Scene] = field(default_factory=list)
    source: str = "curated"  # curated|openai|gemini
    angle: str = "core"      # editorial angle; rotates each catalogue cycle
    cycle: int = 0           # catalogue cycle number for this episode
    lesson_format: str = "standard"  # standard | coding-demo
    duration_tier: str = "standard"  # standard (~9-12m) | deep (12-20m)

    @property
    def narration(self) -> str:
        return " ".join(s.narration.strip() for s in self.scenes)

    @property
    def word_count(self) -> int:
        return len(self.narration.split())

    def estimated_seconds(self,
                          words_per_minute: float | None = None) -> float:
        # Expressive prosody: pauses are explicit silence, so the
        # speech-only rate is faster than the old whole-scene pace
        # (which hid punctuation pauses inside the measured rate).
        # House voice am_echo, measured on real scripts (run 16:
        # 118 words at 0.82 rendered 78.53s; merged breath groups
        # at speed 1.0 synthesised 55.4s locally; run 17: 116
        # words at 1.06 rendered 48.67s). Sample22 recalibration:
        # Short speed 0.98 -> 0.94 scales 146 speech-wpm to
        # 146*0.94/0.98 = ~140; the 100-112 word band then
        # estimates ~46-52s, inside the tight 42-55s target
        # (55-60 warns, >=60 hard-fails, no 50s floor).
        # Long speed 1.0 -> 0.96 scales 148 to ~142 speech-wpm
        # calm + pauses, standard lessons ~11-12 min.
        if words_per_minute is None:
            words_per_minute = 140.0 if self.format == "short" else 142.0
        # Expressive prosody: scene-type speed factors scale speech
        # time and planned pauses are real silence in the scene.
        from .prosody import plan_narration

        seconds = 0.0
        for scene in self.scenes:
            plan = plan_narration(scene.narration, self.format, scene.kind)
            for seg in plan:
                words = len(seg.text.split())
                seconds += (words / words_per_minute * 60
                            / max(seg.speed_factor, 0.5))
            seconds += sum(seg.pause_after for seg in plan[:-1])
        return seconds + len(self.scenes) * 0.25

    def to_dict(self) -> dict:
        data = asdict(self)
        data["word_count"] = self.word_count
        data["estimated_seconds"] = round(self.estimated_seconds(), 1)
        return data

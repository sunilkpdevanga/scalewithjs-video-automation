"""Short-lived attempt history, separate from permanent publication history."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

TTL = 72 * 3600


def identity(url):
    parsed = urlsplit(url)
    host = (parsed.hostname or "").removeprefix("www.")
    if host == "bbc.co.uk":
        host = "bbc.com"
    return host + re.sub("/+", "/", parsed.path).rstrip("/")


def sources(story):
    return {identity(story["source"]), *(identity(r["source"]) for r in story["corroboration"])}


class Attempts:
    def __init__(self, path, now):
        self.path = Path(path) if path else None
        self.now = now
        records = {}
        if self.path:
            # Bootstrap pre-rollout attempts from the last failed production run.
            seed = Path(__file__).with_name("prior_attempts.json")
            records.update(json.loads(seed.read_text()))
            if self.path.exists():
                records.update(json.loads(self.path.read_text()))
        self.recent = {key: stamp for key, stamp in records.items() if 0 <= now-stamp < TTL}

    def fresh(self, trends, previous, excluded):
        blocked = set(self.recent) | {identity(url) for url in excluded}
        for episode in previous:
            blocked.update(identity(url) for url in [episode.get("source_url"),
                           *episode.get("news_sources", [])] if url)
        result = []
        for story in trends:
            keys = sources(story)
            if keys.isdisjoint(blocked):
                result.append(story)
                blocked.update(keys)
        return result

    def record(self, story):
        if self.path:
            self.recent.update(dict.fromkeys(sources(story), self.now))
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.recent, sort_keys=True))
            tmp.replace(self.path)

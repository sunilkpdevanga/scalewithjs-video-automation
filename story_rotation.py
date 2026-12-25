"""Only exclude published sources and attempts within the current run."""
import re
from urllib.parse import urlsplit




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
        self.recent = set()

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
        self.recent.update(sources(story))

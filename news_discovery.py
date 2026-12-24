"""Find recent, independently corroborated stories for visual explainers."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timezone
from email.utils import parsedate_to_datetime
import re
import time
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from trend_discovery import CONCEPTS

BBC = "https://feeds.bbci.co.uk/news/"
GUARDIAN = "https://www.theguardian.com/"
FEEDS = (
    *(("BBC", BBC + path + "/rss.xml") for path in (
        "world", "world/asia", "world/africa", "world/europe", "world/middle_east",
        "world/us_and_canada", "world/latin_america", "business", "technology",
        "health", "science_and_environment", "entertainment_and_arts")),
    *(("The Guardian", GUARDIAN + path + "/rss") for path in (
        "world", "world/india", "australia-news", "us-news", "business", "technology",
        "environment", "science", "culture", "sport")),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
    ("The Hindu", "https://www.thehindu.com/news/national/feeder/default.rss"),
)
HOSTS = {
    "BBC": {"www.bbc.com", "www.bbc.co.uk", "bbc.com", "bbc.co.uk"},
    "The Guardian": {"www.theguardian.com", "theguardian.com"},
    "Al Jazeera": {"www.aljazeera.com", "aljazeera.com"},
    "The Hindu": {"www.thehindu.com", "thehindu.com"},
}
HOURS = 72
STOP = set("""about after amid and are as at before being but by could for from has have how in into is its
more new news now of on one over reports says said than that the their this to under up was were what
when where who why will with would latest live updates update explainer explained a an""".split())
CATEGORIES = {
    "Climate and environment": ("flood", "flooding", "heatwave", "heat wave", "wildfire", "drought", "storm", "climate", "pollution"),
    "Money and work": ("prices", "inflation", "rent", "mortgage", "jobs", "wages", "bank", "interest rates", "subscription"),
    "Health and science": ("health", "hospital", "medicine", "research", "scientists", "space", "vaccine", "study"),
    "Transport and infrastructure": ("rail", "train", "airport", "flights", "traffic", "bridge", "power grid", "blackout", "outage"),
    "Technology and privacy": ("ai", "artificial intelligence", "data breach", "scam", "smartphone", "robot", "electric vehicle", "deepfake"),
    "Food and energy": ("food", "farmers", "water", "energy", "fuel", "electricity", "solar", "battery"),
    "Sports and culture": ("football", "cricket", "sports", "olympics", "film", "concert", "festival", "tickets"),
}


def clean(text):
    return " ".join(re.sub(r"<[^>]*>", " ", text or "").split())


def article_url(value, publisher):
    parts = urlsplit(value)
    if parts.scheme != "https" or parts.netloc not in HOSTS[publisher] or not parts.path.strip("/"):
        raise ValueError("Unexpected article URL")
    return urlunsplit(("https", parts.netloc, parts.path.rstrip("/"), "", ""))


def parse_feed(raw, publisher, now):
    items = []
    for position, item in enumerate(ElementTree.fromstring(raw).findall("./channel/item")[:25]):
        try:
            date = parsedate_to_datetime(item.findtext("pubDate") or "")
            timestamp = int(date.replace(tzinfo=date.tzinfo or timezone.utc).timestamp())
            source = article_url(item.findtext("link") or "", publisher)
        except (TypeError, ValueError, OverflowError):
            continue
        title = clean(item.findtext("title"))[:220]
        if title and -300 <= now - timestamp <= HOURS * 3600:
            items.append(dict(title=title, source=source, publisher=publisher, timestamp=timestamp,
                              summary=clean(item.findtext("description"))[:320], position=position))
    return items


def read_feed(feed, now):
    publisher, url = feed
    try:
        with urlopen(Request(url, headers={"User-Agent": "ScaleWithJS/1.0 (news discovery)"}), timeout=6) as response:
            raw = response.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError("Feed exceeds size limit")
        return parse_feed(raw, publisher, now)
    except (OSError, ValueError, ElementTree.ParseError) as error:
        print(f"News feed unavailable: {publisher} {url}: {type(error).__name__}", flush=True)
        return []


def words(title):
    return {word.rstrip("s") for word in re.findall(r"[a-z0-9]+", title.lower())
            if word not in STOP and (len(word) >= 3 or word.isdigit() or word == "ai")}


def similarity(first, second):
    if first["publisher"] == second["publisher"] or first["source"] == second["source"]:
        return 0
    if abs(first["timestamp"] - second["timestamp"]) > 36 * 3600:
        return 0
    left, right = words(first["title"]), words(second["title"])
    shared = left & right
    coverage = len(shared) / max(1, min(len(left), len(right)))
    if len(shared - {word for word in shared if word.isdigit()}) < 3 or coverage < .65:
        return 0
    return len(shared) / len(left | right)


def category(title):
    for name, terms in CATEGORIES.items():
        if any(re.search(r"\b" + re.escape(term) + r"\b", title, re.I) for term in terms):
            return name
    return "World and society"


def verified_stories(items, previous, now):
    seen = {episode.get("source_url") for episode in previous}
    seen.update(url for episode in previous for url in episode.get("news_sources", []))
    unique = {}
    for item in sorted(items, key=lambda row: (row["position"], row["source"])):
        unique.setdefault(item["source"], item)
    remaining = sorted(unique.values(), key=lambda row: (-row["timestamp"], row["source"]))
    candidates = []
    while remaining:
        primary = remaining.pop(0)
        matches = [(similarity(primary, row), row) for row in remaining]
        matches = [(score, row) for score, row in matches if score >= .40]
        if not matches:
            continue
        matches.sort(key=lambda match: (-match[0], match[1]["position"], match[1]["source"]))
        cluster = [primary, *(row for _, row in matches)]
        urls = {row["source"] for row in cluster}
        remaining = [row for row in remaining if row["source"] not in urls]
        if urls & seen:
            continue
        independent = {primary["publisher"]: primary}
        for _, row in matches:
            independent.setdefault(row["publisher"], row)
        title = primary["title"]
        topic = category(title)
        age = max(0, (now - primary["timestamp"]) / 3600)
        prominence = sum(1 / (1 + row["position"] / 8) for row in independent.values())
        repeat = sum(episode.get("category") == topic for episode in previous[-6:])
        score = (prominence + matches[0][0]) / ((1 + age / 24) * (1 + repeat / 2))
        concept = next((kind for kind, terms in CONCEPTS.items()
                        if any(re.search(r"\b" + re.escape(term) + r"\b", title, re.I)
                               for term in terms if " " in term or term in {"CDN", "CDNs", "caching"})),
                       "story")
        candidates.append(dict(primary, concept=concept, category=topic,
                               corroboration=list(independent.values()), priority=round(score, 4)))
    candidates.sort(key=lambda row: (-row["priority"], row["source"]))
    first = {}
    for row in candidates:
        first.setdefault(row["category"], row)
    return list(first.values()) + [row for row in candidates if row != first[row["category"]]]


def discover_verified(previous):
    now = time.time()
    with ThreadPoolExecutor(max_workers=12) as pool:
        items = [item for batch in pool.map(lambda feed: read_feed(feed, now), FEEDS) for item in batch]
    return verified_stories(items, previous, now)


def verify_evidence(selected, topic, now):
    reports = selected["corroboration"]
    first = reports[0]
    if (selected["source"] != first["source"] or topic["source_url"] != first["source"]
            or topic["category"] != selected["category"]
            or topic["news_sources"] != [row["source"] for row in reports]):
        raise ValueError("Story provenance differs from the episode")
    for row in reports:
        if (article_url(row["source"], row["publisher"]) != row["source"]
                or not -300 <= now - row["timestamp"] <= HOURS * 3600 + 3600):
            raise ValueError("Stale or invalid news source")
    if len({row["publisher"] for row in reports}) != len(reports) or not any(
            similarity(first, row) >= .40 for row in reports[1:]):
        raise ValueError("No independently corroborated story")

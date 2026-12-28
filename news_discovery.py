"""Find recent, independently corroborated stories for visual explainers."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import re
import time
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from trend_discovery import CONCEPTS

FEEDS = (
    ("Tom's Hardware","https://www.tomshardware.com/feeds/all"),
    ("Android Police","https://www.androidpolice.com/feed/"),
    ("TechSpot","https://www.techspot.com/backend.xml"),
    ("SecurityWeek","https://www.securityweek.com/feed/"),
    ("SiliconANGLE","https://siliconangle.com/feed/"),
    ("VentureBeat","https://venturebeat.com/feed/"),
    ("ZDNET","https://www.zdnet.com/news/rss.xml"),
    ("InfoQ","https://feed.infoq.com/"),
    ("BBC","https://feeds.bbci.co.uk/news/technology/rss.xml"),
    ("The Guardian","https://www.theguardian.com/technology/rss"),
    ("TechCrunch","https://techcrunch.com/feed/"),
    ("The Verge","https://www.theverge.com/rss/index.xml"),
    ("Ars Technica","https://feeds.arstechnica.com/arstechnica/index"),
    ("BleepingComputer","https://www.bleepingcomputer.com/feed/"),
    ("The Hacker News","https://feeds.feedburner.com/TheHackersNews"),
    ("9to5Google","https://9to5google.com/feed/"),
    ("MacRumors","https://feeds.macrumors.com/MacRumors-All"),
    ("Engadget","https://www.engadget.com/rss.xml"),
    ("TechRadar","https://www.techradar.com/rss"),
    ("Android Authority","https://www.androidauthority.com/feed/"),
    ("Wired","https://www.wired.com/feed/rss"),
    ("The Register","https://www.theregister.com/headlines.atom"),
)
# Additional editorial sources for thin news cycles. No API keys or paid feeds.
EXTRA_FEEDS = (
    ("9to5Mac","https://9to5mac.com/feed/"),
    ("AppleInsider","https://appleinsider.com/rss/news/"),
    ("Macworld","https://www.macworld.com/feed"),
    ("iPhone in Canada","https://www.iphoneincanada.ca/feed/"),
    ("SamMobile","https://www.sammobile.com/feed/"),
    ("Droid Life","https://www.droid-life.com/feed/"),
    ("Android Central","https://www.androidcentral.com/feeds/all"),
    ("GSMArena","https://www.gsmarena.com/rss-news-reviews.php3"),
    ("PhoneArena","https://www.phonearena.com/feed"),
    ("Windows Latest","https://www.windowslatest.com/feed/"),
    ("Windows Central","https://www.windowscentral.com/feeds/all"),
    ("Neowin","https://www.neowin.net/news/rss/"),
    ("The New Stack","https://thenewstack.io/feed/"),
    ("DevClass","https://devclass.com/feed/"),
    ("TechRepublic","https://www.techrepublic.com/rssfeeds/articles/"),
    ("TechPowerUp","https://www.techpowerup.com/rss/news"),
    ("VideoCardz","https://videocardz.com/feed"),
    ("Phoronix","https://www.phoronix.com/rss.php"),
    ("The Record","https://therecord.media/feed"),
    ("Dark Reading","https://www.darkreading.com/rss.xml"),
    ("Help Net Security","https://www.helpnetsecurity.com/feed/"),
    ("KrebsOnSecurity","https://krebsonsecurity.com/feed/"),
    ("Security Affairs","https://securityaffairs.com/feed"),
    ("CyberScoop","https://cyberscoop.com/feed/"),
    ("Security Boulevard","https://securityboulevard.com/feed/"),
)
FEEDS += EXTRA_FEEDS
# Related publications cannot corroborate each other.
GROUPS = {name:group for group,names in enumerate((
    ("Tom's Hardware","TechRadar","Android Central","Windows Central"),
    ("9to5Mac","9to5Google"), ("Ars Technica","Wired"),
    ("The Register","DevClass"),
)) for name in names}


def publisher_group(name):
    return GROUPS.get(name,name)


HOSTS={name:{urlsplit(url).hostname} for name,url in FEEDS}
HOSTS.update({
    "InfoQ":{"www.infoq.com","infoq.com"},
    "BBC":{"www.bbc.com","www.bbc.co.uk","bbc.com","bbc.co.uk"},
    "Ars Technica":{"arstechnica.com"},
    "MacRumors":{"www.macrumors.com"},
    "The Hacker News":{"thehackernews.com"},
})
HOURS = 72
STOP = set("""about after amid and are as at before being but by could for from has have how in into is its
more new news now of on one over reports says said than that the their this to under up was were what
when where who why will with would latest live updates update explainer explained a an""".split())
# A specialist feed can still contain deals, sport, financial or space news.
AREAS = {
    "Software engineering": r"javascript|typescript|node\.?js|react(?:js)?|next\.?js|python|rust|npm|github|gitlab|developer tools?|programming|open.source|software|web development|web app(?:lication)?s?|cache[ -]control|http caching|tls handshake|apis?|coding|compiler|framework|webassembly|sdk",
    "Cloud and system design": r"cloud(?:flare)?|aws|azure|kubernetes|docker|databases?|redis|postgres(?:ql)?|mysql|mongodb|servers?|cdn|dns|internet outage|service outage|data cent(?:er|re)s?|caching|load balanc\w*|rate limit\w*|microservices?|latency|system design|distributed systems?",
    "Cybersecurity": r"cyber[ -]?(?:security|attacks?|threats?|crime|defen[cs]e|espionage)|ransomware|malware|data breach\w*|phishing|zero.day|vulnerabilit\w*|passwords?|passkeys?|encryption|spyware|security (?:patch|update|flaw|bug)|authentication|privacy settings|hackers?|botnets?",
    "Artificial intelligence": r"ai|anthropic|gemini|artificial intelligence|machine learning|chatgpt|openai|anthropic|claude|gemini|copilot|llms?|language models?|chatbots?|neural networks?|deepseek|deepfakes?|generative models?",
    "Digital products": r"android|samsung galaxy|google pixel|macbook\w*|airpods|ipad\w*|ios|iphone\w*|ipados|macos|windows (?:ten|eleven|1[01]|photos|defender|update|operating system)|microsoft photos|photos app|smartphone cameras?|linux|chrome(?:ium)?|firefox|safari browser|browsers?|smartphones?|smart glasses|whatsapp|instagram|youtube|gmail|google (?:maps|search|drive|photos|play)|messaging apps?|mobile apps?|digital payments?|payment gateway|upi|wi.fi|bluetooth|operating systems?|websites?",
    "Computing hardware": r"semiconductors?|microchips?|processors?|gpus?|cpus?|graphics cards?|memory chips?|chipsets?|quantum computing|robotics",
}
OFF_TOPIC = re.compile(r"\b(?:spacex|rockets?|starship|nasa|genomes?|mistletoe|astronomy|wildfires?|floods?|earthquake|cricket|football|elections?|politics|federal agency|regulate ai|box office|celebrity|stock price|shares (?:rise|fall|jump)|earnings|quarterly results|fundraising|raises? \$|black friday|discounts?|coupon|deals?|gift guide|horoscope)\b",re.I)


def category(title):
    if not OFF_TOPIC.search(title):
        for name,pattern in AREAS.items():
            if re.search(r"\b(?:"+pattern+r")\b",title,re.I):
                return name
    return None


def check_technology(scenes):
    if len(scenes)!=3 or any(not category(scene[2]) for scene in scenes):
        raise ValueError("Keep the problem, solution and explanation focused on technology")


def clean(text):
    return " ".join(re.sub(r"<[^>]*>", " ", text or "").split())


def article_url(value, publisher):
    parts = urlsplit(value)
    if parts.scheme != "https" or parts.netloc not in HOSTS[publisher] or not parts.path.strip("/"):
        raise ValueError("Unexpected article URL")
    return urlunsplit(("https", parts.netloc, parts.path.rstrip("/"), "", ""))


def parse_feed(raw, publisher, now):
    items = []
    root=ElementTree.fromstring(raw)
    atom="{http://www.w3.org/2005/Atom}"
    entries=root.findall(atom+"entry")
    for position,item in enumerate((entries or root.findall("./channel/item"))[:90]):
        try:
            if entries:
                date=datetime.fromisoformat((item.findtext(atom+"published") or item.findtext(atom+"updated") or "").replace("Z","+00:00"))
                link=next((v.get("href") for v in item.findall(atom+"link") if v.get("rel","alternate")=="alternate"),"")
            else:
                date=parsedate_to_datetime(item.findtext("pubDate") or "")
                link=item.findtext("link")
            timestamp = int(date.replace(tzinfo=date.tzinfo or timezone.utc).timestamp())
            source = article_url(link or "", publisher)
        except (TypeError, ValueError, OverflowError):
            continue
        title = clean(item.findtext(atom+"title" if entries else "title"))[:220]
        if title and -300 <= now - timestamp <= HOURS * 3600:
            items.append(dict(title=title, source=source, publisher=publisher, timestamp=timestamp,
                              summary=clean(item.findtext(atom+"summary" if entries else "description"))[:320], position=position))
    return items


def read_feed(feed, now):
    publisher, url = feed
    try:
        with urlopen(Request(url, headers={"User-Agent": "ScaleWithJS/1.0 (news discovery)"}), timeout=6) as response:
            raw = response.read(3_000_001)
        if len(raw) > 3_000_000:
            raise ValueError("Feed exceeds size limit")
        return parse_feed(raw, publisher, now)
    except (OSError, ValueError, ElementTree.ParseError) as error:
        print(f"News feed unavailable: {publisher} {url}: {type(error).__name__}", flush=True)
        return []


def words(title):
    return {word.rstrip("s") for word in re.findall(r"[a-z0-9]+", title.lower())
            if word not in STOP and (len(word) >= 3 or word.isdigit() or word == "ai")}


def similarity(first, second):
    if publisher_group(first["publisher"]) == publisher_group(second["publisher"]) or first["source"] == second["source"]:
        return 0
    if abs(first["timestamp"] - second["timestamp"]) > 36 * 3600:
        return 0
    left, right = words(first["title"]), words(second["title"])
    shared = left & right
    coverage = len(shared) / max(1, min(len(left), len(right)))
    if len(shared - {word for word in shared if word.isdigit()}) < 3 or coverage < .65:
        return 0
    return len(shared) / len(left | right)


def verified_stories(items, previous, now):
    seen = {episode.get("source_url") for episode in previous}
    seen.update(url for episode in previous for url in episode.get("news_sources", []))
    unique = {}
    for item in sorted(items, key=lambda row: (row["position"], row["source"])):
        if item["publisher"] not in HOSTS or not category(item["title"]):
            continue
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
        independent = {publisher_group(primary["publisher"]): primary}
        for _, row in matches:
            independent.setdefault(publisher_group(row["publisher"]), row)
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
        # Prefer practical engineering when recent coverage is comparable.
        if topic in {"Software engineering","Cloud and system design"}:
            score *= 1.25
        candidates.append(dict(primary, concept=concept, category=topic,
                               corroboration=list(independent.values()), priority=round(score, 4)))
    candidates.sort(key=lambda row: (-row["priority"], row["source"]))
    first = {}
    for row in candidates:
        first.setdefault(row["category"], row)
    return list(first.values()) + [row for row in candidates if row != first[row["category"]]]


def rank_interest(stories, videos, now):
    generic = words("new update latest security software tech technology best launch released review news google apple microsoft android phone video feature users how why what this your you all will can here")
    for story in stories:
        hits = []
        for video in videos:
            if not 0 <= now-video["sampled"] <= 3600:
                continue
            left = words(video["title"])-generic
            for report in story["corroboration"]:
                right = words(report["title"])-generic
                common = left & right
                if (len(common)>=2 and any(len(t)>=4 and t.isalpha() for t in common)
                        and len(common)/max(1,min(len(left),len(right)))>=.5):
                    hits.append(video)
                    break
        story["youtube_interest"] = sorted(hits,key=lambda v:-v["views_per_hour"])[:3]
    # Prefer matched stories. Preserve the discovery order among unmatched stories.
    return sorted(stories,key=lambda s: -(s["youtube_interest"][0]["views_per_hour"] * s["priority"]
                                          if s["youtube_interest"] else 0))


def discover_verified(previous):
    now = time.time()
    with ThreadPoolExecutor(max_workers=12) as pool:
        items = [item for batch in pool.map(lambda feed: read_feed(feed, now), FEEDS) for item in batch]
    if not items:
        raise RuntimeError("No current feed entries available. Check the discovery providers.")
    from pathlib import Path
    import json
    path = Path("youtube-interest.json")
    videos = json.loads(path.read_text()) if path.is_file() else []
    stories = rank_interest(verified_stories(items, previous, now), videos, now)
    print(f"Technology discovery: {len(set(i['publisher'] for i in items))} publishers, "
          f"{len(stories)} corroborated stories, {sum(bool(s['youtube_interest']) for s in stories)} YouTube matches")
    return stories


def verify_evidence(selected, topic, now):
    if selected.get("kind") == "everyday":
        from everyday import verify
        return verify(selected, topic)
    reports = selected["corroboration"]
    if not reports or any(r["publisher"] not in HOSTS or not category(r["title"]) for r in reports):
        raise ValueError("Technology reports required")
    first = reports[0]
    if selected["category"]!=category(first["title"]):
        raise ValueError("Technology category mismatch")
    check_technology(topic["scenes"])
    if (selected["source"] != first["source"] or topic["source_url"] != first["source"]
            or topic["category"] != selected["category"]
            or topic["news_sources"] != [row["source"] for row in reports]):
        raise ValueError("Story provenance differs from the episode")
    for row in reports:
        if (article_url(row["source"], row["publisher"]) != row["source"]
                or not -300 <= now - row["timestamp"] <= HOURS * 3600 + 3600):
            raise ValueError("Stale or invalid news source")
    if len({publisher_group(row["publisher"]) for row in reports}) != len(reports) or not any(
            similarity(first, row) >= .40 for row in reports[1:]):
        raise ValueError("No independently corroborated story")

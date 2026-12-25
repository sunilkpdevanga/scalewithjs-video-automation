"""Reviewed, non-news questions. Never claim these are trending reports."""
CATALOG = (
    ("Why WhatsApp can show two ticks when their phone is off",
     "WhatsApp", "https://faq.whatsapp.com/665923838265756/", (
        "Your friend turns off their smartphone. Why does WhatsApp still show two ticks?",
        "You sent a private message and saw one gray tick.",
        "That means sent, but your mobile app has no delivery confirmation yet.",
        "Check whether your friend also uses WhatsApp on a linked laptop.",
        "That laptop can receive messages even with the smartphone switched off.",
        "Imagine the smartphone and laptop are offline when you send the message.",
        "Your friend opens the laptop and connects to the wireless network.",
        "WhatsApp delivers the message to the laptop.",
        "Now your smartphone shows two gray ticks.",
        "Your mobile app confirms delivery. Gray ticks alone cannot prove anyone read it.")),
    ("Why a download can survive a Wi-Fi outage",
     "MDN", "https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/If-Range", (
        "Your laptop loses its wireless network at ninety nine percent.",
        "Did that huge software download just go back to zero?",
        "Starting over wastes almost everything the laptop already saved.",
        "A download manager can ask the server for just the missing bytes.",
        "The server needs to support range requests for this to work.",
        "The laptop saves the partial file and a version identifier.",
        "When the wireless network returns, the software sends both the offset and identifier.",
        "The server compares that identifier with the current version.",
        "If it matches, the server can send just the remaining bytes.",
        "If the file changed, a full download avoids mixing two versions.")),
    ("Why refreshing a page can download almost nothing",
     "MDN", "https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status/304", (
        "You refresh a photo gallery on your laptop. Where did the downloads go?",
        "The browser already has the images from your last visit.",
        "But the server might have newer pictures.",
        "The browser can ask the server to check a saved version tag.",
        "That saves server bandwidth when the image stays the same.",
        "On your first visit the browser saves an image and its tag.",
        "On refresh the laptop sends that tag back with the request.",
        "If it matches, the server can reply without sending the picture.",
        "The browser displays the saved image on your laptop.",
        "Your tablet can use the same trick without the full download.")),
)


def choices():
    for title, publisher, url, lines in CATALOG:
        yield dict(kind="everyday", title=title, source=url, category="Everyday technology",
                   concept="story", corroboration=[dict(publisher=publisher, source=url)]), lines


def build(story, lines, slot):
    from episode_generator import KEYS, compile_episode, label_spoken_props, finish_story
    draft = dict(zip(KEYS, lines, strict=True), title=story["title"])
    episode = compile_episode(label_spoken_props(draft), "story", slot, story["category"])
    finish_story(episode, story, [])
    return episode


def verify(story, episode):
    for known, lines in choices():
        if story != known:
            continue
        expected = build(known, lines, episode["slot"])
        description = expected.pop("description")
        if (all(episode.get(k) == v for k, v in expected.items())
                and episode["description"].startswith(description)):
            return
    raise ValueError("Everyday explainer differs from the documented script")


def select(slot, previous, attempts, excluded):
    from episode_generator import validate, check_local_scenes
    fresh = attempts.fresh([story for story, _ in choices()], previous, excluded)
    for story, lines in choices():
        if story not in fresh:
            continue
        try:
            episode = build(story, lines, slot)
            digest = validate(episode, previous)
            check_local_scenes(episode)
        except ValueError as error:
            print("Everyday explanation unavailable", story["title"], error)
            continue
        attempts.record(story)
        return episode, digest, story

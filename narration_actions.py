"""Turn timestamped speech into validated, persistent visual action cues."""
import re


_ACTION_WORDS = {
    "open": {"open", "opens", "opened", "opening", "unlock", "unlocks", "unlocked", "unlocking"},
    "tap": {"tap", "taps", "tapped", "tapping", "click", "clicks", "clicked", "clicking",
            "press", "presses", "pressed", "pressing", "select", "selects", "selected"},
    "scan": {"scan", "scans", "scanned", "scanning", "capture", "captures", "captured", "capturing"},
    "verify": {"verify", "verifies", "verified", "verifying", "authenticate", "authenticates",
               "authenticated", "authenticating"},
    "compare": {"compare", "compares", "compared", "comparing", "checks", "check", "checked", "map", "maps", "mapped", "resolve", "resolves", "resolved"},
    "send": {"send", "sends", "sent", "sending", "transmit", "transmits", "transmitted",
             "transmitting", "travel", "travels", "traveled", "travelled", "travelling", "moves", "move", "moved"},
    "record": {"record", "records", "recorded", "recording", "write", "writes", "wrote", "written",
               "store", "stores", "stored", "save", "saves", "saved", "insert", "inserts", "inserted"},
    "confirm": {"confirm", "confirms", "confirmed", "confirming", "respond", "responds", "responded",
                "return", "returns", "returned", "receive", "receives", "received", "arrive", "arrives",
                "arrived"},
    "change": {"turn", "turns", "turned", "become", "becomes", "became", "change", "changes",
               "changed", "glow", "glows", "glowed"},
    "fail": {"disconnect", "disconnects", "disconnected", "fail", "fails", "failed", "reject", "rejects", "rejected", "deny", "denies", "denied"},
    "block": {"block", "blocks", "blocked", "blocking", "halt", "halts", "halted",
              "protect", "protects", "protected", "prevent", "prevents", "prevented"},
    "remove": {"delete", "deletes", "deleted", "deleting", "remove", "removes", "removed"},
    "process": {"sync", "synchronizes", "synchronise", "synchronises", "process", "processes", "processed", "processing", "compute", "computes"},
    "restore": {"reconnect", "reconnects", "reconnected", "restore", "restores", "restored", "recover", "recovers", "recovered", "undo", "undoes",
                "undid", "revert", "reverts", "reverted", "repair", "repairs", "repaired"},
}
_WORD_ACTION = {word: action for action, words in _ACTION_WORDS.items() for word in words}
ACTION_TYPES = set(_ACTION_WORDS)
_TARGETS = {
    "doorbell": {"doorbell", "doorbells"},
    "thermostat": {"thermostat", "thermostats"},
    "watch": {"smartwatch", "smartwatches"},
    "phone": {"phone", "smartphone", "mobile", "handset"},
    "app": {"app", "application", "instagram", "whatsapp"},
    "heart": {"heart", "like", "likes"},
    "camera": {"camera", "sensor", "lens"},
    "face": {"face", "faces"},
    "identity": {"identity", "biometrics", "biometric"},
    "server": {"server", "servers", "host"},
    "packet": {"packet", "packets", "request", "response", "message", "data"},
    "database": {"database", "databases", "storage"},
    "record": {"record", "records", "row", "entry"},
    "screen": {"screen", "display"},
    "privacy": {"privacy", "personal", "private"},
    "glasses": {"glasses", "smartglasses"},
    "document": {"document", "documents", "ruling", "order"},
    "product": {"product", "products", "inventory", "sales"},
    "lock": {"lock", "locked", "unlock"},
    "home": {"homescreen", "homepage"},
}
_TARGET_WORD = {word: target for target, words in _TARGETS.items() for word in words}
_STATE = {"red", "green", "blue", "white", "black", "on", "off", "open", "closed",
          "saved", "confirmed", "failed", "verified", "unlocked"}
_NEGATION = {"not", "never", "without", "cannot", "can't", "dont", "don't", "doesnt",
             "doesn't", "isnt", "isn't", "wont", "won't", "don", "doesn", "isn", "won"}


def _word(value):
    return re.sub(r"^[^a-z0-9]+|[^a-z0-9]+$", "", str(value).casefold())


def classify(word):
    return _WORD_ACTION.get(_word(word))


def _target(words, index):
    candidates = []
    for pos in range(max(0, index - 4), min(len(words), index + 5)):
        if pos == index:
            continue
        target = _TARGET_WORD.get(words[pos])
        if target:
            candidates.append((abs(pos - index), pos > index, pos, target))
    return min(candidates)[-1] if candidates else "scene"


def build(words):
    """Return one cue per meaningful spoken action, anchored to its word time."""
    normalized = [_word(word) for word, _ in words]
    result = []
    for index, ((word, at), token) in enumerate(zip(words, normalized)):
        if not token:
            continue
        if any(previous in _NEGATION for previous in normalized[max(0, index - 3):index]):
            continue

        action = classify(token)
        if token in {"drop","drops","dropping","dropped"} and set(normalized[max(0,index-4):index+5]) & {"connection","connectivity","signal","wifi","network"}:
            action="fail"
        following = normalized[index + 1:index + 3]
        nearby_after = normalized[index + 1:index + 5]
        previous = normalized[max(0, index - 3):index]
        if action == "send" and ("back" in nearby_after or "back" in previous or "response" in previous):
            action = "confirm"
        if token in _STATE and previous and previous[-1] in {
                "turn", "turns", "turned", "become", "becomes", "became", "change", "changes", "changed",
                "is", "are", "was", "were", "go", "goes", "went"}:
            continue
        if action is None and token in _STATE:
            action = "change"
        if action is None:
            continue

        target = _target(normalized, index)
        if action in {"scan", "verify", "compare"}:
            subject = next((_TARGET_WORD[term] for term in nearby_after if term in _TARGET_WORD), None)
            if subject:
                target = subject
        if action == "send" and "to" in nearby_after:
            destination = next((_TARGET_WORD[term] for term in nearby_after if term in _TARGET_WORD), None)
            if destination:
                target = destination
        if action == "confirm" and "response" in previous:
            destination = next((_TARGET_WORD[term] for term in nearby_after if term in _TARGET_WORD), None)
            if destination:
                target = destination
        state = next((value for value in following if value in _STATE), None)
        if state is None:
            state = {
                "open": "open", "tap": "active", "scan": "scanning", "verify": "verified",
                "compare": "compared", "send": "in_flight", "record": "recorded",
                "confirm": "confirmed", "fail": "failed", "restore": "restored",
                "block": "blocked", "remove": "removed", "process": "processing",
            }.get(action)
        result.append({
            "index": index,
            "word": token,
            "at": float(at),
            "kind": action,
            "target": target,
            "object_id": target,
            "state": state,
            "context": " ".join(normalized[max(0, index - 4):index + 5]),
        })
    return result


def states_at(actions, at):
    """Return the latest state of each stable visual object at a narration time."""
    states = {}
    for cue in actions:
        if cue["at"] > at:
            break
        if cue.get("state"):
            states[cue["object_id"]] = cue["state"]
    return states

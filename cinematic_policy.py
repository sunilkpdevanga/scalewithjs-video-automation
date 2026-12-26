"""Production presentation floor: grounded native scenes, concise diagrams.

This measures renderer coverage and scene grounding, NOT photorealism or
a subjective commercial quality score. Unsupported subjects fail closed.
"""
import json
import math
from entity_world import mentions, FALLBACK

POLICY = "adaptive-world-v2"
MIN_NATIVE = .65
MAX_DIAGRAM_RUN = 6.0
# Dedicated, reusable native assets. Never count a generic package/label as
# proof that a named physical subject was modeled.
SUPPORTED = {
    "doorbell":"doorbell", "thermostat":"thermostat", "watch":"watch",
    "phone":"handset", "tablet":"tablet", "laptop":"notebook",
    "chip":"silicon", "camera":"optics", "glasses":"wearable",
    "database":"storage", "replica":"storage", "cache":"storage",
    "server":"rack", "resolver":"network", "router":"network",
    "address":"network", "hostname":"network", "model":"inference",
    "lock":"privacy", "queue":"rack",
}
PRODUCTS = {"doorbell","thermostat","watch","phone","tablet","laptop","chip","camera","glasses"}
CONNECTED = {"doorbell","thermostat","watch","phone","tablet","laptop","camera"}
CONTEXT = set("connection connectivity connect connects connected disconnect disconnected disconnects drops dropping offline online internet network signal sync synchronization synchronize synchronizes command commands response request remote latency availability reliability consistency settings device devices state status battery charging power update updates retry retries reconnect reconnects restored restore recovery failed failure".split())
DISPLAY = {"doorbell":"smart video doorbell", "thermostat":"smart thermostat",
           "watch":"smartwatch", "chip":"processor chip", "router":"wireless router",
           "resolver":"DNS resolver", "address":"IP address record", "hostname":"hostname record"}


def kinds(words):
    return list(dict.fromkeys(k for _, k in mentions(" ".join(w for w,_ in words)) if k in SUPPORTED))


def promote(events, topic):
    """Choose native assets from narration, with short-range subject continuity.

    A product stays the same asset between its spoken mechanism beats; a
    genuine change of subject is never overridden by the episode title.
    """
    if not events:return events
    title = " ".join(str(topic.get(k,"")) for k in ("title","topic","catalog_topic"))
    title_kinds = [k for _,k in mentions(title) if k in PRODUCTS]
    spoken_kinds = [kinds(e.get("spoken",[])) for e in events]
    all_kinds = {k for ks in spoken_kinds for k in ks}
    title_anchor = next((k for k in title_kinds if k in all_kinds),None)
    previous = None
    previous_end = -100.
    for i,e in enumerate(events):
        local=spoken_kinds[i]
        words={w for w,_ in e.get("spoken",[])}
        # Existing deliberate human/device interaction scenes remain eligible;
        # do not route unrelated physical animals or people into hardware.
        chosen=None
        if title_anchor in local:
            chosen=title_anchor
        elif local:
            chosen=next((k for k in local if k in PRODUCTS),local[0])
        elif previous in CONNECTED and e["start"]-previous_end<=6 and words & CONTEXT:
            chosen=previous
        elif title_anchor in CONNECTED and words & CONTEXT and (
                any(title_anchor in ks for ks in spoken_kinds[max(0,i-2):i+3])):
            chosen=title_anchor
        # Preserve explicitly specialized UI interactions, but native diagram
        # replacements must be actual supported, grounded entity geometry.
        if chosen and e.get("editorial") and (e.get("shot")=="architecture" or
                e.get("editorial_native") or str(e.get("prop","")).startswith("media:") or
                chosen in {"doorbell","thermostat","watch"}):
            prop=SUPPORTED[chosen]
            linked=[]
            if previous in CONNECTED and previous!=chosen and previous_end>=e["start"]-4 and words & CONTEXT:
                linked.append(previous)
            if title_anchor in CONNECTED and title_anchor!=chosen and title_anchor in local:
                linked.append(title_anchor)
            e.update(shot="real_world",topology=None,prop=prop,editorial_native=True,
                     native_primary=chosen,native_context=list(dict.fromkeys(linked)),
                     native_camera=("establish","detail","tracking")[i%3],
                     native_label=DISPLAY.get(chosen,chosen.replace("_"," ")))
            for key in ("mechanism","device","props","active_prop","focus","cuts","context_plan","storyboard_actions"):
                e.pop(key,None)
        if local:
            previous=chosen or local[0]
            previous_end=e["end"]
        elif chosen:
            previous_end=e["end"]
    return events


def assess(events):
    """Quantify actual final planned native frame spans, never fake a quality score."""
    if not events:raise ValueError("Empty production scene plan")
    if any(e.get("adaptive") for e in events):
        from adaptive_storyboard import validate_events
        validate_events(events)
        total=native=0
        for e in events:
            first,stop=math.ceil(e["start"]*24),math.ceil(e["end"]*24)
            total+=stop-first
            cursor=first
            for cut in e.get("cuts",[]):
                if (cut.get("first")!=cursor or cut.get("subject")!="adaptive" or not cut.get("model")
                        or cut.get("adaptive_entities")!=e["adaptive_entities"] or cut.get("native_primary")!=e["native_primary"]
                        or cut.get("actions",[])!=e.get("adaptive_actions",[])):
                    raise ValueError("Adaptive cut does not match grounded scene")
                cursor=cut["stop"]
            if cursor!=stop or stop<=first:raise ValueError("Adaptive native timeline has gaps")
            native+=stop-first
        return dict(policy=POLICY,content_frames=total,native_entity_frames=native,native_fraction=1.0,
            opening_native=True,longest_non_native_seconds=0,generic_diagrams=[],passed=True,
            scope="100% grounded native scene coverage, not a subjective premium quality rating")
    total=native=0; longest=run=0; opening=False; generic_diagrams=[]
    for i,e in enumerate(events):
        first,stop=math.ceil(e["start"]*24),math.ceil(e["end"]*24)
        n=stop-first
        if n<=0:raise ValueError("Empty production cinematic scene")
        total+=n
        if e.get("shot")=="architecture":
            visual=e.get("mechanism",{})
            # Pure relabeling of generic concept boxes is not an explanatory
            # diagram. Require grounded motion/relationship or real topology.
            if e.get("topology")=="story" or (e.get("topology")=="mechanism" and
                    any(node.get("role")=="concept" for node in visual.get("nodes",[])) and
                    not any(a.get("directed") or a.get("source") and a.get("source")!=a.get("target")
                        for a in visual.get("actions",[]))):
                generic_diagrams.append(e.get("scene_id",str(i)))
        cuts=e.get("cuts",[]) if e.get("shot")=="real_world" else []
        spans=[]
        for c in cuts:
            if (c.get("model") and c.get("subject") in FALLBACK and
                    (c.get("native_primary") in SUPPORTED or
                     FALLBACK[c["subject"]] in kinds(c.get("words",[])))):
                a,b=max(first,c["first"]),min(stop,c["stop"])
                if b>a:spans.append((a,b))
        cursor=first
        for a,b in sorted(spans):
            if a<cursor:raise ValueError("Overlapping native coverage")
            if a>cursor:
                run+=a-cursor;longest=max(longest,run)
            if i==0 and a==first:opening=True
            native+=b-a;run=0;cursor=b
        run+=stop-cursor;longest=max(longest,run)
    fraction=native/total
    return dict(policy=POLICY,content_frames=total,native_entity_frames=native,
                native_fraction=round(fraction,4),opening_native=opening,
                longest_non_native_seconds=round(longest/24,3),
                generic_diagrams=generic_diagrams,
                passed=opening and fraction>=MIN_NATIVE and longest<=MAX_DIAGRAM_RUN*24 and not generic_diagrams,
                scope="Grounded native renderer coverage floor; not photorealism or audience-retention measurement.")


def require(events):
    report=assess(events)
    if not report["passed"]:
        raise ValueError("No eligible verified visual for native cinematic coverage: "
                         +json.dumps(report,sort_keys=True))
    return report


def verify_folder(folder):
    review=json.loads((folder/"review.json").read_text())
    if review.get("cinematic_policy")!=POLICY:
        raise ValueError("Missing native-first cinematic production policy")
    events=json.loads((folder/"direction.json").read_text())
    if not all(e.get("adaptive") for e in events):
        raise ValueError("Missing adaptive native scene coverage")
    report=require(events)
    plates=folder/"world-plates"
    renderer=json.loads((plates/"renderer.json").read_text())
    if renderer.get("renderer")!="native" or renderer.get("visual_backend")!="native" or renderer.get("preview_only"):
        raise ValueError("Native coverage needs actual native master render evidence")
    if review.get("topic",{}).get("slot"):
        native=renderer.get("native") or {}
        if native.get("quality_contract")!="native-hd-v1":
            raise ValueError("Publication requires native HD frames, not enlarged previews")
    motion=json.loads((plates/"motion.json").read_text())
    def key(c):
        return (c["first"],c["stop"],c["subject"],c.get("native_primary"),c.get("words",[]),c.get("adaptive_entities",[]),c.get("actions",[]),c.get("camera"),c.get("native_variant"),c.get("repair_attempt"))
    planned=[key(c) for e in events if e.get("shot")=="real_world" for c in e.get("cuts",[])]
    if planned!=[key(c) for c in motion]:
        raise ValueError("Final native cut list differs from rendered motion manifest")
    log_path=folder/"visual-recovery.json"
    if log_path.exists():
        log=json.loads(log_path.read_text())
        master_attempts=[a for a in log.get("attempts",[]) if a.get("stage")=="master" and a.get("scenes")]
        if master_attempts and not (plates/"native-repairs.json").exists():
            raise ValueError("Missing native regeneration ledger")
    from hosted_render import verify_evidence
    verify_evidence(plates)
    return report

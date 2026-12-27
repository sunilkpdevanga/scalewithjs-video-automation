"""Compile a bounded declarative world from grounded, timestamped narration.

The graph is independent of Blender and is replayable at any frame. IDs,
placements and state are scoped to an episode, not a camera cut.
"""
from collections import defaultdict
import math
import re

from tech_scenes import GROUPS

# Original asset families, never arbitrary model-generated Python or file paths.
ALIASES = {
    "doorbell": ("smart doorbell", "video doorbell", "doorbell", "smart video doorbell"),
    "thermostat": ("smart thermostat", "thermostat"),
    "watch": ("smartwatch", "smart watch", "fitness watch", "fitness tracker"),
    "phone": ("phone", "smartphone", "iphone", "mobile phone", "mobile device", "handset", "app", "mobile app", "screen"),
    "laptop": ("laptop", "macbook", "notebook", "notebook computer", "dashboard", "web dashboard"),
    "tablet": ("tablet", "ipad"),
    "chip": ("chip", "processor", "cpu", "gpu", "microchip", "microprocessor", "semiconductor"),
    "database": ("database", "data storage", "storage drive", "cloud storage", "primary database"),
    "replica": ("replica", "read replica", "database replica", "replicas"),
    "cache": ("cache", "edge cache"),
    "resolver": ("dns resolver","dns server","local dns","dns","name server","resolver"),
    "address": ("ip address","ip addresses","address mapping","network address","network addresses"),
    "hostname": ("host name","hostname","host names","domain name","domain names"),
    "router": ("router", "wifi", "wi fi", "wireless network", "balancer", "rate limiter"),
    "camera": ("camera", "webcam", "camera lens", "lens", "camera feed", "security camera", "sensor"),
    "glasses": ("smart glasses", "glasses", "smartglasses", "ar glasses"),
    "server": ("server", "server rack", "data center", "cloud server", "edge server", "host"),
    "model": ("ai", "ai model", "neural network", "language model", "chatbot", "ai agent", "llm"),
    "person": ("person", "user", "client", "worker", "operator", "advisor", "attacker", "customer"),
    "document": ("document", "record", "row", "entry", "ruling", "order"),
    "lock": ("lock", "privacy", "identity", "security flaw", "vulnerability"),
    "queue": ("queue", "task", "job"),
    "product": ("product", "inventory", "stock"),
}
FALLBACK = dict(adaptive="adaptive",doorbell="doorbell",thermostat="thermostat",watch="watch",handset="phone",update="phone",notebook="laptop",tablet="tablet",silicon="chip",
                storage="database",network="router",workspace="laptop",optics="camera",
                wearable="glasses",rack="server",inference="model",privacy="lock",
                legal="document",retail="product",intrusion="lock",advisor="person")
FAMILIES = frozenset(FALLBACK)
TOKENS = {}
for kind, aliases in ALIASES.items():
    for alias in aliases:
        TOKENS[alias] = kind
        TOKENS[alias+"s"] = kind
TERMS = sorted(TOKENS, key=lambda s: (-len(s.split()), -len(s), s))
STYLES = {"metal", "glass", "polymer", "paper", "fabric"}
LAYOUTS = {"workbench", "network lab", "operations center", "studio"}
MATERIAL = dict(doorbell="polymer",thermostat="polymer",watch="metal",phone="glass",laptop="metal",tablet="glass",chip="metal",camera="metal",
                document="paper",person="fabric",product="polymer",glasses="polymer")


def mentions(text):
    words=re.findall(r"[a-z0-9]+", text.casefold())
    found=[]
    i=0
    while i<len(words):
        term=next((t for t in TERMS if words[i:i+len(t.split())]==t.split()),None)
        if term:
            found.append((i,TOKENS[term]))
            i+=len(term.split())
        else:
            i+=1
    return found


def canonical(text):
    found=mentions(str(text))
    return found[0][1] if found else None


def compile_world(plan, fps):
    """Compile actions with stable endpoints, exact frame onset and persistent state."""
    scopes=defaultdict(list)
    for shot in plan:
        if shot["subject"] in FAMILIES:
            scopes[shot.get("continuity_id","episode")].append(shot)
    worlds={}
    for scope,shots in scopes.items():
        if any(s.get("adaptive") for s in shots):
            if not all(s.get("adaptive") for s in shots):
                raise ValueError("Mixed adaptive and legacy native world")
            from adaptive_storyboard import world
            worlds[scope]=world(shots,fps)
            continue
        entities={}
        actions=[]
        layout=next((s.get("environment") for s in shots if s.get("environment") in LAYOUTS),None)
        if layout is None:
            layout="network lab" if any(s["subject"] in {"network","rack","storage"} for s in shots) else "workbench"
        def ensure(kind):
            if kind not in entities:
                n=len(entities)
                entities[kind]=dict(id=kind,kind=kind,material=MATERIAL.get(kind,"metal"),
                    position=[round((n%3-1)*2.0,3),round((n//3)*2.25,3),
                              .06 if kind in {"person","server","resolver","cache","queue"} else .85],
                    first_frame=10**9)
            return kind
        for shot in shots:
            text=" ".join(w for w,_ in shot["words"])
            spoken_kinds=[kind for _,kind in mentions(text)]
            primary=ensure(shot.get("native_primary") or (next((kind for kind in spoken_kinds if kind in {"resolver","address","hostname"}),FALLBACK[shot["subject"]])
                           if shot["subject"]=="network" else FALLBACK[shot["subject"]]))
            local=[primary]
            for kind in shot.get("native_context",[]):
                if kind in ALIASES and kind not in local:
                    ensure(kind);local.append(kind)
            for _,kind in mentions(text+" "+" ".join(shot.get("objects",[]))):
                ensure(kind)
                if kind not in local: local.append(kind)
            for spec in shot.get("entity_specs",[]):
                kind=canonical(spec.get("name",""))
                if kind in local and spec.get("material") in STYLES:
                    entities[kind]["material"]=spec["material"]
            for cue in shot.get("actions",[]):
                utterance=shot.get("event_spoken",shot["words"])
                i=cue.get("index",0)
                # Use the whole utterance, including future nouns beyond a camera cut.
                # The original verb timestamp, not the recipient noun, controls onset.
                start=max(0,i-7)
                words=[w for w,_ in utterance[start:i+10]]
                context=" ".join(words) or cue.get("context","")
                if not words: words=context.split()
                # Transfer endpoints use ordered narration roles, not a decorative icon.
                near=mentions(context)
                target=canonical(cue.get("target","")) or primary
                if cue["kind"] in {"send","confirm","compare"}:
                    word=cue.get("word","")
                    verb=i-start if 0<=i-start<len(words) else next((j for j,w in enumerate(words) if w==word),len(words)//2)
                    actor=next((kind for i,kind in reversed(near) if i<verb),primary)
                    prep=next((j for j in range(verb+1,len(words)) if words[j] in {"to","through","into","from"}),verb)
                    dest=next((kind for j,kind in near if j>prep and kind!=actor),
                              next((kind for j,kind in near if j>verb and kind!=actor),target))
                    target=dest
                    if cue["kind"]=="compare":
                        following=list(dict.fromkeys(kind for j,kind in near if j>verb))
                        if len(following)>=2:actor,target=following[:2]
                else:
                    actor=primary
                    verb=i-start
                    if cue["kind"] in {"tap","open","scan","verify","compare","record"}:
                        # An explicitly spoken human is an actor, not the device itself.
                        prior=next((kind for j,kind in reversed(near) if j<verb),None)
                        if prior=="person":
                            actor=prior
                            target=next((kind for j,kind in near if j>verb and kind!="person"),target)
                    if cue["kind"]=="record":
                        prep=next((j for j in range(verb+1,len(words)) if words[j] in {"in","into","to"}),None)
                        if prep is not None:
                            target=next((kind for j,kind in near if j>prep),target)
                    if cue["kind"] in {"remove","restore"}:
                        target=next((kind for j,kind in near if j>verb),target)
                for kind in (actor,target):
                    ensure(kind)
                    if kind not in local: local.append(kind)
                onset=max(shot["first"],math.ceil(cue["at"]*fps))
                if onset>=shot["stop"]: continue
                actions.append(dict(id=len(actions),actor=actor,target=target,kind=cue["kind"],
                    state=cue.get("state"),frame=onset,at=cue["at"],
                    end=onset+max(2,round(.48*fps)),word=cue.get("word"),context=context))
            # Retain all grounded endpoints; the renderer chooses composition around these.
            shot["entity_ids"]=local
            shot["primary_entity"]=primary
            if shot.get("editorial"):
                # Actual mention onsets, independent of camera cuts.
                shot["entity_focus"]=[dict(entity=kind,frame=math.ceil(shot["words"][index][1]*fps))
                    for index,kind in mentions(text) if index<len(shot["words"])]
            for kind in local:
                entities[kind]["first_frame"]=min(entities[kind]["first_frame"],shot["first"])
        actions.sort(key=lambda a:(a["frame"],a["id"]))
        for i,a in enumerate(actions):
            a["id"]=i
        worlds[scope]=dict(version=1,scope=scope,layout=layout,entities=list(entities.values()),actions=actions)
    return worlds


def snapshot(world, frame):
    """Deterministic state replay; never reset on a camera cut."""
    states={e["id"]:dict(position=list(e["position"]),status="idle",visible=frame>=max(e["first_frame"],e.get("install_frame",e["first_frame"])),
                         records=0,history=[]) for e in world["entities"]}
    if world.get("adaptive"):
        from narrative_world import position
        for e in world["entities"]:states[e["id"]]["position"]=list(position(world,e,frame))
    for action in world["actions"]:
        if action["frame"]>frame: break
        state=states[action["target"]]
        kind=action["kind"]
        state["history"].append(action["id"])
        state["status"]=action["state"] or kind
        if kind in {"send","confirm"}:
            if frame>=action["end"] and kind=="send":
                state["status"]="received"
            actor=states[action["actor"]]
            if action["actor"]!=action["target"]:
                actor["history"].append(action["id"])
                actor["status"]="sent" if frame>=action["end"] else "in_flight"
        if kind=="record": state["records"]+=1
        if kind=="remove" and frame>=action["end"]: state["visible"]=False
        if kind in {"restore","install"}: state["visible"]=True
    return states

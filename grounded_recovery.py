"""Repair native scene content before the persistent Blender world is frozen.

Recovery never changes narration or timing. New entities are literal mentions
with known geometry; opaque/custom assets are retained rather than guessed.
Rebuild actions only from the original spoken words and grounded endpoints.
"""
import copy

def revise(events, ids, attempt):
    from adaptive_storyboard import (occurrences, action_plan, environment,
        bind_receipt_views, bind_packet_views, bind_service_views, validate_events, GENERIC, MAX_ENTITIES, lexical_kind)
    original=copy.deepcopy(events)
    # All instances of an entity must agree; packet/segmentation specialization
    # is applied to the whole narration, not just the failing camera.
    bind_packet_views(events)
    registry={r["id"]:r for e in events for r in e["adaptive_entities"]}
    # Repair an incorrect illustrative kind when the *exact* spoken phrase
    # names a supported, more specific native mechanism. Apply to every
    # occurrence so a single persistent entity never changes kind mid-video.
    updates={}
    for e in events:
        if e["scene_id"] not in ids:continue
        for r in occurrences(e["spoken"]):
            prior=registry.get(r["id"])
            if (prior and prior["kind"].startswith("semantic_") and not prior.get("packet_view")
                    and prior["name"]==r["name"] and r["name"] not in GENERIC
                    and r["kind"]!="custom" and r["kind"]!=prior["kind"]
                    and lexical_kind(r["name"])==r["kind"]):
                updates[r["id"]]=r["kind"]
    for e in events:
        for r in e["adaptive_entities"]:
            if r["id"] in updates:r["kind"]=updates[r["id"]]
    for e in events:
        if e["scene_id"] not in ids:continue
        old=e["adaptive_entities"]
        local=occurrences(e["spoken"])
        exact=[]
        for r in local:
            if r["kind"]=="custom" or r["name"] in GENERIC:continue
            prior=registry.get(r["id"])
            if not prior:
                if len(registry)>=MAX_ENTITIES:continue
                prior=dict(r)
                registry[r["id"]]=prior
            # Preserve identity, type, and any original recipe. Anchor and
            # timestamp come from the current literal occurrence.
            current={**prior,"anchor":r["name"],"at":r["at"],"index":r["index"]}
            if current["id"] not in {x["id"] for x in exact}:exact.append(current)
        if not exact:continue
        # Re-evaluate the spoken relationship over all grounded endpoints,
        # including subjects discarded by the former three-entity cap.
        candidates=exact[:]
        for r in old:
            if r["id"] not in {x["id"] for x in candidates}:candidates.append(r)
        actions=action_plan(e,candidates,local)
        action=next((a for a in actions if a["actor"]!=a["target"]),None)
        if action is None:action=next(iter(actions),None)
        wanted=[]
        if action:
            wanted=[action["actor"],action["target"]]
        # A later attempt prefers a newly introduced literal relationship; do
        # not invent objects just to make an image look more varied.
        missing=[r["id"] for r in exact if r["id"] not in {x["id"] for x in old}]
        order=list(dict.fromkeys(wanted+missing+[r["id"] for r in exact]+[r["id"] for r in old]))
        if attempt>1:
            # Recompose the actual native scene, not just its camera. Drop
            # carried entities unless they are grounded action endpoints.
            local_ids={r["id"] for r in exact}
            order=list(dict.fromkeys(wanted+[k for k in order if k in local_ids]))
            if attempt>=3 and len(order)>2:
                # Keep the actual routed data/address as well as endpoints.
                # Removing these literal objects makes a routing explanation
                # look like two unrelated devices.
                essential={r["id"] for r in exact if r.get("packet_view") or
                    r["kind"] in {"address","hostname","resolver"} or
                    r["name"] in {"packet","packets","network","networks","data packet","data packets"}}
                order=list(dict.fromkeys(wanted+[k for k in order if k in essential]+order))
                order=order[:max(2,min(4,len(set(wanted)|essential)))]
        selected=[next(r for r in candidates if r["id"]==key) for key in dict.fromkeys(order[:4])]
        if not selected:continue
        e["adaptive_entities"]=selected
        e["adaptive_actions"]=action_plan(e,selected,local)
        e["native_primary"]=selected[0]["id"]
        e["native_label"]=selected[0]["name"]
        e["adaptive_environment"]=environment(r["kind"] for r in selected)
    # Restore the service workload mapping without reframing accepted cuts.
    bind_receipt_views(events)
    bind_service_views(events,repair_ids=ids)
    # Bind any newly restored packet entity consistently across all its scenes.
    bind_packet_views(events)
    # "Network transfers during intermittent connectivity" is one link,
    # not two antennas sending a packet to each other.
    for e in events:
        if e["scene_id"] not in ids:continue
        items=e["adaptive_entities"]
        if (len(items)==2 and all(x["kind"]=="semantic_signal" for x in items)
                and {x["name"] for x in items}=={"network","connectivity"}
                and any(w in {"transfer","transfers"} for w,t in e["spoken"])
                and all(a["kind"]=="send" for a in e["adaptive_actions"])):
            entity=next(x for x in items if x["name"]=="network")
            e.update(adaptive_entities=[entity],native_primary=entity["id"],native_label="network")
            for cue in e["adaptive_actions"]:
                cue.update(actor=entity["id"],target=entity["id"],object_id=entity["id"])
    validate_events(events)
    return {e["scene_id"] for old,e in zip(original,events) if old!=e}


def reconnect(events, ids):
    """Restore a spoken actor or recipient split across two cuts of one sentence."""
    from adaptive_storyboard import action_plan, validate_events
    from transfer_story import direction
    changed=set()
    for i, shot in enumerate(events):
        if shot["scene_id"] not in ids or not shot.get("phrase") or direction(events,i):
            continue
        actions=shot.get("adaptive_actions",[])
        if not any(a["actor"]==a["target"] and a["kind"] in
                   {"send","compare","sync","verify","process","confirm","scan"}
                   for a in actions):
            continue
        group=[n for n in events[max(i-1,0):i+2] if
               n.get("phrase")==shot["phrase"] and
               n.get("continuity_id")==shot.get("continuity_id")]
        if len(group)<2:continue
        words=[pair for n in group for pair in n["spoken"]]
        # Do not borrow unrelated carried objects or reinterpret negated actions.
        local=[]
        for n in group:
            for obj in n["adaptive_entities"]:
                index=next((j for j,(word,t) in enumerate(words)
                            if obj["at"]==t and obj["name"].split()[0]==word),None)
                if index is not None and obj["kind"] not in {"custom","person"}:
                    local.append(dict(obj,index=index))
        local.sort(key=lambda r:r["index"])
        if len({r["id"] for r in local})<2:continue
        by_id={r["id"]:r for r in local}
        for cue in action_plan(dict(shot,spoken=words),local,local):
            if cue["actor"]==cue["target"]:continue
            old=next((a for a in actions if a["at"]==cue["at"] and a["kind"]==cue["kind"]
                      and a["actor"]==a["target"]),None)
            if not old:continue
            if cue["kind"]=="send":
                # In "server sends a response to the browser", the response
                # is the payload and the browser is the receiving endpoint.
                to=next((j for j,(w,_) in enumerate(words) if j>cue["index"] and w=="to"),None)
                if to is not None:
                    recipient=next((r for r in local if to<r["index"]<=to+3
                                    and r["id"]!=cue["actor"]),None)
                    if recipient:cue["target"]=recipient["id"]
            items=shot["adaptive_entities"]
            missing=[k for k in (cue["actor"],cue["target"]) if k not in {x["id"] for x in items}]
            if len(items)+len(missing)>4:continue
            items.extend(copy.deepcopy(by_id[k]) for k in missing)
            old.update(actor=cue["actor"],target=cue["target"],object_id=cue["target"],
                       context=cue["context"])
            shot.update(native_primary=cue["actor"],native_label=by_id[cue["actor"]]["name"])
            changed.add(shot["scene_id"])
            break
    if changed:validate_events(events)
    return changed


def restore_context(events,ids):
    """Rejoin a split explanation after a failed single-subject correction."""
    from adaptive_storyboard import validate_events
    from transfer_story import direction
    changed=set()
    for i,e in enumerate(events):
        if (e["scene_id"] not in ids or not e.get("phrase") or direction(events,i)
                or len(e["adaptive_entities"])!=1):
            continue
        item=e["adaptive_entities"][0]
        # Only bring back a named, established subject, never a speculative
        # actor from a different sentence or another regression episode.
        if i==0 or item["kind"] in {"person","custom"}:continue
        prior=events[i-1]
        if (prior.get("phrase")!=e["phrase"] or prior.get("continuity_id")!=e.get("continuity_id")
                or abs(prior["end"]-e["start"])>.1):continue
        partner=next((obj for obj in reversed(prior["adaptive_entities"])
                      if obj["id"]!=item["id"] and obj["kind"] not in {"person","custom"}
                      and prior["start"]<=obj["at"]<prior["end"]),None)
        if partner:
            e["adaptive_entities"].append(copy.deepcopy(partner))
            changed.add(e["scene_id"])
    if changed:validate_events(events)
    return changed

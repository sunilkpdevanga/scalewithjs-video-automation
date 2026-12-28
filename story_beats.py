"""Replay a narrated operation on the device and in the service world."""
import math

CUES={
    "send":"send sends sending submit submits uploads upload transfer transfers transferring initiated",
    "error":"error errors fails failed failure lost rejected blocked timeout interrupted unavailable",
    "wait":"pending waits waiting delayed queued stalled",
    "undo":"reversal reverse reverses reversed rollback undo refund refunded restores restored",
    "retry":"retry retries retrying reprocesses reprocess reorders replays retransmits reconnects",
    "done":"succeeds successful successfully completed confirmed delivered saved synchronized recovered",
}
LOOKUP={word:key for key,terms in CUES.items() for word in terms.split()}
PAY={"payment","payments","transaction","transactions","bank","transfer","transfers","wallet","refund"}
WORK={"request","requests","data","message","messages","file","upload","sync","order","queue","download","server","database","api","packet","packets"}
NEG={"doesn't","isn't","can't","never","not","avoid","avoids","without","prevent","prevents","no","cannot"}
LABEL={"ready":"Ready","send":"Sending","error":"Failed","wait":"Pending","undo":"Reversing",
       "retry":"Retrying","done":"Complete"}
COLOUR={"ready":"white","send":"blue","error":"red","wait":"gold","undo":"gold","retry":"blue","done":"green"}


def cues(words,fps):
    result=[]
    for i,(word,t) in enumerate(words):
        kind=LOOKUP.get(word)
        if word=="transfer" and i and words[i-1][0] in WORK|PAY:continue
        if not kind or NEG.intersection(w for w,_ in words[max(0,i-3):i]):continue
        if i and words[i-1][0] in {"a","the","this","each"} and word in {"transfer","send","upload","retry"}:continue
        if not result or result[-1][1]!=kind:
            result.append([math.ceil(t*fps),kind])
    return result


def roles(words):
    """Pick an explanatory route from named components in this continuity scope."""
    if words & {"replica","replicas","replication"}:
        return ("Primary","Sync","Replica")
    if words & {"queue","queued","worker","workers"}:
        return ("Producer","Queue","Worker")
    if words & {"cache","cdn","edge"}:
        return ("Client","Cache","Origin")
    if words & {"message","messages","recipient","chat"}:
        return ("Sender","Relay","Receiver")
    if words & {"database","api","server","servers"}:
        return ("Client","API" if "api" in words else "Server","Database" if "database" in words else "Store")
    if words & {"payment","payments","transaction","transactions","bank","wallet"}:
        return ("Wallet","Gateway","Bank")
    return ("Client","Service","Store")


def editor_track(plan,fps):
    words=[pair for shot in plan for pair in shot["words"]]
    states={"Grammar":"grammar typo spelling punctuation","Review":"inconsistency inconsistencies discrepancies unsupported warning flags flagged",
            "Source":"source sources document citation evidence compares compare checks verify",
            "Edited":"corrected fixes replaces rewrites corrected revised"}
    tags={token:k for k,terms in states.items() for token in terms.split()}
    track=[]
    for i,(word,t) in enumerate(words):
        if word not in tags or NEG.intersection(w for w,_ in words[max(0,i-3):i]):continue
        if not track or tags[word]!=track[-1][1]:
            track.append([math.ceil(t*fps),tags[word]])
    return track


def bind(plan,entities,fps):
    """Use a shared clock only for a multi-beat, single-operation sequence."""
    words={w for shot in plan for w,t in shot["words"]}
    for entity in entities.values():
        if entity["kind"]=="semantic_interface" and entity["name"] in {"writing assistant","writing assistants","text editor","document editor","word processor"}:
            entity["edit_track"]=editor_track(plan,fps)
            entity["edit_fps"]=fps
    if not words.intersection(WORK|PAY):return
    track=[]
    # A usage error in prose is not a failed data transfer. Resolve the
    # local clause across adjacent cuts before sharing a status across devices.
    timeline=[pair for shot in plan for pair in shot["words"]]
    for index,(word,t) in enumerate(timeline):
        if word not in LOOKUP:continue
        nearby={w for w,_ in timeline[max(0,index-4):index+4]}
        if word in {"error","errors"} and nearby & {"grammar","spelling","syntax","typing","typo","punctuation"}:continue
        if not track and not nearby.intersection((WORK|PAY)-{"data"}):continue
        local=timeline[max(0,index-3):index+1]
        for row in cues(local,fps):
            if row[0]!=math.ceil(t*fps):continue
            if not track or track[-1][1]!=row[1]:track.append(row)
    if len({s for t,s in track})<2:return
    payment=bool(words & (PAY-{"transfer","transfers"}))
    for e in entities.values():
        if e.get("packet_view") or e.get("display_track"):continue
        kind=e["kind"]
        if kind=="semantic_payment" and set(e["name"].split()) & PAY and not e.get("handled_by"):
            view="handset"
        elif kind in {"semantic_record","semantic_queue"} and set(e["name"].split()) & WORK and not e.get("handled_by"):
            view="route"
        elif kind=="phone" and not any(v not in {"Sending","Received"} for t,v in e.get("dashboard",[])):
            view="handset"
        else:continue
        e["operation"]=dict(track=track,view=view,fps=fps,roles=roles(words),title="Payment" if payment else "Transfer")
    for shot in plan:
        shot.pop("operation_focus",None)
        shot.pop("operation_view",None)
        if shot.get("gesture") or shot.get("native_variant","auto")!="auto":continue
        options=[entities[k] for k in shot["entity_ids"] if entities[k].get("operation")]
        if not options:continue
        local={w for w,_ in shot["words"]}
        if shot.get("display_id") and local & {"phone","tablet","laptop","screen","smartphone"}:continue
        if not local.intersection(PAY|WORK|LOOKUP.keys()):continue
        if any(entities[k]["kind"]=="person" for k in shot["entity_ids"]):continue
        desired="route" if local & {"data","server","database","queue","packets","reorders","reprocesses","network","request","requests"} else "handset"
        subject=next((e for e in options if e["operation"]["view"]==desired),None)
        if subject and (shot["primary_entity"]==subject["id"] or local & LOOKUP.keys()):
            shot["operation_focus"]=subject["id"]
            shot["operation_view"]=desired


def state(op,frame):
    kind="ready";start=0;attempt=0;origin=0.;target=0.
    span=max(1,round(op["fps"]*.86))
    for t,next_kind in op["track"]:
        if t>frame:break
        q=min(1,max(0,(t-start)/span))
        origin=origin+(target-origin)*q*q*(3-2*q)
        if next_kind in {"send","retry"}:
            attempt+=1
            if next_kind=="retry" or kind=="done":origin=0.
        kind,start=next_kind,t
        target={"send":.8,"error":origin,"wait":origin,"undo":0.,"retry":.8,"done":1.}[kind]
    q=min(1,max(0,(frame-start)/span))
    return kind,origin+(target-origin)*q*q*(3-2*q),attempt


def build(e,b,c,label,paint):
    import bpy
    op=e["operation"]
    metal=paint("Anodized case",(.08,.115,.16),.24,.76)
    dark=paint("Obsidian ceramic",(.007,.012,.024),.22,.18)
    def led(name,rgb):
        m=bpy.data.materials.new(name);m.use_nodes=True
        node=m.node_tree.nodes.new("ShaderNodeEmission")
        node.inputs[0].default_value=(*rgb,1)
        m.node_tree.links.new(node.outputs[0],m.node_tree.nodes["Material Output"].inputs["Surface"])
        return m
    colors={k:led(k,v) for k,v in dict(white=(.95,1,1),blue=(.04,.57,1),green=(.04,.93,.52),
              gold=(1,.55,.04),red=(1,.055,.065),dim=(.06,.11,.18),panel=(.009,.022,.052)).items()}
    stages={"ready"}|{k for _,k in op["track"]}
    if op["view"]=="handset":
        b("aluminium rail",(0,0,.61),(.72,.15,1.22),metal,.07)
        b("bezel",(0,-.08,.61),(.685,.024,1.18),dark,.01)
        b("OLED",(0,-.098,.61),(.635,.014,1.115),colors["panel"],.006)
        b("earpiece",(0,-.115,1.13),(.16,.01,.027),dark,.004)
        b("power",(.365,0,.78),(.023,.05,.17),metal,.01)
        label("app",(0,-.12,1.015),op["title"],.085,colors["white"])
        b("track",(0,-.12,.51),(.52,.012,.034),colors["dim"],.005)
        label("caption",(0,-.12,.38),"ATTEMPT",.045,colors["white"])
        for n in range(1+sum(k in {"send","retry"} for _,k in op["track"])):
            label("attempt",(0,-.12,.245),f"{n:02}",.13,colors["white"])["beat_count"]=n
        for k in sorted(stages):
            tint=colors[COLOUR[k]]
            label("status",(0,-.12,.71),LABEL[k],.092,tint)["beat_state"]=k
            bar=b("progress",(0,-.14,.51),(.52,.014,.034),tint,.004)
            bar["beat_state"]=k;bar["beat_bar"]=True
    else:
        b("network base",(0,0,.08),(1.38,.69,.14),metal,.04)
        for i,x in enumerate((-.48,0,.48)):
            b("node",(x,0,.46),(.36,.36,.64),dark,.035)
            for j in range(4):
                z=.25+.134*j
                b("blade",(x,-.195,z),(.31,.056,.105),metal,.009)
                for n in range(3):
                    b("vent",(x-.11+.035*n,-.229,z),(.017,.014,.065),dark,.003)
                b("led",(x+.095,-.23,z),(.048,.012,.024),colors["blue"],.004)
            for k in sorted(stages):
                strip=b("node activity",(x,-.208,.745),(.29,.025,.036),colors[COLOUR[k]],.008)
                strip["beat_state"]=k
                strip["beat_node"]=i
            label("role",(x,-.26,.85),op.get("roles",("Client","Service","Store"))[i],.078,colors["white"])
        b("channel",(0,-.31,.43),(1.03,.026,.03),colors["dim"],.008)
        for k in sorted(stages):
            tint=colors[COLOUR[k]]
            label("route status",(0,-.32,1.04),LABEL[k],.112,tint)["beat_state"]=k
            for j in range(3):
                packet=b("packet",(0,-.37,.43),(.096-j*.02,.07,.09-j*.02),tint,.012)
                packet["beat_state"]=k;packet["beat_packet"]=j


def pose(o,s):
    kind,value,count=s
    if "beat_count" in o:o.hide_render=o["beat_count"]!=count
    if "beat_state" not in o:return
    o.hide_render=o["beat_state"]!=kind
    if "beat_node" in o:
        # Illuminate upstream nodes in order and extinguish them on reversal.
        # A failed hop never lights downstream nodes.
        o.hide_render |= kind=="ready" or value<o["beat_node"]*.5
    if "beat_bar" in o:
        o.scale.x=max(.001,value)
        o.location.x-=.26*(1-value)
    if "beat_packet" in o:
        j=o["beat_packet"]
        x=value+(.11 if kind=="undo" else -.11)*j
        o.hide_render |= x<0 or x>1
        o.location.x+=.96*(x-.5)


def continue_gesture(previous,event,entities,actions):
    words=[w for w,_ in event["spoken"]]
    if not set(words)&{"she","he","they"} or any(e["kind"]=="person" for e in entities):return
    people={e["id"]:e for beat in previous for e in beat.get("adaptive_entities",[])
            if e["kind"]=="person" and not e.get("inherited_actor")}
    devices=[e for e in entities if e["kind"] in {"phone","tablet","laptop","watch"}]
    if len(people)!=1 or len(devices)!=1 or len(entities)>=3:return
    actor=next(iter(people.values()))
    for i,w in enumerate(words):
        if w not in {"tap","taps","press","presses","touch","touches"}:continue
        if not set(words[:i])&{"she","he","they"} or NEG.intersection(words[:i]):continue
        if not any(e["id"]==actor["id"] for e in entities):
            entities.append(dict(actor,inherited_actor=True))
        target=devices[0]["id"]
        actions[:]=[a for a in actions if a["index"]!=i]
        actions.append(dict(index=i,word=w,at=event["spoken"][i][1],kind="tap",actor=actor["id"],
            target=target,object_id=target,state="active",context=" ".join(words)))
    actions.sort(key=lambda a:a["index"])

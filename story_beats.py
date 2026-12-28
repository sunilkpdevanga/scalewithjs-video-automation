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


def playback_track(plan,fps):
    timeline=[pair for shot in plan for pair in shot["words"]]
    terms={w for w,t in timeline}
    if not terms & {"video","videos","youtube","playback","movie"}:return []
    if not terms & {"buffering","bitrate","bitrates","streaming","buffers","stalls","playback"}:return []
    track=[]
    for i,(word,t) in enumerate(timeline):
        if NEG.intersection(w for w,_ in timeline[max(0,i-3):i]):continue
        if word in {"buffering","stalls","freezes","loading","spinning"}:phase="Buffering"
        elif word in {"resumes","restarts","plays","playing","resumed"}:phase="Playing"
        elif word in {"pauses","paused"}:phase="Paused"
        else:continue
        if not track or phase!=track[-1][1]:track.append([math.ceil(t*fps),phase])
    return track or [[0,"Playing"]]


def playhead(track,frame,fps):
    phase="Playing"
    elapsed=start=0
    for at,new in track:
        if at>frame:break
        if phase=="Playing":elapsed+=at-start
        start,phase=at,new
    if phase=="Playing":elapsed+=frame-start
    return phase,elapsed/fps,(frame-start)/fps


def player_mesh(e,b,c,label,paint):
    """Emissive scene layers on a physical screen. Animate the film on its own clock."""
    import bpy
    def pixel(name,color):
        m=bpy.data.materials.new("Player "+name)
        m.use_nodes=True
        tree=m.node_tree
        glow=tree.nodes.new("ShaderNodeEmission")
        glow.inputs["Color"].default_value=(*color,1)
        tree.links.new(glow.outputs[0],tree.nodes["Material Output"].inputs[0])
        return m
    ink=pixel("ink",(.008,.015,.043))
    sky=pixel("sky",(.22,.45,.91))
    sea=pixel("ocean",(.012,.12,.29))
    ice=pixel("ice",(.86,.97,1))
    gold=pixel("sun",(1,.46,.09))
    coral=pixel("coral",(1,.052,.071))
    teal=pixel("teal",(.01,.72,.64))
    body=paint("Media bezel",(.06,.08,.11),.22,.72)
    phone=e["player"]=="phone"
    w,h,y=(.57,.95,-.117) if phone else (1.33,.89,-.09)
    z=.61 if phone else .67
    if e["player"]=="rack":
        w,h,y,z=1.01,.72,-.584,.72
    elif not phone:
        b("player housing",(0,.025,z),(1.43,.20,1.),body,.047)
        b("player foot",(0,.12,.063),(.72,.42,.12),body,.026)
        b("player support",(0,.10,.19),(.17,.13,.28),body,.022)
    def rect(name,x,v,width,height,mat,depth=1,role="body"):
        return b(name,(x*w,y-.008*depth,z+v*h),(width*w,.005,height*h),mat,.001,role)
    rect("screen",0,0,1,1,ink,0)
    if e["player"]=="meter":
        label("meter header",(0,y-.02,z+.35*h),"NETWORK THROUGHPUT",.081,ice)
        rect("axis",0,-.32,.9,.015,ice)
        rect("stream demand",0,.05,.90,.012,gold)
        for j in range(14):
            bar=rect("samples",-.41+j*.063,-.026,.048,.57,teal,2,"adaptive_play_rate")
            bar["sample"]=j
            bar.data.materials.append(coral)
        return
    if e["player"] in {"ladder","rack"}:
        label("stream header",(0,y-.02,z+.36*h),"VIDEO SEGMENTS",.082,ice)
        for j,(title,count) in enumerate([("High",7),("Mid",5),("Low",3)]):
            v=.16-.228*j
            label("quality",(-.364*w,y-.02,z+v*h),title,.085,ice)
            for i in range(count):
                seg=rect("chunk",-.213+i*.10,v,.083,.134,teal,2,"adaptive_play_chunk")
                seg["lane"]=j
                seg["chunk"]=i
                seg.data.materials.append(gold)
                if e["player"]=="rack":
                    packet=rect("outgoing copy",-.213+i*.10,v,.083,.134,gold,3,"adaptive_play_send")
                    packet["lane"]=j
                    packet["chunk"]=i
        return
    rect("sunset",0,.178,.94,.43,sky)
    c("setting sun",(.25*w,y-.017,z+.26*h),.085*min(w,h),.005,gold,(math.pi/2,0,0))
    rect("water",0,-.117,.94,.17,sea,2)
    for j in range(6):
        rect("reflection",.25,-.055-j*.022,.16-.021*j,.007,gold,3)
    for j in range(10):
        rect("wave",-.41+j*.087,-.16+.037*math.sin(j*6.9),.052,.008,teal,3)
    for j in range(8):
        rect("sail",.007*j,.143-.022*j,.014*(j+1),.023,ice,4,"adaptive_play_boat")
    rect("hull",.03,-.047,.215,.043,coral,5,"adaptive_play_boat")
    rect("mast",-.014,.06,.009,.23,ink,5,"adaptive_play_boat")
    rect("duration",0,-.27,.86,.029,sea)
    rect("playhead",0,-.27,.86,.029,coral,2,"adaptive_play_progress")
    rotations=(math.pi/2,0,0)
    for j in range(10):
        dot=c("loading arc",(0,y-.066,z+.09*h),.019*min(w,h),.006,ice if j<7 else ink,rotations,"adaptive_play_dot")
        dot["angle"]=j*math.tau/10
    for title in sorted({"Playing"}|{s for t,s in e["play_track"]}):
        text=label("player status",(0,y-.022,z-.39*h),title,min(.094,w*.135),ice)
        text["entity_role"]="adaptive_play_label"
        text["status"]=title


def player_pose(o,e,frame):
    role=o["entity_role"]
    phase,t,age=playhead(e["play_track"],frame,e["play_fps"])
    w=.57 if e["player"]=="phone" else 1.33
    if role=="adaptive_play_dot":
        o.hide_render=phase!="Buffering"
        angle=o["angle"]-age*math.tau
        o.location.x+=min(.89,w)*.115*math.cos(angle)
        o.location.z+=min(.89,w)*.115*math.sin(angle)
    elif role=="adaptive_play_label":o.hide_render=phase!=o["status"]
    elif role=="adaptive_play_boat":o.location.x+=w*(-.31+.54*((t%10)/10))
    elif role=="adaptive_play_progress":
        q=.12+.84*((t%10)/10)
        o.scale.x*=q
        o.location.x-=.43*w*(1-q)
    elif role=="adaptive_play_rate":
        frame_sample=frame-(13-o["sample"])*max(1,round(e["play_fps"]*.14))
        weak=next((v for at,v in reversed(e["rate_track"]) if at<=frame_sample),False)
        fraction=(.32 if weak else .83)+.11*math.sin(frame_sample*.37)
        o.scale.z*=fraction
        o.location.z-=.57*.89*.5*(1-fraction)
        o.data.polygons.foreach_set("material_index",[int(weak)]*len(o.data.polygons))
    elif role=="adaptive_play_send":
        # Transmit a copy. The origin retains every quality for future viewers.
        send=next((at for at,key in reversed(e["server_track"]) if key=="send" and at<=frame),None)
        lane=next((v for at,v in reversed(e["quality_track"]) if send is not None and at<=send),None)
        if lane!=o["lane"]:
            o.hide_render=True
            return
        q=(frame-send-o["chunk"]*3)/(.56*e["play_fps"])
        if not 0<=q<1:
            o.hide_render=True
            return
        o.location.x+=.59*q
        o.location.y-=.21*q
        o.location.z+=.105*math.sin(q*math.pi)
        o.scale*=1-q*.78
    elif role=="adaptive_play_chunk":
        lane=next((v for at,v in reversed(e["quality_track"]) if frame>=at),None)
        active=lane==o["lane"]
        if e["player"]=="rack":
            stored=next((at for at,key in reversed(e["server_track"]) if key=="store" and at<=frame),None)
            if (stored is None and any(key=="store" for _,key in e["server_track"])) or (stored is not None and frame-stored<o["chunk"]*2+o["lane"]*3):
                o.hide_render=True
        o.data.polygons.foreach_set("material_index",[int(active)]*len(o.data.polygons))
        if active or lane is None:
            o.location.y-=.04*max(0,math.sin(frame/e["play_fps"]*5-o["chunk"]*.9))


def bind(plan,entities,fps):
    """Use a shared clock only for a multi-beat, single-operation sequence."""
    words={w for shot in plan for w,t in shot["words"]}
    playback=playback_track(plan,fps)
    timeline=[pair for shot in plan for pair in shot["words"]]
    quality=[]
    rate=[]
    server=[]
    for i,(word,t) in enumerate(timeline):
        if NEG.intersection(w for w,_ in timeline[max(0,i-2):i]):continue
        if word == "slow" and i+1 < len(timeline) and timeline[i+1][0] in {"network","connection","internet","bandwidth"}:
            rate.append([math.ceil(t*fps),True])
        if word in {"slows","drops","recovers","improves"}:
            rate.append([math.ceil(t*fps),word in {"slows","drops"}])
        if word in {"stores","sends","delivers","returns"} and any(
            w in {"segment","segments","chunk","chunks"} for w,_ in timeline[i+1:i+5]):
            server.append([math.ceil(t*fps),"store" if word=="stores" else "send"])
    for i,(word,t) in enumerate(timeline):
        if word not in {"lower","higher","low","high"}:continue
        if any(w in {"bitrate","quality","resolution"} for w,_ in timeline[i+1:i+4]):
            quality.append([math.ceil(t*fps),2 if word.startswith("low") else 0])
    for entity in entities.values():
        entity.pop("player",None)
        if playback and not (entity.get("display_track") or entity.get("handled_by")):
            name=entity["name"]
            if entity["kind"]=="phone" and any(set(w for w,t in shot["words"]) & {"loading","buffering","spinning","playback","video"} and entity.get("id") in shot.get("entity_ids",[]) for shot in plan):
                entity["player"]="phone"
            elif entity["kind"]=="server" and server:
                entity.update(player="rack",server_track=server)
            elif name in {"throughput","network","connection","bandwidth"} and entity["kind"] in {"semantic_queue","semantic_signal"} and words & {"throughput","bandwidth"} and (rate or words & {"measure","measures","measuring","monitors","samples","estimates"}):
                entity.update(player="meter",rate_track=rate)
            elif entity["kind"] in {"semantic_interface","semantic_media","semantic_record","database"}:
                if name in {"video","youtube","player","playback","video player","movie"}:
                    entity["player"]="monitor"
                elif name in {"adaptive bitrate","streaming","bitrate","bitrates","buffer","segments","requests"}:
                    entity["player"]="ladder"
            if entity.get("player"):
                entity.update(play_track=playback,play_fps=fps,quality_track=quality)
    for shot in plan:
        shot["player_views"]={k:entities[k]["player"] for k in shot.get("entity_ids",[]) if entities[k].get("player")}
        if not shot["player_views"]:shot.pop("player_views")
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
        if e.get("player") or e.get("packet_view") or e.get("display_track"):continue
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

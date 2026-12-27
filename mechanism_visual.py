"""Grounded, compositional technology diagrams. No generated executable code.

Entity types supply reusable geometry, not whole-topic templates. Relationships
are illustrated only from spoken cues; unspoken context is an association,
never an invented directional transaction or a claim about product internals.
"""
from functools import lru_cache
import math
import re

# Collaboration and access workflows share a visible participant roster and
# invitation/request card. Match complete phrases, not a brand or a topic ID.
# The same vocabulary is consumed independently by the narration evaluator.
MEMBERSHIP_BASE=(
    "invitation","invite","group invitation","group invite","team invitation","team invite",
    "workspace invitation","workspace invite","channel invitation","channel invite",
    "project invitation","collaboration invitation","calendar invitation","meeting invitation",
    "friend request","contact request","join request","membership request","access request",
    "group membership","team membership","workspace membership","channel membership",
    "project membership","group member","team member","workspace member","channel member",
    "member list","participant list","group roster","team roster",
)
MEMBERSHIP_TERMS=frozenset(MEMBERSHIP_BASE)|frozenset(
    term+"s" for term in MEMBERSHIP_BASE)

def membership_description(phrase):
    """A speech-derived, brand-neutral visual description, not a scored result."""
    if phrase not in MEMBERSHIP_TERMS:return None
    if set(phrase.split()) & {"invitation","invitations","invite","invites","request","requests"}:
        return "digital invitation or request card with participant profile avatars and response controls"
    return "digital membership roster with participant profile avatars"

# Roles span all catalog categories. The catalog's own feature vocabulary
# supplies additional open-ended concepts with a neutral information-card shape.
VOCAB={
 "device":("smart doorbell","video doorbell","doorbell","smart thermostat","thermostat","smartwatch","smart watch","fitness tracker","mobile device","mobile phone","mobile data","smartphone","phone","tablet","laptop","computer","client","device"),
 "interface":("app","application","software","dashboard","interface","menu","screen","browser","website","settings"),
 "media":("podcast","podcast app","podcast apps","episode","audio","playback","listening","listening experience","audio stream","video","stream","playlist","music","recording","speaker","microphone","headphones"),
 "state":("state transition","state transitions","state changes","state change","session state","transaction state","connection state","interrupted operation","operation state","recovery state","retry state","state","session","operation"),
 "sequence":("priority list","download queue","waiting list","list","sequence","ordering","priority","ranking","sort order","queue order","item","task","position"),
 "time":("download expiry","download expires","expiry","expiration","expires","timeout","time limit","deadline","timestamp","timer","clock","latency","duration","delay","retention period"),
 "transfer":("link negotiation","connection negotiation","network connectivity","public wi fi","reconnection","download","upload","downloaded file","file transfer","sync","synchronization","streaming","fetch","connection","internet connection","internet","network","offline","bandwidth","signal","wifi","wi fi"),
 "server":("wi fi access point","access point","dns resolver","dns server","local dns","dns","resolver","name server","server","cloud","host","worker","service","api","router","gateway","load balancer"),
 "record":("ip address","ip addresses","hostname","host name","host names","domain name","domain names","address","addresses","mapping","record","records","metadata","identifier","token","document","file","request","response","packet","message","data","content","result","information","entry","archive"),
 "storage":("database","read replica","replica","cache","redis","storage","memory","transaction log","index","queue","buffer","backup"),
 "processor":("processor","cpu","gpu","chip","microprocessor","circuit","controller","neural network","ai model","machine learning","inference","model","algorithm"),
 "security":("authentication","authorization","encryption","certificate","public key","private key","password","permission","firewall","identity","privacy","signature","verification","access control"),
 "energy":("battery","charging","charger","voltage","current","power supply","electricity","solar panel","motor","generator","thermal management","heat sink"),
 "mechanical":("vehicle","car","wheel","engine","gear","gearbox","brake","suspension","piston","bearing","robot","actuator","pump","turbine","sensor","camera","lens"),
 "health":("patient","doctor","hospital","heart rate","blood pressure","medical device","health monitor","wearable","oxygen","health record"),
 "payment":("bank","payment","transaction","upi","wallet","merchant","balance","refund","checkout","credit card","order","inventory"),
 "person":("user","customer","person","operator","engineer","driver","worker","people"),
}
RELATIONS={
 "map":"Mapping","maps":"Mapping","mapped":"Mapping","mapping":"Mapping",
 "resolve":"Resolution","resolves":"Resolution","resolved":"Resolution","resolution":"Resolution","lookup":"Lookup",
 "send":"Transfer","sends":"Transfer","sent":"Transfer","transfer":"Transfer","transfers":"Transfer",
 "return":"Response","returns":"Response","receive":"Response","receives":"Response",
 "connect":"Connection","connects":"Connection","route":"Routing","routes":"Routing","routing":"Routing",
 "record":"Record","records":"Record","store":"Storage","stores":"Storage","write":"Write","writes":"Write","read":"Read","reads":"Read",
 "compare":"Comparison","compares":"Comparison","verify":"Verification","verifies":"Verification","validate":"Validation","validates":"Validation",
 "encrypt":"Encryption","encrypts":"Encryption","decrypt":"Decryption","authenticates":"Authentication","authorize":"Authorization",
 "process":"Processing","processes":"Processing","calculate":"Compute","calculates":"Compute","compute":"Compute",
 "charge":"Charge","charges":"Charge","discharge":"Discharge","rotate":"Rotation","rotates":"Rotation","moves":"Motion",
 "measure":"Measurement","measures":"Measurement","detect":"Detection","detects":"Detection","scan":"Scan","scans":"Scan",
 "prevent":"Prevention","prevents":"Prevention","block":"Block","blocks":"Block","retry":"Retry","retries":"Retry",
 "sync":"Synchronization","synchronize":"Synchronization","synchronizes":"Synchronization","update":"Update","updates":"Update",
 "download":"Download","downloads":"Download","downloaded":"Download","fetch":"Download","fetches":"Download",
 "upload":"Upload","uploads":"Upload","expire":"Expiry","expires":"Expiry","expired":"Expiry",
 "sort":"Ordering","sorts":"Ordering","reorder":"Ordering","reorders":"Ordering","prioritize":"Ordering","prioritizes":"Ordering",
 "play":"Playback","plays":"Playback","playing":"Playback","pause":"Pause","pauses":"Pause","stop":"Pause","stops":"Pause","stopping":"Pause",
 "interrupt":"Pause","interrupted":"Pause","resume":"Playback","resumes":"Playback","disconnect":"Disconnection","disconnects":"Disconnection",
}
TRANSFER={"Transfer","Response","Routing","Connection"}
GENERIC={"data","device","app","application","user","service","person","record","records","request","response","message","address","content","item","information","result"}
PHYSICAL={"mechanical","energy","health","processor"}
NEGATION={"not","never","without","no","cannot","doesn","don"}

def norm(text):
    return " ".join(re.findall(r"[a-z0-9]+",str(text).casefold()))

@lru_cache(maxsize=1)
def terms():
    from catalog_index import blocks
    table={norm(v):k for k,vs in VOCAB.items() for v in vs}
    table.update({term:"interface" for term in MEMBERSHIP_TERMS})
    # Only catalog feature phrases, not arbitrary stopwords or model output.
    for _,_,products,features,_ in blocks():
        for v in (*products,*features):
            key=norm(v)
            if key and len(key.split())<=5:
                table.setdefault(key,"concept")
    # Recognize singular/plural product and feature vocabulary without fuzzy
    # guessing new entities. Exact entries always win.
    for key,role in list(table.items()):
        head=key.rsplit(" ",1)[-1]
        if head.endswith("s") and head not in {"lens","dns","ios","windows","news","access","status","series","analysis","graphics","wireless"} and not head.endswith(("ss","us","is")) and len(head)>3:
            table.setdefault(key[:-1],role)
        elif head.isalpha() and not head.endswith("s"):
            table.setdefault(key+"s",role)
    return table

def mentions(words):
    tokens=[norm(w) for w,_ in words]
    table=terms(); found=[];i=0
    while i<len(tokens):
        hit=None
        for n in range(min(5,len(tokens)-i),0,-1):
            phrase=" ".join(tokens[i:i+n])
            if phrase in table:
                hit=(n,phrase,table[phrase]);break
        if not hit:
            i+=1;continue
        n,phrase,role=hit
        # Singular canonical identity for common variants.
        label={"ip addresses":"ip address","host names":"host name","hostname":"host name",
               "domain names":"domain name","records":"record","addresses":"address",
               "local dns":"dns resolver","dns":"dns resolver","dns server":"dns resolver","wi fi access point":"access point","download expires":"download expiry","expires":"expiry"}.get(phrase,phrase)
        # Resolve grammatical forms to the known singular identity. "Order"
        # means a sequence rather than a purchase in sort/queue contexts.
        if label.rsplit(" ",1)[-1] not in {"lens","dns","ios","windows","news","access","status","series","analysis","graphics","wireless"} and label.endswith("s") and label[:-1] in table and table[label[:-1]]==role:
            label=label[:-1]
        if label=="order" and any(w in {"sort","sorts","reorder","reorders","priority","list","queue","prioritize","downloads","download"} for w in tokens):
            role="sequence"
        found.append(dict(id=label,role=role,at=float(words[i][1]),index=i,evidence=phrase))
        i+=n
    return found

def build(event,neighbors=(),*,attempt=0):
    words=event.get("spoken",[])
    if not words:return None
    own=mentions(words)
    earlier=[m for e in neighbors if e["start"]<event["start"] for m in mentions(e.get("spoken",[]))]
    later=[m for e in neighbors if e["start"]>event["start"] for m in mentions(e.get("spoken",[]))]
    # Every shot should contain its local concrete nouns, plus the closest
    # specific context for pronouns and generic terms, rather than a lone app.
    def priority(m):return (m["id"] not in GENERIC,m["role"] not in {"device","person","interface"},len(m["evidence"].split()))
    chosen={}
    local=sorted(own,key=priority,reverse=True)
    concrete_local=[m for m in local if m["id"] not in GENERIC]
    contextual=sorted(earlier[-20:]+later[:12],key=lambda m:(m["id"] not in GENERIC,priority(m),-abs(m["at"]-event["start"])),reverse=True)
    # At least one specific local entity when available; enrich weak scenes
    # from nearby actual narration. Keep four nodes on every attempt.
    for m in concrete_local+local[:2]+contextual+local:
        if m["id"] not in chosen and len(chosen)<4:
            chosen[m["id"]]=m
    # Local generic subject is still relevant, but don't crowd out the mechanism.
    if local and not any(m["id"] in chosen for m in local):
        if len(chosen)>=4:chosen.pop(next(reversed(chosen)))
        chosen[local[0]["id"]]=local[0]
    if not chosen:return None
    if not own and not earlier and not event.get("editorial"):return None
    nodes=sorted(chosen.values(),key=lambda x:(x["at"],x["id"]))
    own_ids={m["id"] for m in own}
    # Only render an animated flow for an actual non-negated uttered verb
    # and two grounded nouns on opposite sides. Otherwise show an association.
    actions=[]
    for i,(word,at) in enumerate(words):
        phrase=RELATIONS.get(norm(word))
        # Resume/interrupt in an operational context is not media playback.
        # Keep the shared sound-cue vocabulary unchanged; this is visual intent.
        if norm(word) in {"resume","resumes","interrupt","interrupted"} and not any(m["role"]=="media" for m in own+earlier+later):
            phrase="Resume" if norm(word) in {"resume","resumes"} else "Interruption"
        # A multiword noun such as download expiry or priority list is not
        # itself a transfer. Only explicit verbs drive movement.
        if any(m["index"]==i and len(m["evidence"].split())>1 and m["evidence"]!="download expires" for m in own):continue
        if norm(word)=="download" and i+1<len(words) and norm(words[i+1][0]) in {"expires","expiry","expiration","setting","queue"}:continue
        if not phrase or set(norm(w) for w,_ in words[max(0,i-3):i])&NEGATION:continue
        before=[m for m in own if m["index"]<i and m["id"] in chosen]
        after=[m for m in own if m["index"]>i and m["id"] in chosen]
        a=before[-1]["id"] if before else None
        b=next((m["id"] for m in after if m["id"]!=a),None)
        if phrase in {"Mapping","Resolution","Comparison"}:
            pair=list(dict.fromkeys(m["id"] for m in after))
            if len(pair)>=2:a,b=pair[:2]
        target=b or a or next((m["id"] for m in local if m["id"] in chosen),nodes[0]["id"])
        matching_roles={"Expiry":{"time"},"Ordering":{"sequence"},"Pause":{"media"},"Playback":{"media"},"Download":{"transfer","media","record"},"Upload":{"transfer","record"},"Disconnection":{"transfer"},"Resume":{"state"},"Interruption":{"state"}}
        desired=matching_roles.get(phrase)
        if desired:
            targets=[m for m in local if m["id"] in chosen and m["role"] in desired]
            if targets:target=targets[0]["id"]
        actions.append(dict(at=float(at),label=phrase,source=a,target=target,
                            directed=bool(a and b and phrase in TRANSFER)))
    focus=[dict(at=m["at"],id=m["id"]) for m in own if m["id"] in chosen]
    return dict(version=1,nodes=[dict(id=n["id"],role=n["role"],evidence=n["evidence"]) for n in nodes],
                focus=focus,actions=actions,local_ids=sorted(own_ids & chosen.keys()),variant=attempt)

def select(events,topic):
    """Prefer mechanisms to generic product shots for abstract, relational beats."""
    # Keep a bounded native hero-shot allowance in addition to existing
    # interaction shots. Never substitute a generic phone for an abstract topic.
    hero_budget=3
    for i,event in enumerate(events):
        if not event.get("spoken"):continue
        neighbors=events[max(0,i-2):i]+events[i+1:i+3]
        visual=build(event,neighbors)
        if event.get("editorial") and (not visual or not any(n["id"] not in GENERIC for n in visual["nodes"])):
            visual=build(event,events[max(0,i-6):i]+events[i+1:i+5])
        if not visual:continue
        nodes=visual["nodes"]; own=set(visual["local_ids"])
        roles={n["role"] for n in nodes if n["id"] in own}
        specific={n["id"] for n in nodes if n["id"] not in GENERIC and n["role"] not in {"device","person"}}
        abstract=bool(specific and (roles-{"device","person"} or len(nodes)>=3))
        # Preserve physical/native interactions, verified source assets and
        # already-specific architecture topologies; replace generic story cards
        # and repeated phone prop when a technical mechanism is present.
        generic=event.get("shot")=="architecture" and event.get("topology")=="story" or (
            event.get("shot")=="real_world" and event.get("prop") in {"phone","handset","media:server","media:phone","media:smartphone"})
        # A broad product/subject label (media:...) can otherwise force a phone
        # or router into connective narration about a process. Treat weak
        # local clauses and abstract state/negotiation beats as generic, but
        # retain physically anchored native scenes and genuine interactions.
        if event.get("editorial") and event.get("shot")=="real_world" and str(event.get("prop","")).startswith("media:"):
            physical_anchor=any(n["id"] in own and n["role"] in PHYSICAL|{"server"} for n in nodes)
            weak=not own or own<=GENERIC
            negotiated_record=roles&{"transfer"} and own&{"request","response"} and any(n["id"] in own and n["role"]=="transfer" and len(n["id"].split())>1 for n in nodes)
            abstract_feature=bool((roles&{"state","concept"} or negotiated_record) and not physical_anchor and not roles&PHYSICAL)
            generic=generic or bool(specific and (weak or abstract_feature))
        if event.get("editorial") and generic:
            from entity_world import mentions as native_mentions
            from narration_actions import build as native_actions
            kinds={kind for _,kind in native_mentions(" ".join(w for w,_ in event["spoken"]))}
            transfers=[a for a in native_actions(event["spoken"]) if a["kind"] in {"send","confirm"}]
            demonstration=(bool(kinds&{"phone","laptop","tablet","person"}) and bool(kinds&{"resolver","router","server","database","cache","model"}) and
                           bool(set(w for w,_ in event["spoken"])&{"uses","use","establishes","implements","connects","sends","receives","checks","accesses"}))
            interaction=transfers and len(kinds)>=2 and kinds&{"server","resolver","router","database","cache","replica","queue","model"} and any(a["directed"] for a in visual["actions"])
            relation=bool(kinds&{"address","hostname","resolver","database","cache","replica","server","lock"}) and len(kinds)>=2 and any(a["kind"]=="compare" for a in native_actions(event["spoken"])) and any(a["label"] in {"Mapping","Resolution","Comparison","Verification"} for a in visual["actions"])
            if demonstration or interaction or relation:
                # Stage genuine packet motion between named native assets
                # rather than routing all technical narration to diagram cards.
                prop="network" if kinds&{"resolver","router","address","hostname"} else "storage" if kinds&{"database","cache","replica"} and "server" not in kinds else "rack"
                event.update(shot="real_world",prop=prop,editorial_native=True,topology=None)
                for k in ("device","props","active_prop","focus","cuts","context_plan","storyboard_actions"):
                    event.pop(k,None)
                continue
        if hero_budget and event.get("editorial") and generic:
            concrete={"phone":"handset","smartphone":"handset","mobile phone":"handset",
                      "laptop":"notebook","tablet":"tablet","processor":"silicon","cpu":"silicon",
                      "gpu":"silicon","chip":"silicon","microprocessor":"silicon",
                      "camera":"optics","lens":"optics","smart glasses":"wearable"}
            actual=[m for m in mentions(event["spoken"]) if m["id"] in concrete]
            motion=any(a["label"] in {"Motion","Scan","Measurement","Compute","Rotation"} for a in visual["actions"])
            # Show a literal subject when the clause is genuinely physical.
            # The preflight still evaluates the selected scene against speech.
            if len(actual)==1 and roles<={"device","processor","mechanical","person"} and (motion or event["start"]<3):
                m=actual[0]
                event.update(shot="real_world",prop=concrete[m["id"]],editorial_native=True,topology=None,
                             cinematic_hero=True)
                for k in ("device","props","active_prop","focus","cuts","context_plan","storyboard_actions"):
                    event.pop(k,None)
                hero_budget-=1
                continue
        # A generic device shot is not a picture of software state, media,
        # expiry, sequencing or connectivity. Route these to explicit visuals.
        if event.get("editorial") and generic and roles&{"interface","media","sequence","time","transfer","state"} and specific:
            apply(event,visual)
        elif event.get("editorial") and event["shot"]=="architecture" and event.get("topology")=="story":
            # Generic chapter blocks never communicate real mechanisms. A
            # grounded hero object is preferable even for a one-entity beat.
            apply(event,visual)
        elif generic and abstract and len(nodes)>=2 and not (roles and roles<=PHYSICAL):
            apply(event,visual)
        elif event.get("editorial") and generic and str(event.get("prop","")).startswith("media:") and specific and (not own or own<=GENERIC):
            apply(event,visual)
        elif event.get("editorial") and generic and event.get("prop") in {"media:server","media:phone","media:smartphone","phone","handset"}:
            # Never linger on an unrelated generic prop during connective
            # narration: carry forward actual earlier speech concepts.
            spoken_ids={n["id"] for n in mentions(event["spoken"])}
            direct_device=bool(spoken_ids&{"mobile device","phone","smartphone","mobile phone"})
            if not direct_device or event.get("prop")=="media:server":
                apply(event,visual)

def apply(event,visual):
    event.update(shot="architecture",topology="mechanism",mechanism=visual)
    for k in ("device","props","active_prop","focus","cuts","context_plan","storyboard_actions","editorial_native","prop"):
        event.pop(k,None)

def evidence(event):
    visual=event.get("mechanism")
    if not visual:return []
    return [n["id"] for n in visual["nodes"]]

@lru_cache(maxsize=48)
def _font(n):
    from PIL import ImageFont
    return ImageFont.truetype("DejaVuSans-Bold.ttf",n)

@lru_cache(maxsize=16)
def _stage(theme):
    """Soft directional studio gradient, subtle textured floor and light falloff."""
    from PIL import Image
    import numpy as np
    from visual_theme import PALETTES,accent
    bg,base,metal,glass=PALETTES[theme]
    y,x=np.ogrid[:960,:540]
    glow=np.exp(-((x-170)/400)**2-((y-265)/440)**2)
    low=np.exp(-((x-430)/300)**2-((y-770)/280)**2)
    vignette=np.clip(1-((x-270)/490)**2-((y-450)/800)**2,.25,1)
    # Neutral base avoids washed-out pastel palettes while preserving hue.
    pixels=np.stack([np.clip((8+bg[i]*60+glow*(23+base[i]*48)+low*accent(theme)[i]*11)*vignette,0,255)
                     for i in range(3)],axis=-1)
    return Image.fromarray(pixels.astype("uint8"),"RGB")

def render(event,t,size=(540,960)):
    """Actual time-dependent perspective/isometric objects and labeled relationships."""
    from PIL import Image,ImageDraw,ImageFont
    from visual_theme import PALETTES,accent
    theme=event.get("theme") or "midnight teal"
    bg,base,metal,glass=PALETTES[theme]
    def rgb(c,scale=1):return tuple(max(0,min(255,round(v*255*scale))) for v in c)
    ac=rgb(accent(theme)); body=rgb(base); rim=rgb(metal)
    im=_stage(theme).copy();d=ImageDraw.Draw(im)
    def font(n):return _font(n)
    def text(x,y,s,n=20,col=(241,247,252)):
        d.text((x,y),s,font=font(n),fill=col,anchor="mm")
    # Restrained floor lines below the mechanism rather than a full-screen grid.
    for j in range(6):
        y=565+int(j*j*6)
        d.line((32,y,508,y),fill=rgb(base,.37),width=1)
    for j in range(-4,5):
        d.line((270+j*22,565,270+j*68,810),fill=rgb(base,.32),width=1)
    vis=event["mechanism"]; nodes=vis["nodes"]; num=len(nodes)
    elapsed=t-event["start"]; u=max(0,min(1,elapsed/max(.001,event["end"]-event["start"])))
    shift=round(6*math.sin(t*.8))
    # Distinct visual compositions on successive attempts; consistent stable identity within each scene.
    slots=[(270,410)] if num==1 else [(270,282),(270,555)] if num==2 else (
        [(145,270),(395,270),(270,505)] if num==3 else [(145,270),(395,270),(145,505),(395,505)])
    if vis["variant"]==1 and num>=3:slots=[(540-x,y) for x,y in slots]
    if vis["variant"]==2 and num>=3:slots=slots[1:]+slots[:1]
    if vis["variant"]==2 and num==2:slots=[(145,420),(395,420)]
    if vis["variant"]==3 and num>=2:slots=[(x, y-25 if i%2==0 else y+12) for i,(x,y) in enumerate(reversed(slots))]
    latest=next((x for x in reversed(vis["focus"]) if x["at"]<=t),None)
    act=next((a for a in reversed(vis["actions"]) if a["at"]<=t<=a["at"]+1.3),None)
    if event.get("editorial"):
        # Composition changes follow actual spoken focus. Preserve anchors
        # and all relationship endpoints, with a restrained word-triggered push.
        current=act["target"] if act else latest["id"] if latest else None
        trigger=act["at"] if act else latest["at"] if latest else event["start"]
        pulse=math.sin(math.pi*min(1,max(0,(t-trigger)/.66)))
        if num==1:slots=[(270,410)] if vis["variant"]!=2 else [(270,375)]
        elif num==2:
            # Layout is stable throughout the shot; never teleport a pair on a verb.
            linked=any(a["source"] and a["source"]!=a["target"] for a in vis["actions"])
            if vis["variant"]==2:slots=[(145,390),(395,390)]
            elif vis["variant"]==3:slots=[(395,390),(145,390)] if linked else [(270,510),(270,270)]
            else:slots=[(145,395),(395,395)] if linked else [(270,270),(270,510)]
        elif num>=3 and int(event["start"]*10)%2:slots=[(540-x,y) for x,y in slots]
        slots=[(round(x+(270-x)*.035*pulse),round(y-5*pulse)) if n["id"]==current else (x,y)
               for n,(x,y) in zip(nodes,slots)]
    pos={n["id"]:(x+shift,y) for n,(x,y) in zip(nodes,slots)}
    def block(x,y,w,h,depth,c):
        x0,x1=x-w//2,x+w//2;y0,y1=y-h//2,y+h//2
        # Three independently shaded surfaces, bevel and specular edge.
        top=tuple(min(255,int(v*.62+m*.62+24)) for v,m in zip(c,rim))
        right=tuple(int(v*.44+m*.20) for v,m in zip(c,rim))
        d.polygon([(x0,y0),(x0+depth,y0-depth),(x1+depth,y0-depth),(x1,y0)],fill=top)
        d.polygon([(x1,y0),(x1+depth,y0-depth),(x1+depth,y1-depth),(x1,y1)],fill=right)
        d.rounded_rectangle((x0,y0,x1,y1),radius=7,fill=c,outline=rim,width=2)
        # Gradient on face follows a notional large key light; avoid clipping corners.
        for yy in range(y0+7,y1-6):
            f=.96+.19*(1-(yy-y0)/max(1,h))
            col=tuple(max(0,min(255,round(v*f+9*(1-(yy-y0)/max(1,h))))) for v in c)
            d.line((x0+3,yy,x1-3,yy),fill=col,width=1)
        d.line((x0+8,y0+2,x1-7,y0+2),fill=top,width=2)
        d.line((x1+depth-1,y0-depth+4,x1+depth-1,y1-depth-3),fill=tuple(min(255,v+25) for v in right),width=1)
    # Connect associations without inventing a directional path. Animated packets
    # are only triggered by the exact spoken directional action.
    if not event.get("editorial"):
        for a,b in zip(nodes,nodes[1:]):
            x,y=pos[a["id"]];xx,yy=pos[b["id"]]
            d.line((x,y,xx,yy),fill=rim,width=4)
    from motion_graphics import draw as draw_relationships
    draw_relationships(d,vis["actions"],pos,t,ac)
    for n in nodes:
        x,y=pos[n["id"]];role=n["role"]
        active=bool(latest and latest["id"]==n["id"] or act and act["target"]==n["id"])
        c=tuple(round(a*.34+b*.66) for a,b in zip(ac,body)) if active else body
        if active and event.get("editorial"):
            # Lit stage and a growing ring, not a caption-only change.
            age=max(0,t-(act["at"] if act else latest["at"] if latest else t))
            radius=75+round(14*min(1,age/.33))
            for rr in range(radius+18,radius,-4):
                d.ellipse((x-rr,y-rr//2,x+rr,y+rr//2),outline=rgb(accent(theme),.15+.27*(radius+18-rr)/18),width=3)
            d.ellipse((x-radius,y-radius//2,x+radius,y+radius//2),outline=ac,width=3)
        for rr in range(94,43,-10):
            d.ellipse((x-rr,y+70-rr*.10,x+rr,y+70+rr*.10),fill=tuple(int(v*(.36+.004*rr)) for v in im.getpixel((max(0,min(539,x)),min(959,y+70)))))
        if role=="device":
            block(x,y,74,138,10,c);d.rounded_rectangle((x-28,y-57,x+28,y+57),8,fill=(14,28,39),outline=rim)
            for j in range(3):d.rounded_rectangle((x-21,y-33+j*27,x+21,y-20+j*27),3,fill=ac if active and j==0 else rim)
        elif role in {"interface","media","sequence","time","transfer","state"}:
            # Larger, legible mechanism primitives are not empty phone replicas.
            from semantic_glyphs import draw_glyph
            # Keep a completed process state visible past the short action
            # accent, rather than returning to the interrupted icon.
            state_action=next((a for a in reversed(vis["actions"]) if a["at"]<=t and a["target"]==n["id"] and a["label"] in {"Resume","Interruption"}),None) if role=="state" else None
            draw_glyph(d,role,n["id"],x,y,c,rim,ac,active,state_action or act,t,font)
        elif role=="server" and n["id"] in {"router","gateway","access point"}:
            block(x,y+14,127,47,14,c)
            for dx in (-46,46):
                d.line((x+dx,y-12,x+dx*1.18,y-67),fill=rim,width=6)
                d.ellipse((x+dx*1.18-3,y-70,x+dx*1.18+3,y-64),fill=rim)
            for j in range(5):d.rounded_rectangle((x-47+j*19,y+9,x-36+j*19,y+19),2,fill=(14,23,32),outline=ac if active else rim)
        elif role in {"server","storage"}:
            for j in range(3):
                yy=y-40+j*40
                if role=="storage":
                    d.ellipse((x-56,yy-20,x+56,yy+24),fill=c,outline=rim,width=3)
                else:
                    block(x,yy,112,32,12,c);d.line((x-40,yy,x+20,yy),fill=(25,35,45),width=5)
                    d.ellipse((x+37,yy-5,x+47,yy+5),fill=ac)
        elif role in {"processor","energy","mechanical","health"}:
            block(x,y,116,94,14,c)
            if role=="processor":
                d.rectangle((x-28,y-28,x+28,y+28),fill=rgb(glass),outline=rim,width=4)
                for k in range(-2,3):
                    d.line((x+k*18,y-44,x+k*18,y-30),fill=ac,width=4)
                    d.line((x+k*18,y+30,x+k*18,y+44),fill=ac,width=4)
                    d.line((x-47,y+k*15,x-30,y+k*15),fill=rim,width=4)
                    d.line((x+30,y+k*15,x+47,y+k*15),fill=rim,width=4)
            elif role=="mechanical":
                r=32;ang=t*2.1 if act else 0
                d.ellipse((x-r,y-r,x+r,y+r),fill=rgb(glass),outline=ac,width=5)
                for j in range(8):
                    a=ang+j*math.tau/8
                    d.line((x+r*.54*math.cos(a),y+r*.54*math.sin(a),x+r*math.cos(a),y+r*math.sin(a)),fill=rim,width=5)
            elif role=="energy":
                d.rounded_rectangle((x-48,y-28,x+48,y+28),6,outline=ac,width=3)
                d.rounded_rectangle((x+48,y-10,x+55,y+10),2,fill=rim)
                for j in range(4):d.rectangle((x-40+j*22,y-21,x-24+j*22,y+21),fill=ac if j<=round(3*u) and act else rim)
            else:
                d.line([(x-49,y),(x-23,y),(x-12,y-24),(x+4,y+26),(x+15,y),(x+49,y)],fill=ac,width=5,joint="curve")
        elif role=="person":
            d.ellipse((x-25,y-68,x+25,y-18),fill=rim,outline=ac,width=2)
            block(x,y+23,81,78,10,c)
        elif role=="security":
            d.arc((x-35,y-64,x+35,y+7),180,360,fill=rim,width=10)
            block(x,y+18,100,78,12,c);d.ellipse((x-7,y+6,x+7,y+20),fill=(25,35,45))
        elif role=="record":
            # Named record visibly resembles a record, rather than a blank phone.
            if n["id"] in {"file","document","record","metadata","message"}:
                block(x+7,y-8,132,98,8,rim)
            block(x,y,132,98,10,c)
            d.rounded_rectangle((x-55,y-39,x+55,y+37),5,fill=(13,27,39),outline=rim)
            name=n["id"].upper()
            fs=14
            while fs>8 and d.textlength(name,font=font(fs))>100:fs-=1
            text(x,y-19,name,fs)
            for j in range(2):
                d.line((x-42,y+4+j*17,x+42-j*13,y+4+j*17),fill=ac if active else rim,width=4)
        else:
            block(x,y,125,92,12,c)
            for j in range(3):d.rounded_rectangle((x-48,y-27+j*24,x+44-j*8,y-15+j*24),4,fill=rim if j else ac)
        label=n["id"].upper()
        width=min(226,max(100,round(d.textlength(label,font=font(16)))+20))
        d.rounded_rectangle((x-width/2,y+90,x+width/2,y+119),7,fill=(8,16,25),outline=ac if active else rim,width=2)
        # Split unusually long catalog terms rather than clipping them.
        fs=18
        while fs>10 and d.textlength(label,font=font(fs))>width-12:fs-=1
        text(x,y+104,label,fs)
    label=act["label"].upper() if act else latest["id"].upper() if event.get("editorial") and latest else nodes[0]["id"].upper() if event.get("editorial") else "RELATED CONCEPTS"
    # Single legible headline; action/subject changes on its own speech timestamp.
    fs=26
    while fs>12 and d.textlength(label,font=font(fs))>440:fs-=1
    d.rounded_rectangle((38,100,502,151),12,fill=(16,22,31),outline=rgb(base,.9),width=1)
    d.rounded_rectangle((46,111,51,140),2,fill=ac)
    text(274,126,label,fs,(242,247,252))
    d.rounded_rectangle((38,742,502,747),2,fill=rgb(base,.75))
    if u>0:d.rounded_rectangle((38,742,38+464*u,747),2,fill=ac)
    # All captions/branding are applied by the master, not baked into geometry.
    return im if size==im.size else im.resize(size,Image.Resampling.LANCZOS)

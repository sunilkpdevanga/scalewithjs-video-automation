"""Cut-local network demonstrations. No generated code or external media."""
import math

LAYOUTS = ("workstation", "rack", "inspection", "comparison")


def direction(events, index, fps=24):
    event = events[index]
    items = event.get("adaptive_entities", [])
    words = [(w.casefold(), t) for w, t in event.get("spoken", [])]
    local = {w for w, _ in words}
    # A split clause can still carry the image from the preceding sentence.
    # Stage the operation at the spoken verb, keeping the persistent ID intact.
    if (items and not local & {"never","not","cannot","blocked","failed","without"}
            and not any(r.get("packet_view") for r in items)):
        storage = {"http","caching"} <= local and bool(local & {"stores","saves"})
        request = {"browser","request","server"} <= local and bool(local & {"sends","send"})
        primary = next((r for r in items if r.get("id")==event.get("native_primary")), {})
        # A destination can land just across the editorial cut.
        following = events[index+1] if index+1 < len(events) else {}
        tail = [w for w,_ in words]
        if (tail[-3:]==["request","to","the"] and "app" in local
                and primary.get("kind") in {"semantic_interface","semantic_record"}
                and following.get("continuity_id")==event.get("continuity_id")
                and [w.lower() for w,_ in following.get("spoken",[])[:1]]==["server"]):
            cue=next((t for w,t in words if w in {"send","sends"} and tail.index("app")<tail.index(w)<len(tail)-3),None)
            if cue is not None:
                return dict(layout=event.get("transfer_layout",LAYOUTS[0]),
                            onset=math.ceil(cue*fps),reuse=False,outbound=True,store=False,app=True)
        if ({"cached","fresh"} <= local and local & {"response","responses"}
                and local & {"reduce","reduces","avoid","avoids"}
                and primary.get("kind") in {"semantic_record","cache"}):
            onset = next(t for w,t in words if w in {"reduce","reduces","avoid","avoids"})
            return dict(layout=event.get("transfer_layout",LAYOUTS[0]),
                        onset=math.ceil(onset*fps),reuse=True,outbound=False,store=False)
        if ((storage and primary.get("kind") in {"cache","semantic_record","semantic_layer","semantic_interface"})
                or (request and primary.get("kind")=="semantic_interface")):
            onset = next(t for w,t in words if w in ({"stores","saves"} if storage else {"sends","send"}))
            return dict(layout=event.get("transfer_layout",LAYOUTS[0]),
                        onset=math.ceil(onset*fps),reuse=False,outbound=request,store=storage)
    if len(items) != 1 or items[0]["kind"] not in {
            "semantic_signal", "semantic_graph", "semantic_record", "semantic_layer"}:
        return None
    if items[0].get("packet_view") == "isolation":
        return None
    scope = event.get("continuity_id")
    context = [w.casefold() for e in events[max(0,index-2):index+1]
               if e.get("continuity_id") == scope for w, _ in e.get("spoken", [])]
    if set(context) & {"wifi","wireless","antenna","bluetooth","buffering","bitrate"}:
        return None
    if not local & {"network","transfers","transfer","packets","packet","download","upload"}:
        return None
    actions = {"transfers","transfer","download","downloads","upload","uploads",
               "sends","sent","receives","received","fetches","returns","travels"}
    cue = next(((w,t) for w,t in words if w in actions), None)
    if not cue or set(context[-5:]) & {"never","not","cannot","blocked","failed"}:
        return None
    cached = bool(set(context) & {"cached","caching","cache"})
    reuse = cached and bool(set(context) & {"reduce","reduces","avoid","avoids","reuse","fresh"})
    if not reuse and not (local & {"network","packet","packets"} or
                          set(context) & {"server","client","browser","file","files"}):
        return None
    return dict(layout=event.get("transfer_layout",LAYOUTS[0]),
                onset=math.ceil(cue[1]*fps),reuse=reuse,
                outbound=cue[0] in {"upload","uploads"} or "request" in local)


def build(view, b, label, paint):
    """Physical endpoints, local storage and a moving response on a bus."""
    dark=paint("Anodized graphite",(.026,.052,.088),.26,.58)
    edge=paint("Machined silver",(.36,.47,.59),.28,.75)
    cyan=paint("Optical link",(.02,.75,.85),.23)
    gold=paint("Response payload",(1,.46,.04),.3)
    white=paint("Porcelain",(.89,.95,1),.4)
    layout=view["layout"]
    def part(name,loc,size,mat,r=.01):
        o=b(name,loc,size,mat,r)
        o["transfer_layout"]=layout
        o["transfer_first"]=view["first"]
        return o
    def title(text,x,z,size=.074):
        o=label("legend",(x,-.186,z),text,size,white)
        o["transfer_layout"]=layout
        o["transfer_first"]=view["first"]
    part("base",(0,0,.067),(1.47,.63,.13),dark,.04)
    part("edge",(0,-.316,.076),(1.29,.012,.022),cyan)
    rack=layout=="rack"
    close=layout=="inspection"
    comparison=layout=="comparison"
    reuse=view["reuse"]
    storage=view.get("store",False)
    x=-.44 if not close else -.32
    part("stand",(x,0,.34),(.1,.1,.42),edge)
    part("browser",(x,0,.74),(.55 if not close else .75,.25,.52),dark,.04)
    part("browser glass",(x,-.133,.74),(.48 if not close else .68,.02,.43),edge)
    part("tab",(x,-.151,.90),(.42,.013,.057),white)
    for i in range(3):
        part("browser control",(x-.17+i*.05,-.164,.90),(.027,.012,.027),dark)
    title("APP" if view.get("app") else "HTTP" if storage else "BROWSER" if reuse or view["outbound"] else "CLIENT",x,.788)
    if storage or reuse or view["outbound"]:
        part("network panel",(0,.21,1.24),(1.4,.06,.24),dark,.025)
        heading="APP REQUEST" if view.get("app") else "HTTP CACHE" if storage else "LOCAL REUSE" if reuse else "WEB REQUEST"
        title(heading,0,1.24,.128)
    part("response",(x,-.16,.641),(.37,.025,.126),cyan)["arrival"]=True
    for i in range(2 if rack else 1):
        sx=.48+i*.22 if rack else .52
        width=.19 if rack else .32
        part("origin rack",(sx,0,.63),(width,.31,1.0),dark,.024)
        for j in range(7):
            z=.23+j*.103
            part("drive",(sx,-.16,z),(width-.035,.02,.073),edge)
            part("status",(sx-.05,-.174,z),(.029,.008,.02),cyan)
        if not rack:title("SERVER",sx,1.015,.059)
    if reuse or storage:
        part("local storage",(-.23,0,.28),(.44,.34,.21),dark,.028)
        title("CACHE",-.23,.29,.092)
        if storage:
            part("cached copy",(-.23,-.17,.185),(.36,.02,.035),gold)["arrival"]=True
    for i in range(3 if comparison else 1):
        z=.48+i*.124
        part("network link",(.165,-.09,z),(.62,.045,.029),edge if reuse else cyan)
        if comparison:
            part("payload lane",(.155,-.125,z),(.27,.035,.054),edge if reuse else gold)
    if close:
        for i in range(5):
            part("memory chip",(-.55+.108*i,-.2,.214),(.085,.08,.09),cyan)
    if rack:
        for i in range(3):
            part("uplink",(.13,-.11,.68+.092*i),(.28,.03,.038),edge)
    for i in range(3):
        part("packet",(0,-.215,.49),(.079,.08,.064),gold,.012)["packet_index"]=i


def pose(o, view, frame, start, stop):
    o.hide_render = not view or o["transfer_first"]!=start or o["transfer_layout"] != view["layout"]
    if o.hide_render:return
    onset = max(start,view["onset"])
    t = (frame-onset)/max(1,min(20,stop-1-onset))
    if "arrival" in o:
        o.hide_render = t < .66 if not view["outbound"] else t >= .66
    if "packet_index" in o:
        u = min(1,max(0,t*1.45-o["packet_index"]*.21))
        o.hide_render = t < 0 or u >= 1
        if view.get("store"):
            o.location.x += .35-.58*u
            o.location.z -= .11*u
        elif view["reuse"]:
            o.location.x -= .23+.2*u
            o.location.z += -.11+.22*u
        else:
            o.location.x += (.35-.53*(1-u if view["outbound"] else u))


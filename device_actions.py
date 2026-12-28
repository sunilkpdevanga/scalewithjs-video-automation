"""Resolve input, in-flight work and visible feedback, including across cue splits."""
import math

# Each verb must have a compatible target. A bare 'like', 'save' or 'send'
# is not enough to switch a shot. Preserve the current device across pronouns.
TARGETS = {
    "chat": {"message","messages","whatsapp","chat","ticks","tick","texting"},
    "transfer": {"download","downloads","upload","uploads","downloading","uploading","file","bytes"},
    "checkout": {"payment","payments","checkout","charge","purchase","transaction"},
    "account": {"login","password","passkey","username","authentication"},
    "form": {"form","profile","save","submit","saving"},
}
START = {"tap","taps","tapped","click","clicks","press","presses","submit","submits",
         "pay","sends","send","uploads","downloads","start","starts","upload","download",
         "type","types","enter","enters","save","log","sign","try","retry","retries"}
FAIL = {"failed","fails","rejected","declines","declined","error","invalid","blocked","denied","failure"}
PAUSE = {"drops","offline","pause","pauses","stops","disconnects","interrupted","lost"}
DONE = {"saved","approved","confirmed","succeeds","success","complete","completed","finishes","accepted","verified","granted"}
BUSY = {"pending","loading","saving","processing","waiting","progress","sending","uploading","downloading","checks","resumes","checking"}
DEVICES = {"smartphone","mobile","phone","tablet","app","laptop","browser","website","screen","computer","desktop"}


def device_story(events, reserved):
    family = None
    device = "phone"
    result = {}
    for i,e in enumerate(events):
        if i in reserved or e["shot"]!="real_world":
            family = None
            continue
        pairs=e.get("spoken",[])
        words={w for w,_ in pairs}
        if words & {"never","without","avoid","not","cannot","prevent","prevents","don","doesn","didn","isn"}:
            family = None
            continue
        target=next((k for k,v in TARGETS.items() if v & words),None)
        # "Tap Pay" identifies a checkout even before "payment" occurs.
        pay_button=any(w=="pay" and j and pairs[j-1][0] in
                       {"tap","taps","press","presses","click","clicks"}
                       for j,(w,_) in enumerate(pairs))
        if pay_button:target="checkout"
        if target=="form" and family=="account" and "form" not in words:
            target=family
        if target and (words & (DEVICES|START|BUSY|DONE|FAIL|{"whatsapp","tick","ticks","download"})):
            family=target
        if not family:
            continue
        if words & {"laptop","computer","desktop"}:
            device="laptop"
        elif words & {"smartphone","phone","mobile"}:
            device="phone"
        # Keep a missing confirmation pending. A question about tapping
        # again must not demonstrate a second payment or imply success.
        if family=="checkout":
            waiting=next((t for j,(w,t) in enumerate(pairs)
                          if w in {"confirmation","receipt","response","approval"}
                          and any(k=="no" for k,_ in pairs[max(0,j-2):j])),None)
            if waiting is not None:
                previous=result.get(i-1,{})
                since=waiting
                if previous.get("family")=="checkout" and previous["beats"][-1][0] in {"press","busy"}:
                    since=previous["beats"][-1][1]
                result[i]=dict(family=family,action="busy",at=waiting,device=device,beats=[("busy",waiting)],pending_since=since)
                continue
            if words & {"should","would","could"} and words & {"tap","pay","retry","press"}:
                continue
        beats=[]
        for j,(w,t) in enumerate(pairs):
            action=None
            # "The upload fails" describes an existing transfer. Only stage
            # another hand motion when the viewer actually issues a command.
            if (w in START and j and pairs[j-1][0] in
                    {"the","a","an","your","our","that","this","its","my","their","his","her"}):
                continue
            if family=="chat" and w in {"tick","ticks","delivered","read","sent","delivers"}:
                action="received" if w in {"delivered","delivers","ticks"} else "sent"
                if w=="read":
                    continue
            elif w in FAIL:
                action="error"
            elif w in PAUSE:
                action="pause"
            elif family=="checkout" and w=="completed" and words & {"hide","mask","hidden","obscure"} and j+1<len(pairs) and pairs[j+1][0] in TARGETS["checkout"]:
                # "A timeout can hide a completed payment" is hypothetical.
                continue
            elif w in DONE:
                action="done"
            elif w in BUSY:
                action="busy"
            elif w in START and (not beats or w in {"retry","retries"}):
                action="press"
            if action and (not beats or action!=beats[-1][0]):
                beats.append((action,t))
        if not beats:
            if target is None:
                family=None
            continue
        result[i]=dict(family=family, action=beats[0][0],at=beats[0][1],device=device,beats=beats)
    return result


def pose(shot,t):
    action,at="idle",shot["at"]
    for name,when in shot["beats"]:
        if t>=when:
            action,at=name,when
    tap=next((when for name,when in shot["beats"] if name=="press"),None)
    family=shot["family"]
    if action=="press" and t-at>.33:
        action="sent" if family=="chat" else "busy"
    if action=="busy":at=shot.get("pending_since",at)
    return family,action,t-at,tap


def build(box,paint,label):
    navy=paint("Panel",(.018,.045,.105))
    aqua=paint("Aqua",(.035,.93,.75))
    white=paint("Ivory",(.91,.96,1))
    red=paint("Error",(1,.048,.026))
    gold=paint("Amber",(1,.52,.03))
    box("UIpanel",(0,-.15,1.75),(1.30,.03,1.55),navy)
    for name,title,button in [("account","ACCOUNT","SIGN IN"),("checkout","ORDER","PAY"),
                              ("transfer","FILE","START"),("form","PROFILE","SAVE"),("chat","CHAT","SEND")]:
        label("UItitle"+name,title,0,2.34,.133,white)
        label("UIbutton"+name,button,-.355,1.208,.102,navy)
    box("UIinput",(-.355,-.19,1.21),(.544,.035,.22),aqua)
    for status,caption in {"busy":"PENDING","done":"DONE","error":"FAILED","pause":"OFFLINE",
                            "sent":"SENT","received":"DELIVERED"}.items():
        label("UIstatus"+status,caption,.273,1.208,.099,
              red if status=="error" else gold if status in {"pause","busy"} else aqua)
    for i in range(2):
        box("UIbubble",((i-.5)*.32,-.18,2.06-i*.32),(.85,.031,.216),white if i==0 else aqua)["row"]=i
        for k in range(2):
            box("UIline",((i-.5)*.32-.11,-.206,2.094-i*.32-k*.064),(.48-.135*k,.009,.021),navy)["row"]=i
        for dx,dz,width,angle in [(-.025,0,.067,.76),(.03,.021,.122,-.82)]:
            tick=box("UItick",(.39+i*.074+dx,-.22,1.73+dz),(width,.01,.026),navy)
            tick.rotation_euler.y=angle
            tick["row"]=i
    box("UIrail",(0,-.18,1.7),(1.04,.024,.09),navy)
    box("UIprogress",(0,-.205,1.7),(1.04,.018,.075),aqua)
    for k,v in dict(account="* * * * * *",checkout="Order #248",transfer="archive.zip",form="Display name").items():
        label("UIfield"+k,v,0,2.018,.144,white)


def animate(o,p,shot,t,info):
    family,action,dt,tap=info
    n=o.get("part",o.name)
    laptop=shot["device"]=="laptop"
    chat=family=="chat"
    show=n.startswith(("Backdrop","Studio","UIpanel")) or (family!="workspace" and n.startswith("UIinput"))
    if n.startswith(("Phone","Laptop")):
        show=laptop==n.startswith("Laptop")
    elif n.startswith("UIworkspaceHome"):
        show=family=="workspace" and action=="idle"
    elif n.startswith("UIworkspace"):
        show=family=="workspace" and action=="done"
        if n.startswith("UIworkspaceTitle"):show=show and o.get("workspace_view")==shot.get("view")
    elif n.startswith(("UIbutton","UItitle","UIfield")):
        show=n.endswith(family)
    elif n.startswith("UIstatus"):
        show=n.endswith(action)
    elif n.startswith(("UIbubble","UIline")):
        show=chat
        if o["row"]:
            o.location.x+=.14*max(0,1-dt*4) if action in ("sent","received") else 0
    elif n.startswith("UItick"):
        show=chat and (action=="received" or (action=="sent" and not o["row"]))
    elif n.startswith(("Finger","Pointer")):
        show=tap is not None and laptop==n.startswith("Pointer")
        v=min(1,abs(t-(tap or 0))/.36)
        o.location.x+=.43*v
        o.location.y-=.23*v
        o.location.z-=.23*v
        if tap is not None and t>tap+.5:
            show=False
    elif n.startswith(("UIrail","UIprogress")):
        show=not chat and (family!="workspace" or action!="done")
        if n.startswith("UIprogress"):
            f={"done":1,"pause":.52,"error":.06,"busy":min(.91,.12+dt*.37)}.get(action,.02)
            o.scale.x=f
            o.location.x=-.52*(1-f)
    if n.startswith("UIpanel"):
        o.location.y+=.003*math.sin(4*t)
    if not show:
        o.location.y=5

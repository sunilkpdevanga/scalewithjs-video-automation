"""Reusable visual primitives for intangible technology states.

These are illustrative, not copied product interfaces. No inferred measurements,
playback titles, network routes or specific vendor internals are asserted.
"""
import math


def draw_glyph(d,role,name,x,y,body,rim,accent,active,action,t,font):
    white=(235,242,248);dark=(12,23,33)
    light=accent if active else rim
    # Ensure the visible object has contrast even in a dark color theme.
    edge=tuple(max(100,v) for v in rim)
    fill=tuple(max(34,v) for v in body)
    def panel(w=164,h=116):
        d.rounded_rectangle((x-w//2+7,y-h//2+7,x+w//2+7,y+h//2+7),12,fill=(7,12,19))
        d.rounded_rectangle((x-w//2,y-h//2,x+w//2,y+h//2),12,fill=fill,outline=edge,width=3)
        d.rounded_rectangle((x-w//2+7,y-h//2+7,x+w//2-7,y+h//2-7),7,fill=dark)
    def line(points,col=white,w=4):d.line(points,fill=col,width=w,joint="curve")
    def glyph_text(px,py,text,n=16):d.text((px,py),text,font=font(n),fill=white,anchor="mm")
    has_action=action and (active or role=="state" and action.get("target")==name)
    phase=max(0,t-action["at"]) if has_action else 0
    kind=action["label"] if has_action else ""
    if role=="media":
        panel(174,126)
        # Distinguish audio source, listening and episode playback.
        if "podcast" in name:
            d.rounded_rectangle((x-16,y-47,x+16,y+6),15,fill=light,outline=white,width=2)
            for yy in range(-38,-1,9):line([(x-10,y+yy),(x+10,y+yy)],dark,2)
            d.arc((x-27,y-32,x+27,y+19),0,180,fill=white,width=4)
            line([(x,y+19),(x,y+37)],white,4)
            line([(x-20,y+37),(x+20,y+37)],white,4)
            for dx in (-50,50):
                for rr in (9,16):d.arc((x+dx-rr,y-13-rr,x+dx+rr,y-13+rr),90 if dx<0 else -90,270 if dx<0 else 90,fill=light,width=3)
            return
        if "listening" in name or "headphone" in name:
            d.arc((x-48,y-47,x+48,y+43),180,360,fill=white,width=8)
            for dx in (-45,45):d.rounded_rectangle((x+dx-13,y-3,x+dx+13,y+36),8,fill=light,outline=white,width=2)
            return
        # Audio waveform and play/pause control. No fake playback duration.
        for i in range(15):
            h=(7+abs(math.sin(i*2.04+(phase*8 if kind=="Playback" else 0)))*24)
            px=x-63+i*9
            line([(px,y-16-h),(px,y-16+h)],light,4)
        if kind=="Pause":
            for dx in (-9,9):d.rounded_rectangle((x+dx-4,y+16,x+dx+4,y+38),3,fill=white)
        else:d.polygon([(x-10,y+14),(x-10,y+40),(x+13,y+27)],fill=white)
        line([(x-65,y+47),(x+65,y+47)],edge,2)
    elif role=="interface":
        panel(178,132)
        line([(x-78,y-38),(x+78,y-38)],edge,2)
        for i in range(3):d.ellipse((x-67+i*13,y-53,x-60+i*13,y-46),fill=light)
        # An application workspace, not a smartphone chassis.
        for j in range(3):
            yy=y-22+j*24
            d.rounded_rectangle((x-69,yy-8,x-50,yy+10),3,fill=light)
            line([(x-40,yy),(x+60-j*12,yy)],white,3)
            line([(x-40,yy+8),(x+32-j*7,yy+8)],edge,2)
    elif role=="state":
        # A process state is a checkpoint, not an empty phone or a made-up
        # vendor protocol. Animate an interruption/resumption only on speech.
        panel(174,130)
        paused="interrupted" in name or kind=="Interruption"
        resumed=kind=="Resume"
        for j,dx in enumerate((-53,0,53)):
            if j<2:line([(x+dx+13,y-14),(x+dx+40,y-14)],edge,3)
            d.ellipse((x+dx-15,y-29,x+dx+15,y+1),fill=light if j==1 else fill,outline=white,width=2)
        if resumed:
            q=min(1,phase/.65)
            d.ellipse((x-53+106*q-5,y-19,x-53+106*q+5,y-9),fill=white)
            d.polygon([(x-8,y+14),(x-8,y+38),(x+13,y+26)],fill=white)
        elif paused:
            for dx in (-9,9):d.rounded_rectangle((x+dx-4,y+14,x+dx+4,y+38),3,fill=white)
        else:
            line([(x-52,y+27),(x+52,y+27)],edge,4)
    elif role=="sequence":
        panel(174,136)
        swap=kind=="Ordering" and .12<phase<.8
        q=min(1,max(0,phase/.65))
        for j in range(3):
            yy=y-40+j*39
            iy=yy+round((39 if j==0 else -39 if j==1 else 0)*q) if swap else yy
            d.rounded_rectangle((x-73,iy-13,x+73,iy+13),5,fill=fill,outline=light if j==0 else edge,width=2)
            glyph_text(x-55,iy,str(j+1),15)
            line([(x-38,iy),(x+58-j*14,iy)],white,3)
    elif role=="time":
        r=58
        d.ellipse((x-r-7,y-r-7,x+r+7,y+r+7),fill=fill,outline=edge,width=4)
        d.ellipse((x-r,y-r,x+r,y+r),fill=dark,outline=light,width=3)
        for i in range(12):
            a=i*math.tau/12
            line([(x+46*math.sin(a),y-46*math.cos(a)),(x+53*math.sin(a),y-53*math.cos(a))],white,3)
        # Schematic clock, not a claimed expiry interval.
        a=(phase*4 if kind=="Expiry" else .5)
        line([(x,y),(x+30*math.sin(a),y-30*math.cos(a))],white,5)
        line([(x,y),(x+43*math.sin(2*a),y-43*math.cos(2*a))],light,4)
        d.ellipse((x-5,y-5,x+5,y+5),fill=white)
        if kind=="Expiry":d.arc((x-r,y-r,x+r,y+r),-90,-90+min(360,phase*450),fill=accent,width=6)
    else:
        panel(166,126)
        if any(w in name for w in ("connection","internet","network","signal","wifi","wi fi","bandwidth","offline","negotiation","reconnection")):
            for r in (23,43,63):d.arc((x-r,y-17-r,x+r,y-17+r),215,325,fill=light,width=6)
            d.ellipse((x-7,y+1,x+7,y+15),fill=white)
            if kind=="Disconnection":line([(x-48,y-40),(x+48,y+38)],accent,6)
        else:
            # File transfer symbol. Fill only during a spoken download/upload.
            direction=-1 if kind=="Upload" or "upload" in name else 1
            yy=y-12+round(15*math.sin(min(1,phase/.65)*math.pi))
            line([(x,yy-27*direction),(x,yy+27*direction)],light,10)
            d.polygon([(x,yy+36*direction),(x-19,yy+15*direction),(x+19,yy+15*direction)],fill=white)
            line([(x-53,y+23),(x-53,y+41),(x+53,y+41),(x+53,y+23)],edge,5)

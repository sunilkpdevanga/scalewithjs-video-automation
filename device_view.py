"""Perspective phone cutaways for the request and response of a mobile app."""
import math
from functools import lru_cache

@lru_cache(maxsize=20)
def screen(kind,ready):
    from PIL import Image,ImageDraw
    from architecture import font,CYAN,GREEN,AMBER
    from episode_generator import NAMES
    im=Image.new('RGB',(600,1000),'#0a1526')
    d=ImageDraw.Draw(im)
    c=GREEN if ready else AMBER
    d.rounded_rectangle((211,22,389,55),17,fill='#010409')
    d.text((300,160),'REQUEST STATUS',font=font(32),anchor='mm',fill=CYAN)
    d.text((300,584),'Response received' if ready else 'Waiting…',font=font(46),anchor='mm',fill='white')
    d.rounded_rectangle((50,698,550,873),30,fill='#112742',outline='#21465e',width=3)
    d.text((300,748),'NETWORK',font=font(25),anchor='mm',fill='#99abc9')
    d.text((300,812),NAMES.get(kind,'Service'),font=font(39),anchor='mm',fill=c)
    d.rounded_rectangle((206,955,394,962),3,fill='white')
    return im

def phone(kind,u,ready,theme=None):
    import numpy as np
    from PIL import Image,ImageDraw
    from architecture import backdrop,GREEN,AMBER
    canvas=backdrop(theme).copy()
    draw=ImageDraw.Draw(canvas)
    theta=(-.44+.73*u) * (-1 if ready else 1)
    def project(x,y,z):
        depth=1800+x*math.sin(theta)-z*math.cos(theta)+y*.1
        r=(1420+115*u)/depth
        return (540+(x*math.cos(theta)+z*math.sin(theta))*r,934+y*r)
    # Front glass, side rails and recessed back are separate projected surfaces.
    def plane(z,inset=0):
        return [project(x*(322-inset),y*(522-inset),z) for x,y in [(-1,-1),(1,-1),(1,1),(-1,1)]]
    for i in range(-40,1):
        gray=round(88+71*math.cos(i*.2))
        draw.polygon(plane(i),fill=(gray,gray+17,gray+33))
    draw.polygon(plane(1),fill='#01050a',outline='#a8bed1',width=4)
    face=screen(kind,ready).copy()
    d=ImageDraw.Draw(face)
    d.ellipse((177,260,423,506),outline='#203349',width=18)
    if ready:
        d.ellipse((177,260,423,506),outline=GREEN,width=15)
        d.line([(232,383),(284,432),(376,331)],fill=GREEN,width=21,joint='curve')
    else:
        start=int(u*1080)
        d.arc((177,260,423,506),start,start+108,AMBER,width=17)
    matrix=[]
    vector=[]
    for (x,y),(a,b) in zip(plane(2,22),[(0,0),(600,0),(600,1000),(0,1000)]):
        matrix.extend([[x,y,1,0,0,0,-a*x,-a*y],[0,0,0,x,y,1,-b*x,-b*y]])
        vector.extend([a,b])
    transform=np.linalg.solve(matrix,vector)
    glass=face.convert('RGBA').transform(canvas.size,Image.Transform.PERSPECTIVE,
                                         transform,Image.Resampling.BILINEAR)
    canvas.paste(glass,mask=glass)
    return canvas

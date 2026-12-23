import math, random
from PIL import Image, ImageDraw, ImageFont
W,H=720,1280
def frames(scene, title, subtitle, duration):
    font=lambda n: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",n)
    ft,fs,fl=font(42),font(23),font(18)
    bg=Image.new("RGB",(W,H))
    d=ImageDraw.Draw(bg)
    for y in range(H):
        k=max(0,1-abs(y-640)/640)
        d.line((0,y,W,y),fill=(int(5+8*k),int(10+17*k),int(20+28*k)))
    for frame in range(math.ceil(duration*30)):
        t=frame/30; u=t/duration
        angle=.22*math.sin(u*math.pi)+.10*math.sin(scene)
        ca,sa=math.cos(angle),math.sin(angle)
        def project(x,y,z):
            X=x*ca-z*sa; Z=x*sa+z*ca
            depth=12+Z-1.3*math.sin(u*math.pi)
            return (360+X*650/depth,780-(y-1.2)*650/depth-Z*19)
        im=bg.copy(); d=ImageDraw.Draw(im)
        for n in range(-9,10):
            d.line([project(n,0,-4),project(n,0,10)],fill=(21,43,61),width=1)
        for n in range(-4,11):
            d.line([project(-9,0,n),project(9,0,n)],fill=(21,43,61),width=1)
        def rack(x,z,h,color):
            p=[project(x+a,y,z+b) for y in (0,h) for a,b in ((-.65,-.45),(.65,-.45),(.65,.45),(-.65,.45))]
            for face,col in [((0,1,5,4),(33,53,70)),((1,2,6,5),(17,29,43)),((4,5,6,7),(71,91,108))]:
                d.polygon([p[j] for j in face],fill=col,outline=(88,115,135))
            for j in range(1,int(h*5)):
                y=j/5
                d.line([project(x-.53,y,z-.46),project(x+.53,y,z-.46)],fill=(7,15,24),width=3)
                q=project(x+.43,y+.04,z-.47)
                d.ellipse((q[0]-2,q[1]-2,q[0]+2,q[1]+2),fill=color)
        hot=scene in (2,3)
        cyan=(40,230,240); red=(255,74,68); green=(65,245,160)
        color=red if hot else green if scene>=4 else cyan
        for z in (7,4):
            for x in (-4,4): rack(x,z,3.4,(60,120,155))
        nodes=[(-3,-2),(0,1),(3,-2),(0,5)]
        for x,z in sorted(nodes,key=lambda p:-p[1]): rack(x,z,2.6,color if x==0 else cyan)
        for a,b in [(nodes[0],nodes[1]),(nodes[2],nodes[1]),(nodes[1],nodes[3])]:
            d.line([project(a[0],.5,a[1]),project(b[0],.5,b[1])],fill=(40,95,120),width=3)
            count=14 if hot else 5
            if a==nodes[1] and scene<2: continue
            if a==nodes[1] and scene>=4: count=1
            for j in range(count):
                v=(t*(.7 if hot else .38)+j/count)%1
                x=a[0]+(b[0]-a[0])*v; z=a[1]+(b[1]-a[1])*v
                px,py=project(x,.5,z)
                for radius,shade in [(9,tuple(c//5 for c in color)),(5,tuple(c//2 for c in color)),(3,color)]:
                    d.ellipse((px-radius,py-radius,px+radius,py+radius),fill=shade)
        for label,x,z in [("CLIENT",-3,-2),("CLIENT",3,-2),("REDIS",0,1),("DATABASE",0,5)]:
            px,py=project(x,2.9,z)
            d.text((px,py),label,font=fl,anchor="ms",fill=(210,235,245))
        d.text((360,70),"SCALEWITHJS  /  BEYOND THE STACK",font=fl,anchor="mm",fill=cyan)
        def centered(s,y,f):
            line=""
            for word in s.split():
                test=(line+" "+word).strip()
                if d.textlength(test,font=f)>650 and line:
                    d.text((360,y),line,font=f,anchor="mt",fill="white"); y+=f.size+9; line=word
                else: line=test
            d.text((360,y),line,font=f,anchor="mt",fill="white")
        centered(title,145,ft); centered(subtitle,1050,fs)
        d.text((360,1190),"@scalewithjs",font=fl,anchor="mm",fill=cyan)
        fade=min(1,t/.22,(duration-t)/.22)
        if fade<1: im=Image.blend(Image.new("RGB",(W,H),(5,10,20)),im,max(0,fade))
        yield im.tobytes()

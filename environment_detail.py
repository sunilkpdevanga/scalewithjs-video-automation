"""Original physical location dressing, outside the actor's working space."""
import math
import random

def dress(world,profile,B,paint,front,rear):
    import bpy
    from mathutils import Vector
    rng=random.Random(profile+"-dressing")
    walnut=paint("Natural walnut wood",(.16,.085,.041),.49)
    textile=paint("Woven chair upholstery",(.10,.13,.15),.78)
    metal=paint("Furniture brushed metal",(.16,.19,.21),.31,.70)
    clay=paint("Matte ceramic planter",(.33,.29,.23),.58)
    soil=paint("Indoor potting soil",(.036,.025,.018),.92)
    foliage=paint("Plant waxy foliage",(.055,.22,.078),.47)
    pale=paint("Warm neutral paper",(.67,.61,.48),.82)
    backing=paint("Framed print background",(.57,.54,.48),.75)
    colors=[paint("Book cloth binding "+str(i),rgb,.71) for i,rgb in enumerate(((.14,.20,.23),(.39,.14,.08),(.19,.26,.14),(.39,.34,.25)))]
    def mesh(name,vs,fs,mat):
        m=bpy.data.meshes.new(name);m.from_pydata(vs,[],fs);m.update()
        o=bpy.data.objects.new(name,m);bpy.context.collection.objects.link(o);o.data.materials.append(mat)
        for f in m.polygons:f.use_smooth=True
        return o
    def cyl(name,x,y,z,r,d,mat):
        bpy.ops.mesh.primitive_cylinder_add(vertices=32,radius=r,depth=d,location=(x,y,z))
        o=bpy.context.object;o.name=name;o.data.materials.append(mat)
        for f in o.data.polygons:f.use_smooth=len(f.vertices)==4
        return o
    # Dress both far sides: viewed from different camera directions.
    for side in (-1,1):
        x=side*2.35;y=2.45
        if profile!="clinic":
            B("console shelf",(x,y,.83),(1.38,.58,.085),walnut,.02)
            for dx in (-.60,.60):
                B("console slender leg",(x+dx,y,.40),(.047,.49,.80),metal,.007)
            for i in range(4):
                xx=x-.47+i*.13
                o=B("cloth-bound notebook",(xx,y-.06,.99),(.105,.19,.25),colors[i],.009)
                B("notebook page block",(xx,y-.159,.99),(.071,.012,.207),pale,.004)
            # Distinct desk chair parked well outside the person path.
            cx=x+side*.15;cy=-2.6
            B("upholstered chair seat",(cx,cy,.47),(.53,.52,.11),textile,.052)
            B("upholstered chair back",(cx,cy+.24,.83),(.52,.10,.67),textile,.048)
            for dx in (-.21,.21):
                for dy in (-.20,.20):
                    B("chair tubular lower leg",(cx+dx,cy+dy,.235),(.041,.042,.47),metal,.011)
                B("chair back frame",(cx+dx,cy+.255,.68),(.036,.037,.55),metal,.006)
        # Native tapered planter plus irregular folded leaf mesh.
        px=x+side*.50;py=3.18
        cyl("Ceramic indoor plant container",px,py,.21,.23,.42,clay)
        cyl("Planter rim",px,py,.42,.244,.045,clay)
        cyl("Visible potting soil",px,py,.431,.218,.018,soil)
        vs=[];fs=[]
        for i in range(25):
            angle=i*2.399963+rng.uniform(-.18,.18);radius=rng.uniform(.17,.44);height=rng.uniform(.63,1.24)
            stem=Vector((px,py,.43));end=Vector((px+radius*math.cos(angle),py+radius*math.sin(angle),height))
            axis=end-stem;sidev=Vector((-math.sin(angle),math.cos(angle),.0))
            base=len(vs)
            for k in range(7):
                t=k/6
                p=stem+axis*t+Vector((0,0,.12*math.sin(math.pi*t)))
                w=.091*math.sin(math.pi*t)**.8
                vs.extend([tuple(p-sidev*w),tuple(p+Vector((0,0,.017*math.sin(math.pi*t)))),tuple(p+sidev*w)])
                if k:
                    a=base+(k-1)*3;fs.extend([(a,a+1,a+4,a+3),(a+1,a+2,a+5,a+4)])
        leaves=mesh("Native folded room plant leaves",vs,fs,foliage)
        solid=leaves.modifiers.new("Leaf thickness","SOLIDIFY");solid.thickness=.0012
        # Framed original geometric print behind, not a copied artwork or a logo.
        if profile in {"office","home"}:
            y=rear-.16
            B("wall picture frame",(side*5.35,y,2.26),(.76,.058,.95),walnut,.012)
            B("wall picture mount",(side*5.35,y-.034,2.26),(.68,.014,.87),backing,.006)
            for i,mat in enumerate(colors[:3]):
                o=B("abstract print shape",(side*5.35+(i-1)*.13,y-.043,2.13+i*.135),(.28,.004,.26),mat,.002)
                o.rotation_euler.y=.20*(-1 if i%2 else 1)

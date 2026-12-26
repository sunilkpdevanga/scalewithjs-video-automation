"""Original procedural location geometry, with bounded native CPU complexity."""
import math
import random

def build(world,box,paint):
    """A persistent, complete set rather than isolated pedestals/backdrops."""
    profile=world.get("story_set",{}).get("kind","office")
    n=max(1,math.ceil(len(world["entities"])/3))
    ymid=(n-1)*1.025;rear=(n-1)*2.05+6.0;front=-6.0;side=7.3
    if profile=="road":
        return road(world,box,paint)
    palettes={
      "office":((.54,.49,.42),(.27,.20,.13),(.25,.34,.40)),
      "home":((.67,.57,.45),(.30,.18,.095),(.26,.33,.30)),
      "clinic":((.66,.72,.73),(.29,.36,.39),(.21,.44,.48)),
      "retail":((.55,.43,.32),(.28,.22,.16),(.32,.20,.09)),
      "workshop":((.29,.32,.34),(.15,.17,.17),(.16,.25,.27)),
      "data_center":((.23,.30,.34),(.14,.18,.20),(.065,.14,.18)),
      "operations":((.32,.37,.42),(.19,.23,.25),(.08,.19,.24)),
      "studio":((.26,.30,.35),(.20,.23,.25),(.18,.23,.28))}
    plaster,ground,detail=palettes.get(profile,palettes["office"])
    wall=paint("Story wall plaster",plaster,.81)
    floor=paint("Story floor concrete" if profile in {"workshop","data_center","clinic"} else "Story floor wood",ground,.58)
    trim=paint("Story window anodized metal",(.19,.22,.24),.37,.60)
    dark=paint("Story architectural charcoal",detail,.62)
    white=paint("Story window casing",(.70,.73,.70),.58)
    glass=paint("Story daylight window glass",(.31,.48,.63),.3)
    node=glass.node_tree.nodes.get("Principled BSDF")
    node.inputs["Emission Color"].default_value=(.40,.59,.78,1);node.inputs["Emission Strength"].default_value=.6
    light=paint("Story practical luminaire",(.9,.86,.70),.3)
    node=light.node_tree.nodes.get("Principled BSDF");node.inputs["Emission Color"].default_value=(1.,.9,.74,1);node.inputs["Emission Strength"].default_value=2.0
    def B(name,loc,dim,mat=wall,bevel=.015):return box("Story "+name,loc,dim,mat,bevel)
    B("continuous floor",(0,(front+rear)/2,-.085),(32,rear-front+8,.16),floor)
    # Architecture may be cut away only if the camera is outside that wall.
    # The opposite and perpendicular walls stay in place and remain visible.
    def W(axis,limit,direction,name,loc,dim,mat=wall,bevel=.015):
        o=B(name,loc,dim,mat,bevel);o["wall_axis"]=axis;o["wall_limit"]=limit;o["wall_direction"]=direction
        return o
    for end,direction in ((front,-1),(rear,1)):
        def E(name,x,z,width,thickness,height,mat=wall,offset=0,bevel=.015):
            return W(1,end,direction,name,(x,end-direction*offset,z),(width,thickness,height),mat,bevel)
        E("end wall",0,2,side*2,.17,4)
        E("skirting board",0,.11,side*2,.06,.22,white,.11)
        if profile not in {"data_center","operations"}:
            for x in (-4.1,-1.37,1.37,4.1):
                E("window frame",x,2.32,2.26,.13,1.80,trim,.105)
                E("window daylight pane",x,2.32,2.12,.035,1.66,glass,.188)
                for dx in (-1.05,0,1.05):E("window mullion",x+dx,2.32,.045,.055,1.72,white,.228)
                E("window rail",x,2.32,2.16,.058,.045,white,.229)
                E("window sill",x,1.42,2.33,.30,.08,white,.26)
                if profile in {"home","office","clinic"}:
                    for j in range(7):
                        o=E("linen blind slat",x,2.99-j*.105,2.03,.09,.025,white,.26,.006)
                        o.rotation_euler.x=.27
    for sign in (-1,1):
        W(0,sign*side,sign,"side wall",(sign*side,(front+rear)/2,2.),(.15,rear-front,4))
    # Large architectural silhouettes, never cloned foreground hero assets.
    for j in range(min(n+1,6)):
        y=j*2.05+.85
        for side in (-1,1):
            x=side*4.7
            if profile in {"network","data_center","operations"}:
                B("server aisle enclosure",(x,y,1.35),(.82,1.46,2.65),dark,.025)
                for k in range(5):
                    B("vent rack panel",(x-side*.425,y,.42+k*.45),(.025,1.20,.32),trim)
            elif profile in {"workshop","retail"}:
                B("storage cabinet",(x,y,.92),(.85,1.42,1.8),dark,.035)
                for k in range(4):B("storage shelf",(x-side*.14,y,.24+k*.40),(.62,1.31,.045),trim)
            else:
                B("built in sideboard",(x,y,.48),(.7,1.55,.92),dark,.035)
                B("sideboard surface",(x,y,.97),(.80,1.64,.09),white,.026)
    for j in range(min(n+1,6)):
        for x in (-2.9,2.9):
            B("overhead practical housing",(x,j*2.05-.1,3.78),(1.75,.38,.12),dark,.022)
            B("overhead practical diffuser",(x,j*2.05-.1,3.704),(1.62,.30,.025),light,.006)
    # Floor joint geometry gives visible depth and a real scale cue.
    if profile in {"clinic","workshop","data_center"}:
        seam=paint("Story floor tile grout",(.065,.075,.08),.82)
        for j in range(min(n+4,14)):
            B("floor joint",(0,j*1.55-3,.001),(12,.012,.005),seam,.001)
    return profile

def road(world,box,paint):
    """Open daylight landscape with continuous asphalt, hills, trees and verge.
    All meshes are original, fixed in world space. Low-poly distant foliage is
    deliberately batched, so scene complexity stays bounded on CPU workers.
    """
    import bpy
    rng=random.Random(1227)
    wet=world["story_set"]["wet"]
    asphalt=paint("Story road asphalt",(.072,.079,.08),.32 if wet else .81)
    stripe=paint("Story road painted marking",(.85,.82,.69),.65)
    soil=paint("Story roadside soil",(.24,.18,.098),.88)
    grass=paint("Story grass terrain",(.14,.22,.075),.91)
    bark=paint("Story tree bark",(.12,.072,.038),.92)
    leaves=paint("Story foliage",(.10,.22,.055),.82)
    # World-space noise produces fine grain and diffuse large-scale variation.
    for mat,colors,scale in ((asphalt,((.037,.040,.042,1),(.15,.16,.16,1)),55),
                              (grass,((.06,.12,.035,1),(.29,.36,.13,1)),.55),
                              (soil,((.12,.085,.045,1),(.37,.29,.14,1)),2.0)):
        nodes,links=mat.node_tree.nodes,mat.node_tree.links
        t=nodes.new("ShaderNodeTexCoord");n=nodes.new("ShaderNodeTexNoise");n.inputs["Scale"].default_value=scale;n.inputs["Detail"].default_value=3
        ramp=nodes.new("ShaderNodeValToRGB");ramp.color_ramp.elements[0].color=colors[0];ramp.color_ramp.elements[1].color=colors[1]
        links.new(t.outputs["Object"],n.inputs["Vector"]);links.new(n.outputs["Fac"],ramp.inputs[0]);links.new(ramp.outputs["Color"],nodes.get("Principled BSDF").inputs["Base Color"])
    def B(name,loc,dim,mat,bevel=.01):return box("Story "+name,loc,dim,mat,bevel)
    B("continuous asphalt road",(7,0,-.05),(70,5.2,.10),asphalt,.006)
    for y in (-2.47,2.47):B("road edge stripe",(7,y,.006),(70,.075,.012),stripe,.001)
    for i in range(18):B("broken centre marking",(-24+i*3.8,0,.011),(1.8,.08,.012),stripe,.001)
    B("gravel near verge",(7,-3.0,-.07),(72,.95,.12),soil)
    B("gravel far verge",(7,3.0,-.07),(72,.95,.12),soil)
    # No rectangular wall: a continuous terrain mesh recedes into rolling horizon.
    def height(x,y):
        d=max(0,abs(y)-3.5)
        return .055+min(7,d*.22)*(1.0+.30*math.sin(x*.19)+.25*math.cos(y*.22+x*.11))
    verts=[];faces=[];nx=50;ny=22
    for sign in (1,-1):
        off=len(verts)
        for j in range(ny):
            y=sign*(3.46+j*1.75)
            for i in range(nx):
                x=-35+i*1.9;verts.append((x,y,height(x,y)-.08))
        for j in range(ny-1):
            for i in range(nx-1):
                a=off+j*nx+i;faces.append((a,a+1,a+nx+1,a+nx) if sign==1 else (a+nx,a+nx+1,a+1,a))
    def mesh(name,vs,fs,mat):
        m=bpy.data.meshes.new(name);m.from_pydata(vs,[],fs);m.update()
        o=bpy.data.objects.new(name,m);bpy.context.collection.objects.link(o);m.materials.append(mat)
        for f in m.polygons:f.use_smooth=True
        return o
    mesh("Story rolling terrain",verts,faces,grass)
    # Batched original foliage: staggered organic lobes, tapered trunks and
    # branches, instead of identical geometrical cones. Mesh size remains
    # constant and small even in long videos.
    tv=[];tf=[];lv=[];lf=[]
    def stem(vs,fs,p0,p1,r,top):
        from mathutils import Vector
        p0,p1=Vector(p0),Vector(p1);axis=(p1-p0).normalized()
        u=axis.cross(Vector((0,1,0))).normalized();v=axis.cross(u)
        off=len(vs);segments=7
        for p,rr in ((p0,r),(p1,r*top)):
            for j in range(segments):
                a=j*math.tau/segments;vs.append(tuple(p+rr*(math.cos(a)*u+math.sin(a)*v)))
        for j in range(segments):fs.append((off+j,off+(j+1)%segments,off+segments+(j+1)%segments,off+segments+j))
        fs.append(tuple(off+segments+j for j in range(segments)))
    def crown(x,y,z,rx,ry,rz):
        off=len(lv);n=10;m=7
        for j in range(m+1):
            phi=math.pi*j/m
            for i in range(n):
                a=math.tau*i/n;f=rng.uniform(.87,1.13)
                lv.append((x+rx*math.sin(phi)*math.cos(a)*f,y+ry*math.sin(phi)*math.sin(a)*f,z+rz*math.cos(phi)*f))
        for j in range(m):
            for i in range(n):
                a=off+j*n+i;b=off+j*n+(i+1)%n;lf.append((a,b,b+n,a+n))
    for i in range(24):
        x=-23+i*2.55+rng.uniform(-.7,.7);y=rng.uniform(6.,18.);z=height(x,y)-.08;h=rng.uniform(2.1,4.3)
        stem(tv,tf,(x,y,z),(x,y,z+h*.86),.065*h,.30)
        for j in range(6):
            angle=j*math.tau/6+rng.uniform(-.22,.22);r=h*rng.uniform(.13,.23)
            tx,ty=x+r*math.cos(angle),y+r*math.sin(angle);tz=z+h*rng.uniform(.66,.90)
            stem(tv,tf,(x,y,z+h*.48),(tx,ty,tz),.025*h,.28)
            crown(tx,ty,tz,h*rng.uniform(.16,.24),h*rng.uniform(.17,.23),h*rng.uniform(.19,.29))
        crown(x,y,z+h*.92,h*.20,h*.21,h*.26)
    mesh("Story roadside trunks",tv,tf,bark);mesh("Story organic canopy",lv,lf,leaves)
    nodes,links=leaves.node_tree.nodes,leaves.node_tree.links
    t=nodes.new("ShaderNodeTexCoord");noise=nodes.new("ShaderNodeTexNoise");noise.inputs["Scale"].default_value=7.
    ramp=nodes.new("ShaderNodeValToRGB");ramp.color_ramp.elements[0].color=(.035,.11,.019,1);ramp.color_ramp.elements[1].color=(.24,.36,.075,1)
    links.new(t.outputs["Object"],noise.inputs["Vector"]);links.new(noise.outputs["Fac"],ramp.inputs[0]);links.new(ramp.outputs["Color"],nodes.get("Principled BSDF").inputs["Base Color"])
    for i in range(15):
        x=-21+i*3.5
        B("reflective roadside post",(x,2.93,.35),(.12,.14,.75),stripe,.015)
    return "road"

def daylight(scene,profile,theme):
    """World-space sky gradient with natural horizon and directional daylight."""
    import bpy
    from visual_theme import accent
    w=bpy.data.worlds.new("Narrative location sky");w.use_nodes=True;scene.world=w
    nodes,links=w.node_tree.nodes,w.node_tree.links
    bg=nodes["Background"]
    if profile=="road":
        tex=nodes.new("ShaderNodeTexCoord");sep=nodes.new("ShaderNodeSeparateXYZ");ramp=nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position=.02;ramp.color_ramp.elements[0].color=(.28,.51,.83,1)
        ramp.color_ramp.elements[1].position=.72;ramp.color_ramp.elements[1].color=(.075,.25,.59,1)
        links.new(tex.outputs["Normal"],sep.inputs[0]);links.new(sep.outputs["Z"],ramp.inputs[0]);links.new(ramp.outputs["Color"],bg.inputs["Color"])
        bg.inputs["Strength"].default_value=.65
        data=bpy.data.lights.new("Story directional sun","SUN");data.energy=2.2;data.angle=.12;data.color=(1,.91,.77)
        sun=bpy.data.objects.new(data.name,data);scene.collection.objects.link(sun);sun.rotation_euler=(.43,-.57,-.30)
    else:
        tint=accent(theme)
        bg.inputs["Color"].default_value=(*tuple(.62+.22*v for v in tint),1)
        bg.inputs["Strength"].default_value=.32

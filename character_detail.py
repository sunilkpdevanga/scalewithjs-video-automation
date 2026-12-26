"""CPU-bounded original physically shaded character details.

Uses only the already licensed anatomical surface. No external textures, models
or generated executable geometry. Every enhancement follows the existing rig.
"""
import math
import random

def _map(material,colors,scale,detail=2):
    nodes=material.node_tree.nodes;links=material.node_tree.links
    shader=nodes.get("Principled BSDF")
    tex=nodes.new("ShaderNodeTexCoord")
    noise=nodes.new("ShaderNodeTexNoise");noise.inputs["Scale"].default_value=scale
    noise.inputs["Detail"].default_value=detail
    links.new(tex.outputs["Object"],noise.inputs["Vector"])
    ramp=nodes.new("ShaderNodeValToRGB")
    for e,c,pos in zip(ramp.color_ramp.elements,colors,(.18,.82)):
        e.position=pos;e.color=(*c,1)
    links.new(noise.outputs["Fac"],ramp.inputs[0])
    links.new(ramp.outputs["Color"],shader.inputs["Base Color"])
    return shader,tex,nodes,links

def micro_surface(material,kind,rgb):
    """Actual microgeometry shading at world-metre scale, not flat material IDs."""
    color=lambda f:tuple(min(.95,max(.002,c*f)) for c in rgb)
    s,t,n,l=_map(material,(color(.78),color(1.16)),45 if kind=="skin" else 85)
    bump=n.new("ShaderNodeBump")
    noise=n.new("ShaderNodeTexNoise");noise.inputs["Scale"].default_value=950 if kind=="skin" else 550
    noise.inputs["Detail"].default_value=2
    l.new(t.outputs["Object"],noise.inputs["Vector"])
    if kind=="fabric":
        # Fine cross-hatched fibre at two orthogonal axes, with irregular weave.
        vectors=[]
        for direction in ("X","Z"):
            wave=n.new("ShaderNodeTexWave");wave.wave_type="BANDS";wave.bands_direction=direction
            wave.inputs["Scale"].default_value=105;wave.inputs["Distortion"].default_value=2
            l.new(t.outputs["Object"],wave.inputs["Vector"]);vectors.append(wave.outputs["Fac"])
        mix=n.new("ShaderNodeMath");mix.operation="MULTIPLY"
        l.new(vectors[0],mix.inputs[0]);l.new(vectors[1],mix.inputs[1]);l.new(mix.outputs[0],bump.inputs["Height"])
        bump.inputs["Strength"].default_value=.32;bump.inputs["Distance"].default_value=.0009
        if "Sheen Weight" in s.inputs:s.inputs["Sheen Weight"].default_value=.25
    else:
        l.new(noise.outputs["Fac"],bump.inputs["Height"])
        bump.inputs["Strength"].default_value=.24 if kind=="skin" else .32
        bump.inputs["Distance"].default_value=.00035 if kind=="skin" else .0011
    l.new(bump.outputs["Normal"],s.inputs["Normal"])
    if kind=="skin":
        if "Subsurface Weight" in s.inputs:
            s.inputs["Subsurface Weight"].default_value=.16
            s.inputs["Subsurface Scale"].default_value=.012
            s.inputs["Subsurface Radius"].default_value=(1,.42,.22)
        s.inputs["Roughness"].default_value=.45
        if "Specular IOR Level" in s.inputs:s.inputs["Specular IOR Level"].default_value=.30
    if kind=="hair":
        # Avoid specular aliasing on subpixel strands in CPU EEVEE.
        s.inputs["Roughness"].default_value=.78
        if "Specular IOR Level" in s.inputs:s.inputs["Specular IOR Level"].default_value=.08
        if "Anisotropic IOR Level" in s.inputs:s.inputs["Anisotropic IOR Level"].default_value=.08
        if s.inputs["Normal"].is_linked:l.remove(s.inputs["Normal"].links[0])
        if s.inputs["Roughness"].is_linked:l.remove(s.inputs["Roughness"].links[0])

def tailoring(verts,faces):
    """Small cloth ease and directional folds, keeping neck and wrist seams."""
    from mathutils import Vector
    normals=[Vector((0,0,0)) for _ in verts]
    vv=[Vector(v) for v in verts]
    for f in faces:
        a,b,c=(vv[i] for i in f[:3]);n=(b-a).cross(c-a)
        for i in f:normals[i]+=n
    out=[]
    for v,n in zip(vv,normals):
        x,y,z=v
        # Maintain the open neck, cuffs, soles and contact surfaces.
        neck=max(0.,min(1.,(1.50-z)/.055))
        wrist=max(0.,min(1.,(.475-abs(x))/.045))
        sole=max(0.,min(1.,z/.07))
        allowance=(.018 if abs(x)<.24 else .012) if z>.925 else .014 if z>.13 else .0015
        wrinkles=.0037*math.sin(z*91+math.sin(x*15)*1.8)+.0022*math.sin(z*155+y*37)
        if z>1.13 and abs(x)<.18:wrinkles*=.35
        out.append(tuple(v+n.normalized()*(allowance+wrinkles)*neck*wrist*sole))
    return out

def groom(eid,verts,faces,mesh,material):
    """A fixed, short swept groom on the licensed scalp mesh. Batched tapered
    polygon hairs are head-weighted; no simulation or particle download."""
    from mathutils import Vector
    rng=random.Random(eid+"-scalp-v2")
    source=[Vector(v) for v in verts];center=Vector((0,-.043,1.655))
    triangles=[]
    for face in faces:
        for k in range(1,len(face)-1):
            a,b,c=[source[i] for i in (face[0],face[k],face[k+1])]
            area=(b-a).cross(c-a).length/2
            if area>1e-8:triangles.append((a,b,c,area))
    if not triangles:return
    vs=[];fs=[]
    for a,b,c,_ in rng.choices(triangles,weights=[t[3] for t in triangles],k=980):
        u,v=rng.random(),rng.random()
        if u+v>1:u,v=1-u,1-v
        root=a+(b-a)*u+(c-a)*v
        normal=(root-center).normalized()
        direction=Vector((.40,.88,.08));flow=direction-normal*direction.dot(normal)
        if flow.length<.001:flow=normal.orthogonal()
        flow.normalize()
        across=normal.cross(flow).normalized()
        length=rng.uniform(.011,.025)
        width=rng.uniform(.00030,.00052)
        off=len(vs)
        # Short clumps sit against the scalp, with small natural flyaways.
        for j in range(5):
            t=j/4
            p=root+flow*(length*t)+normal*(.0015+.004*math.sin(math.pi*t)-.002*t*t)+across*(.002*math.sin(t*2.2))
            r=width*(1-.82*t)
            for k in range(3):
                ang=math.tau*k/3;vs.append(tuple(p+r*(across*math.cos(ang)+normal*math.sin(ang))))
            if j:
                for k in range(3):fs.append((off+3*(j-1)+k,off+3*(j-1)+(k+1)%3,off+3*j+(k+1)%3,off+3*j+k))
    mesh("groomed hair strands",vs,fs,[material])

def brows(eid,head_verts,head_faces,joints,mesh,material):
    """Raycast to the actual face for a pair of subtle eyebrow strand ribbons."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    tree=BVHTree.FromPolygons(head_verts,head_faces)
    rng=random.Random(eid+"-brows")
    verts=[];faces=[]
    for side,sign in (("l",1),("r",-1)):
        eye=joints[side+"-eye"]
        for _ in range(95):
            u=rng.random();x=eye.x+sign*(u-.5)*.044
            z=eye.z+.019+.006*math.sin(math.pi*u)+rng.uniform(-.0017,.0017)
            hit,_,_,_=tree.ray_cast(Vector((x,-.5,z)),Vector((0,1,0)),.6)
            if hit is None:continue
            i=len(verts);p=hit+Vector((0,-.0012,0));q=p+Vector((sign*.0027,-.00045,.0023*(1-u)-.0002))
            r=Vector((0,0,.00045))
            verts.extend(map(tuple,(p-r,p+r,q+r*.3,q-r*.3)));faces.append((i,i+1,i+2,i+3))
    if faces:mesh("eyebrow strands",verts,faces,[material])


def garment_color(material,mesh,verts,shirt,pants):
    """Continuous rest-space hem and knit trim; the boundary bends with the rig."""
    layer=mesh.color_attributes.new(name="tailored_rest_color",type="FLOAT_COLOR",domain="POINT")
    def blend(a,b,t):return tuple(x*(1-t)+y*t for x,y in zip(a,b))
    def smooth(t):t=max(0.,min(1.,t));return t*t*(3-2*t)
    for i,(x,y,z) in enumerate(verts):
        hem=.92+.014*math.cos(x*9)
        rgb=blend(pants,shirt,smooth((z-hem+.006)/.012))
        trim=max(smooth((z-1.455)/.025),smooth((abs(x)-.435)/.026)*smooth((z-.96)/.08))
        rgb=blend(rgb,tuple(c*.54 for c in shirt),trim)
        layer.data[i].color=(*rgb,1.)
    n,l=material.node_tree.nodes,material.node_tree.links
    s=n.get("Principled BSDF")
    if n.get("Tailored garment color"):return
    attr=n.new("ShaderNodeVertexColor");attr.layer_name="tailored_rest_color";attr.name="Tailored garment color"
    mix=n.new("ShaderNodeMixRGB");mix.blend_type="MULTIPLY";mix.inputs[0].default_value=.22
    old=s.inputs["Base Color"].links[0].from_socket if s.inputs["Base Color"].is_linked else None
    l.new(attr.outputs["Color"],mix.inputs[1])
    if old:l.new(old,mix.inputs[2])
    else:mix.inputs[2].default_value=(.8,.8,.8,1)
    l.new(mix.outputs[0],s.inputs["Base Color"])

def hand_axes(bone):
    """Rest-space finger and palm axes, mirrored by original anatomical mesh."""
    from mathutils import Vector
    u=(bone.tail_local-bone.head_local).normalized()
    across=u.cross(Vector((0,0,1))).normalized()
    normal=u.cross(across).normalized()
    return u,across,normal

def curls(obj,rig,verts):
    """Two independent nonlinear finger-curl shapes, preserving wrist seam.
    Original digit geometry is retained; bending is evaluated before skinning."""
    from mathutils import Vector
    obj.shape_key_add(name="Rest")
    for side,sign in (("l",1),("r",-1)):
        bone=rig.data.bones[side+"-hand"];u,across,normal=hand_axes(bone)
        key=obj.shape_key_add(name=side+"-grip")
        wrist=bone.head_local
        for i,p in enumerate(verts):
            point=Vector(p)
            if sign*point.x<=0:continue
            d=point-wrist;length=d.dot(u)
            # Keep palm and thumb base stable; actual fingers roll into the
            # grip, diminishing along the short thumb side.
            pivot=.091
            if length<=pivot:continue
            spread=d.dot(across);depth=d.dot(normal)
            thumb=max(0.,min(1.,(abs(spread)-.025)/.020))*max(0.,min(1.,(.135-length)/.045))
            arc=max(0.,length-pivot)
            radius=.052+.030*thumb
            theta=arc/radius
            new=wrist+u*(pivot+radius*math.sin(theta))+across*spread+normal*(depth+radius*(1-math.cos(theta))*.84)
            key.data[i].co=new


def shirt_hem(verts,faces,height=.94):
    """A separate cloth seam band built from the actual rest mesh cross
    section and weighted like the garment. Not a cylinder over the body."""
    from mathutils import Vector
    points={}
    for f in faces:
        for i,j in zip(f,f[1:]+f[:1]):
            a,b=Vector(verts[i]),Vector(verts[j])
            if (a.z-height)*(b.z-height)>=0:continue
            t=(height-a.z)/(b.z-a.z)
            p=a.lerp(b,t)
            if abs(p.x)>.27:continue
            points[tuple(round(c,5) for c in p)]=p
    if len(points)<8:return [],[]
    center=sum(points.values(),Vector((0,0,0)))/len(points)
    # Ordered cross-section contour from the actual torso geometry.
    ring=sorted(points.values(),key=lambda p:math.atan2(p.y-center.y,p.x-center.x))
    out=[];polys=[]
    for p in ring:
        d=Vector((p.x-center.x,p.y-center.y,0)).normalized()
        p=p+d*.004
        out.extend((tuple(p+Vector((0,0,-.008))),tuple(p+d*.002+Vector((0,0,.008)))))
    for i in range(len(ring)):
        j=(i+1)%len(ring);polys.append((i*2,j*2,j*2+1,i*2+1))
    return out,polys

"""Native skinned CC0 anatomical asset, clothed and animated on the word clock.

Only the derived asset in assets/human is loaded; no executable asset scripts,
external downloads, helper anatomy or raw full-body mesh are used.
"""
import base64
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import zlib

ROOT=Path(__file__).resolve().parent/"assets"/"human"
SCALE=.105
GROUND=8.2206


@lru_cache(maxsize=1)
def load_asset():
    meta=json.loads((ROOT/"manifest.json").read_text())
    if meta["license"]!="CC0-1.0" or not 1<=meta["parts"]<=16:
        raise ValueError("Invalid human asset manifest")
    encoded="".join((ROOT/f"mesh-{i:02}.b85").read_text() for i in range(meta["parts"]))
    raw=zlib.decompress(base64.b85decode(encoded))
    if len(raw)>2_000_000 or hashlib.sha256(raw).hexdigest()!=meta["sha256"]:
        raise ValueError("Human asset integrity mismatch")
    data=json.loads(raw)
    if set(data["meshes"])!={"head","hands","garment","eye_l","eye_r","lashes_l","lashes_r","hair"}:
        raise ValueError("Unexpected unclothed or helper mesh")
    return data


def xyz(p):
    return (p[0]*SCALE,-p[2]*SCALE,(p[1]+GROUND)*SCALE)


def envelope(frame,action):
    """Ease into a sustained contact/gesture, then release, no pre-onset movement."""
    if not action or not action["frame"]<=frame<=action["end"]:return 0.
    q=(frame-action["frame"])/max(1,action["end"]-action["frame"])
    x=min(1,q/.40,(1-q)/.40)
    return x*x*(3-2*x)


def solve_two_bone(shoulder,target,length_a,length_b,pole):
    """Closed-form two-segment IK with reach clamps; works without Blender."""
    import math
    def sub(a,b):return tuple(x-y for x,y in zip(a,b))
    def add(a,b):return tuple(x+y for x,y in zip(a,b))
    def mul(a,k):return tuple(x*k for x in a)
    def dot(a,b):return sum(x*y for x,y in zip(a,b))
    def norm(v):return math.sqrt(dot(v,v))
    def unit(v):return mul(v,1/max(1e-10,norm(v)))
    delta=sub(target,shoulder);distance=norm(delta)
    axis=unit(delta) if distance>1e-8 else (0.,-1.,0.)
    d=max(abs(length_a-length_b)+1e-4,min(length_a+length_b-1e-4,distance))
    v=sub(pole,mul(axis,dot(pole,axis)))
    if norm(v)<1e-5:
        fallback=(0.,0.,-1.) if abs(axis[2])<.9 else (1.,0.,0.)
        v=sub(fallback,mul(axis,dot(fallback,axis)))
    bend=unit(v)
    along=(length_a*length_a+d*d-length_b*length_b)/(2*d)
    altitude=math.sqrt(max(0.,length_a*length_a-along*along))
    elbow=add(shoulder,add(mul(axis,along),mul(bend,altitude)))
    wrist=add(shoulder,mul(axis,d))
    return elbow,wrist,distance<=length_a+length_b


def _distance(p,a,b):
    d=tuple(y-x for x,y in zip(a,b));v=tuple(x-y for x,y in zip(p,a))
    q=max(0.,min(1.,sum(x*y for x,y in zip(v,d))/max(1e-10,sum(x*x for x in d))))
    return math.sqrt(sum((x-q*y)**2 for x,y in zip(v,d)))


def appearance(eid):
    """Stable original character variation; no inferred demographic from names."""
    seed=int.from_bytes(hashlib.sha256(eid.encode("utf8")).digest()[:8],"big")
    skin=((.49,.29,.19),(.30,.16,.095),(.17,.087,.049),(.62,.40,.29),(.39,.225,.145),(.24,.13,.081))
    cloth=((.065,.105,.155),(.22,.11,.075),(.055,.195,.16),(.17,.20,.235),(.26,.24,.16),(.12,.105,.185))
    hair=((.022,.014,.011),(.085,.052,.025),(.035,.029,.024),(.13,.085,.043))
    eyes=((.06,.033,.016),(.065,.11,.085),(.10,.068,.033),(.036,.077,.13))
    return dict(skin=skin[seed%len(skin)],shirt=cloth[(seed>>7)%len(cloth)],hair=hair[(seed>>13)%len(hair)],
                iris=eyes[(seed>>17)%len(eyes)],face_width=.965+.086*((seed>>22)%101)/100)

def build(eid,origin,paint):
    import bpy
    from mathutils import Vector
    data=load_asset();look=appearance(eid)
    def face(p):
        x,y,z=xyz(p)
        # Preserve the neck seam; vary head geometry and eye anchors together.
        width=1+(look["face_width"]-1)*max(0.,min(1.,(z-1.45)/.12))
        return x*width,y,z
    j={k:Vector(face(v) if k in {"head","neck","l-eye","r-eye"} else xyz(v)) for k,v in data["joints"].items()}
    skin=paint("Human skin warm neutral",look["skin"],.51)
    cloth=paint("Woven shirt fabric",look["shirt"],.73)
    pants=paint("Woven charcoal trousers fabric",(.044,.051,.063),.77)
    shoes=paint("Shoe leather",(.028,.024,.022),.52)
    hair=paint("Hair dark natural",look["hair"],.53)
    eye=paint("Eye sclera",(.83,.81,.75),.24)
    iris=paint("Eye iris",look["iris"],.25)
    pupil=paint("Eye pupil",(.006,.006,.006),.25)
    if eid in {"scientist","researcher","technician"}:
        cloth=paint("Laboratory cotton",(.29,.40,.46),.72)
    # Skin mottling and cloth fibers are physically shaded, not a painted flat face.
    s=skin.node_tree.nodes.get("Principled BSDF")
    n=skin.node_tree.nodes.new("ShaderNodeTexNoise");n.inputs["Scale"].default_value=19;n.inputs["Detail"].default_value=2
    ramp=skin.node_tree.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position=.18;ramp.color_ramp.elements[0].color=(*tuple(v*.82 for v in look["skin"]),1)
    ramp.color_ramp.elements[1].position=.82;ramp.color_ramp.elements[1].color=(*tuple(min(1,v*1.16) for v in look["skin"]),1)
    skin.node_tree.links.new(n.outputs["Fac"],ramp.inputs[0]);skin.node_tree.links.new(ramp.outputs["Color"],s.inputs["Base Color"])
    if "Subsurface Weight" in s.inputs:
        s.inputs["Subsurface Weight"].default_value=.095
        s.inputs["Subsurface Scale"].default_value=.003
    from character_detail import micro_surface
    micro_surface(skin,"skin",look["skin"])
    from skin_texture import apply as apply_skin, assign_uv
    textured=apply_skin(skin,eid)
    micro_surface(cloth,"fabric",tuple(cloth.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value[:3]))
    micro_surface(pants,"fabric",(.044,.051,.063))
    micro_surface(shoes,"leather",(.028,.024,.022))
    micro_surface(hair,"hair",tuple(c*.45 for c in look["hair"]))
    collar=paint("Shirt ribbed trim",tuple(c*.58 for c in look["shirt"]),.76)
    micro_surface(collar,"fabric",tuple(c*.58 for c in look["shirt"]))
    sole=paint("Shoe rubber sole",(.021,.022,.024),.78)
    arm=bpy.data.armatures.new(eid+" anatomy")
    rig=bpy.data.objects.new(eid+" anatomy",arm);bpy.context.collection.objects.link(rig)
    rig.location=origin;rig["human_entity"]=eid
    bpy.context.view_layer.objects.active=rig;rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    specs={}
    def bone(name,a,b,parent=None):
        o=arm.edit_bones.new(name);o.head=a;o.tail=b
        if parent:o.parent=arm.edit_bones[parent]
        specs[name]=(Vector(a),Vector(b),parent)
    bone("torso",j["pelvis"],j["neck"])
    bone("head",j["neck"],j["head"]+Vector((0,0,.15)),"torso")
    for side in ("l","r"):
        k=side+"-";a=j[k+"shoulder"];e=j[k+"elbow"];w=j[k+"hand"];sign=1 if side=="l" else -1
        bone(k+"upper",a,e,"torso");bone(k+"fore",e,w,k+"upper")
        bone(k+"hand",w,w+Vector((sign*.034,-.105,-.076)),k+"fore")
        hip,knee,ank=j[k+"upper-leg"],j[k+"knee"],j[k+"ankle"]
        bone(k+"thigh",hip,knee,"torso");bone(k+"shin",knee,ank,k+"thigh")
        bone(k+"foot",ank,ank+Vector((0,-.18,-.035)),k+"shin")
    bpy.ops.object.mode_set(mode="OBJECT")
    def weights(p,part):
        if part not in {"garment","hands","garment_hem"}:return [("head",1.)]
        x,y,z=p;side="l-" if x>=0 else "r-"
        if part=="hands":
            wrist=specs[side+"hand"][0]
            direction=(specs[side+"hand"][1]-wrist).normalized()
            q=max(0.,min(1.,((Vector(p)-wrist).dot(direction)+.035)/.080))
            q=q*q*(3-2*q)
            return [(side+"hand",q),(side+"fore",1-q)]
        if .94<z<1.24 and abs(x)<.215:return [("torso",1.)]
        if z<.12:
            names=[side+"foot",side+"shin"]
        elif z<.88:
            names=[side+"thigh",side+"shin","torso"]
        elif abs(x)>.17 and z>1.00:
            names=["torso",side+"upper",side+"fore",side+"hand"]
        else:names=["torso",side+"thigh",side+"upper"]
        ranked=sorted((_distance(p,*specs[k][:2]),k) for k in names)[:2]
        vals=[(k,1/max(.018,d)**4) for d,k in ranked];total=sum(v for _,v in vals)
        return [(k,v/total) for k,v in vals]
    def mesh(part,verts,faces,mats):
        m=bpy.data.meshes.new(eid+" "+part);m.from_pydata(verts,[],faces);m.update()
        o=bpy.data.objects.new(eid+" "+part,m);bpy.context.collection.objects.link(o);o.location=origin
        for ma in mats:m.materials.append(ma)
        for f in m.polygons:
            f.use_smooth=True
            if part=="garment":
                x=sum(verts[i][0] for i in f.vertices)/len(f.vertices)
                z=sum(verts[i][2] for i in f.vertices)/len(f.vertices)
                f.material_index=4 if z<.035 else 2 if z<.115 else 1 if z<.935 else 0
        if part=="garment":
            from character_detail import garment_color
            garment_color(cloth,m,verts,look["shirt"],(.034,.044,.064))
        groups={k:o.vertex_groups.new(name=k) for k in specs}
        for i,v in enumerate(verts):
            for k,w in weights(v,part):groups[k].add([i],w,"REPLACE")
        mod=o.modifiers.new("Anatomical deformation","ARMATURE");mod.object=rig;mod.use_deform_preserve_volume=True
        if part in {"head","hands","garment","hair","eye_l","eye_r"}:
            sub=o.modifiers.new("Smooth anatomical surface","SUBSURF")
            sub.subdivision_type="CATMULL_CLARK";sub.levels=1;sub.render_levels=2 if part=="head" else 1
        o["entity_id"]=eid;o["entity_role"]="rigged"
        return o
    from character_detail import tailoring,groom,brows,curls,shirt_hem
    for part,m in data["meshes"].items():
        mats=[cloth,pants,shoes,collar,sole] if part=="garment" else [eye] if part.startswith("eye") else [hair] if part=="hair" or part.startswith("lashes") else [skin]
        verts=[face(p) if part not in {"garment","hands"} else xyz(p) for p in m["v"]]
        if part=="garment":verts=tailoring(verts,m["f"])
        o=mesh(part,verts,m["f"],mats)
        if part in {"head","hands"}:assign_uv(o.data,part)
        if part=="garment":
            hv,hf=shirt_hem(verts,m["f"])
            if hf:mesh("garment_hem",hv,hf,[collar])
        if part=="hands":curls(o,rig,verts);o["grip_mesh"]=True
        if part=="hair":groom(eid,verts,m["f"],mesh,hair)
        elif part=="head":brows(eid,verts,m["f"],j,mesh,hair)
    # The actual eye spheres get iris/pupil geometry anchored to the head.
    for side in ("l","r"):
        center=j[side+"-eye"]
        for name,radius,depth,ma in (("iris",.0061,.0141,iris),("pupil",.0028,.0153,pupil)):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=16,ring_count=8,location=origin)
            temp=bpy.context.object
            vv=[tuple(center+Vector((v.co.x*radius,-depth+v.co.y*.002,v.co.z*radius))) for v in temp.data.vertices]
            ff=[tuple(p.vertices) for p in temp.data.polygons]
            bpy.data.objects.remove(temp,do_unlink=True)
            mesh(side+"_"+name,vv,ff,[ma])
    # Lightweight, head-weighted frames. Build the rims around anatomical eye anchors.
    if eid in {"scientist","researcher","engineer","analyst"}:
        metal=paint("Graphite eyewear metal",(.018,.032,.041),.24,.56)
        def tube(points,r):
            verts=[];faces=[]
            for i,point in enumerate(points):
                tangent=(points[min(i+1,len(points)-1)]-points[max(i-1,0)]).normalized()
                normal=tangent.orthogonal().normalized() if not i else tangent.cross(binormal).normalized()
                binormal=normal.cross(tangent).normalized()
                for k in range(8):
                    t=k*math.pi/4
                    verts.append(tuple(point+r*(normal*math.cos(t)+binormal*math.sin(t))))
                    if i:
                        a=i*8+k;b=i*8+(k+1)%8
                        faces.append((a-8,b-8,b,a))
            mesh("spectacles",verts,faces,[metal])
        for side,sign in (("l",1),("r",-1)):
            center=j[side+"-eye"]+Vector((sign*.003,-.027,0))
            tube([center+Vector((.031*math.cos(k*math.pi/24),0,.021*math.sin(k*math.pi/24))) for k in range(49)],.0022)
            tube([center+Vector((sign*.031,0,.004)),center+Vector((sign*.045,.043,.004)),
                  center+Vector((sign*.048,.125,.002))],.002)
        tube([Vector((x,-.158,.004+j["l-eye"].z)) for x in (-.007,.007)],.002)
    # Apply a stable neutral rest pose immediately instead of exposing A-pose.
    pose(rig,origin,0,None,None)
    return rig


def pose(rig,origin,frame,action,target,*,walking=None,engagement=None):
    """Solve arms against an actual narrated target; hold feet on the floor.

    Native deformation is computed at absolute frames, independent of order.
    No locomotion is invented when the script describes a digital transfer.
    """
    from mathutils import Matrix,Vector,Quaternion
    from character_detail import hand_axes
    bones=rig.data.bones;poses={}
    amp=envelope(frame,action) if engagement is None else engagement
    shift=Vector((walking["sway"],0,-.010-walking["bob"])) if walking else Vector((0,0,-.010+.002*math.sin(frame/24*2.4)))
    # Rig and skinned meshes share the same world yaw. Solve in local
    # anatomical space so the wrist aims at the actual screen surface.
    local_target=(Matrix.Rotation(-rig.rotation_euler.z,3,"Z")@(Vector(target)-Vector(origin))) if target is not None else None
    def reset(name,head=None,tail=None,twist=0):
        b=bones[name];a=b.head_local;z=b.tail_local
        hd=Vector(head) if head is not None else a
        tl=Vector(tail) if tail is not None else z
        q=(z-a).normalized().rotation_difference((tl-hd).normalized())
        if twist:q=Quaternion((tl-hd).normalized(),twist)@q
        desired=Matrix.Translation(hd)@q.to_matrix().to_4x4()@Matrix.Translation(-a)@b.matrix_local
        if b.parent:
            rel=b.parent.matrix_local.inverted()@b.matrix_local
            basis=rel.inverted()@poses[b.parent.name].inverted()@desired
        else:basis=b.matrix_local.inverted()@desired
        rig.pose.bones[name].matrix_basis=basis
        poses[name]=desired
    torso=bones["torso"];lean=Vector((walking["sway"]*.50,-.022*math.sin(math.pi*walking["phase"]),0)) if walking else Vector((0,0,0))
    twist=walking["twist"] if walking else .008*math.sin(frame/24*1.2)
    reset("torso",torso.head_local+shift,torso.tail_local+shift+lean,twist=twist)
    # Head follows the subject, with a restrained look toward the target.
    b=bones["head"];head=b.head_local+shift+lean;tail=b.tail_local+shift+lean
    # Small neck adjustment between actions, evaluated from the absolute clock.
    phase=frame/24
    idle=Vector((.002*math.sin(phase*1.5),-.003*(1+math.sin(phase*2.1)),0))
    tail+=idle
    if target is not None:
        delta=local_target-head
        yaw=max(-.43,min(.43,math.atan2(delta.x,max(.15,-delta.y))))*amp
        tail=head+Matrix.Rotation(yaw,3,"Z")@(tail-head)+Vector((.018*amp*math.sin(yaw),-.018*amp,-.005*amp))
        reset("head",head,tail,twist=yaw*.55)
    else:reset("head",head,tail,twist=.028*math.sin(phase*1.16))
    grip_values={"l":0.,"r":0.}
    for side in ("l","r"):
        k=side+"-";sign=1 if side=="l" else -1
        shoulder=bones[k+"upper"].head_local+shift+lean+Vector((0,sign*twist*.15,0));elbow=bones[k+"fore"].head_local+shift+lean;wrist=bones[k+"hand"].head_local+shift+lean
        a=(elbow-shoulder).length;b=(wrist-elbow).length
        neutral=shoulder+Vector((sign*.055,-.07,-(a+b)*.96))
        neutral.y+=.009*math.sin(phase*1.7+sign)+(sign*walking["arm"] if walking else 0.)
        # Choose the nearer hand, never reach through the torso.
        dest=neutral;aim_goal=None;gripping=False
        if target is not None and amp:
            goal=local_target
            use=goal.x*sign>=-.025
            if use:
                if (goal-shoulder).length<=a+b+bones[k+"hand"].length+.012 and action["kind"] in {"tap","scan","verify","open","compare","close","install","remove","rotate","move","record","process","press","lift","place","hold"}:
                    # Reserve the actual hand length so the hand approaches
                    # the control instead of the wrist intersecting the device.
                    gripping=action["kind"]=="hold"
                    approach=(goal-shoulder).normalized()
                    hand_goal=goal-approach*bones[k+"hand"].length
                    dest=neutral.lerp(hand_goal,amp);aim_goal=goal
                    if gripping:grip_values[side]=amp*.30
                else:
                    # A distant server is addressed with a gesture, not a false touch.
                    v=goal-shoulder
                    if v.length>.001:
                        gesture=shoulder+v.normalized()*.30+Vector((0,-.23,-.09))
                        dest=neutral.lerp(gesture,amp)
        elbow,wrist,_=solve_two_bone(tuple(shoulder),tuple(dest),a,b,(sign*.48,.25,-.9))
        elbow,wrist=Vector(elbow),Vector(wrist)
        reset(k+"upper",shoulder,elbow);reset(k+"fore",elbow,wrist)
        direction=(wrist-elbow).normalized()
        if aim_goal is not None and (aim_goal-wrist).length>.001:
            direction=direction.lerp((aim_goal-wrist).normalized(),amp).normalized()
        twist_hand=0.
        if gripping:
            u,_,palm=hand_axes(bones[k+"hand"])
            current=u.rotation_difference(direction)@palm
            inward=Vector((-sign,0,0));inward-=direction*inward.dot(direction)
            if inward.length>.001:
                inward.normalize()
                twist_hand=max(-.22,min(.22,math.atan2(direction.dot(current.cross(inward)),current.dot(inward))))*amp
        reset(k+"hand",wrist,wrist+direction*bones[k+"hand"].length,twist_hand)
        # Narrower natural standing stance and continuous hip/knee/ankle IK.
        # Same foot rest targets at walk boundaries prevent a one-frame snap.
        h=bones[k+"thigh"].head_local+shift;kn=bones[k+"shin"].head_local;ank=bones[k+"foot"].head_local
        hip0=bones[k+"thigh"].head_local
        dest=ank+Vector((-sign*.045,0,0))
        if walking:dest+=Vector(walking["feet"][side])
        knee,foot,_=solve_two_bone(tuple(h),tuple(dest),(kn-hip0).length,(ank-kn).length,(0,-1,0))
        knee,foot=Vector(knee),Vector(foot)
        reset(k+"thigh",h,knee);reset(k+"shin",knee,foot)
        direction=bones[k+"foot"].tail_local-ank
        if walking:direction=Matrix.Rotation(walking["pitch"][side],3,"X")@direction
        reset(k+"foot",foot,foot+direction)
    rig["grip_l"]=grip_values["l"];rig["grip_r"]=grip_values["r"]
    return amp


def animate(world,frame,states):
    import bpy
    from mathutils import Vector
    from narrative_world import position,contact_point
    from character_motion import gait,grasp
    actors={e["id"]:e for e in world["entities"]}
    for rig in (o for o in bpy.context.scene.objects if o.get("human_entity")):
        eid=rig["human_entity"];e=actors[eid];state=states[eid]
        origin=position(world,e,frame) if world.get("adaptive") else e["position"]
        rig.location=origin;rig.rotation_euler.z=e.get("yaw",0.)
        a=next((a for a in reversed(world["actions"]) if a["frame"]<=frame<=a["end"] and eid in (a["actor"],a["target"])
                 and a["kind"] in {"send","confirm","scan","open","verify","compare","tap","record","process","close","install","remove","rotate","move","press","lift","place"}),None)
        target=None
        if a:
            other=a["target"] if a["actor"]==eid else a["actor"]
            if other!=eid:
                other=actors[other]
                target=contact_point(world,other,frame,a["kind"]) if a.get("contact") else Vector(other["position"])+Vector((0,-.15,.70 if other["kind"] in {"phone","laptop","tablet"} else 1.05))
        engagement=None
        # Keep the same hand on a held asset across clauses and camera cuts.
        if world.get("adaptive"):
            held=next(((obj,grasp(world,obj,frame)) for obj in actors.values() if obj.get("handled_by")==eid
                       and obj.get("grasp_track") and grasp(world,obj,frame)["engagement"]>0),None)
            if held:
                obj,hold=held
                target=contact_point(world,obj,frame,"hold");a={"kind":"hold","frame":frame,"end":frame+1}
                engagement=hold["engagement"]
        pose(rig,origin,frame,a,target,walking=gait(world,e,frame) if world.get("adaptive") else None,engagement=engagement)
        # Independent left/right native finger deformation, following the
        # persistent grip instead of freezing open hands through every action.
        for o in bpy.context.scene.objects:
            if o.get("entity_id")==eid and o.get("grip_mesh"):
                keys=o.data.shape_keys.key_blocks
                for side in ("l","r"):keys[side+"-grip"].value=rig.get("grip_"+side,0.)
        if not state["visible"]:rig.location.z-=15


def motion_report(rows):
    """Confirm actual evaluated wrist movement and no foot skating at key frames."""
    groups={}
    for row in rows:
        for human in row.get("human_joints",[]):
            groups.setdefault((row["action_id"],human["entity"]),{})[row["frame"]]=human["joints"]
    report=[]
    for (action,eid),frames in groups.items():
        if len(frames)<3:continue
        poses=[frames[k] for k in sorted(frames)]
        baseline=poses[0]
        wrist=max(math.dist(baseline[k],p[k]) for p in poses for k in ("l-hand","r-hand"))
        feet=max(math.dist(baseline[k],p[k]) for p in poses for k in ("l-foot","r-foot"))
        report.append(dict(action_id=action,entity=eid,wrist_displacement_m=round(wrist,4),
                           foot_drift_m=round(feet,5),passed=wrist>.025 and feet<.005))
    return dict(passed=bool(report) and all(r["passed"] for r in report),actions=report)

"""python screen_regression.py /tmp/check then blender -b --python-exit-code 1 -P screen_regression.py -- /tmp/check"""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))


def render(root):
    import bpy
    from real_world_scene import box,cylinder,paint,aim
    import cinematic_stage,entity_scene
    from cinematic_finish import world_camera
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.render.engine="CYCLES"
    scene.cycles.samples=2
    scene.cycles.max_bounces=2
    scene.cycles.use_denoising=False
    scene.render.use_persistent_data=True
    scene.render.resolution_x=216
    scene.render.resolution_y=384
    bpy.ops.object.camera_add()
    cam=scene.camera=bpy.context.object
    theme="midnight teal"
    cinematic_stage.lights(scene,theme,aim)
    for i,(lines,result,e,plan) in enumerate(json.loads((root/"cases.json").read_text())):
        world=dict(adaptive=True,entities=[e],actions=[])
        if not i:
            entity_scene.build(world,box,cylinder,paint)
            base=[(o,o.location.copy()) for o in scene.objects if o.type=="MESH"]
        for j,s in enumerate(plan):
            f=s["stop"]-1 if j else round(24*s["display_cue"]["at"])
            entity_scene.animate(world,s,f,base)
            d=world_camera(world,s,f,theme)
            cam.location=d["location"]
            cam.data.lens=d["lens"]
            aim(cam,d["target"])
            cinematic_stage.light_pose(scene,d,aim)
            scene.render.filepath=str(root/f"{i:03}-{j}.png")
            bpy.ops.render.render(write_still=True)




def verify(root):
    """Classify visible feedback in the screen region independently of Blender metadata."""
    import numpy as np
    from PIL import Image
    cases=json.loads((root/"cases.json").read_text())
    if len({tuple(row[0]) for row in cases})<100:
        raise ValueError("Too few different scripts")
    for i,(lines,result,_,_) in enumerate(cases):
        before,after=[np.asarray(Image.open(root/f"{i:03}-{j}.png"),dtype=float)[:,:,:3] for j in range(2)]
        if result=="light":
            def red(a):
                r,g,b=a[227:262,50:95].transpose(2,0,1)
                return ((r>145)&(r>g*1.6)&(r>b*1.4)).sum()
            ok=red(after)>red(before)+80
        else:
            r,g,b=after[236:253,110:170].transpose(2,0,1)
            error=((r>140)&(r>g*1.35)).sum()>35
            pending=((r>135)&(g>95)&(r>b*1.35)).sum()>25
            success=((g>145)&(g>r*1.1)&(b>120)).sum()>120
            ok=error if result=="error" else not error and (pending if result in {"pause","busy"} else success and not pending)
        if not ok or np.abs(after-before).mean()<4:
            raise ValueError(f"Unexpected visible feedback for {lines} ({result})")
    print(len(cases),"rendered pairs verified")


if __name__=="__main__":
    root=Path(sys.argv[-1]).resolve()
    root.mkdir(exist_ok=True)
    if "--" in sys.argv:
        render(root)
    elif "--verify" in sys.argv:
        verify(root)
    else:
        from test_native_screen import cases,prepare
        (root/"cases.json").write_text(json.dumps([[l,r,*prepare(l)] for l,r in cases()]))

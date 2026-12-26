"""Run with Python, then blender -b --python-exit-code 1 -P hinge_proof.py."""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
root=Path("actor-proof")
root.mkdir(exist_ok=True)
try:
    import bpy
except ImportError:
    from test_actor_direction import sample,assign_cuts,compile_episode,compile_world,case_recipe
    def infer(prompt,seed,schema):
        if "entities" in schema["properties"]:
            return {"entities":[{"name":"sensor case","role":"custom"}]}
        return case_recipe()
    shots=assign_cuts(compile_episode(sample(["The sensor case opens","The sensor case closes"]),{},infer))
    world=compile_world(shots,24)["episode"]
    (root/"case.json").write_text(json.dumps([world,shots]))
else:
    from real_world_scene import box,cylinder,paint,aim
    import entity_scene,cinematic_stage
    from cinematic_finish import world_camera
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.render.engine="CYCLES"
    scene.cycles.samples=6
    scene.cycles.use_denoising=False
    scene.render.resolution_x=216
    scene.render.resolution_y=384
    bpy.ops.object.camera_add()
    cam=scene.camera=bpy.context.object
    theme="warm copper"
    cinematic_stage.lights(scene,theme,aim)
    world,shots=json.loads((root/"case.json").read_text())
    entity_scene.build(world,box,cylinder,paint)
    base=[(o,o.location.copy()) for o in scene.objects if o.type=="MESH"]
    lid=next(o for o,_ in base if o.get("component_index")==3)
    fixed=next(o for o,_ in base if "designed component 0" in o.name)
    assert abs(min((fixed.matrix_basis@v.co).z for v in fixed.data.vertices)-world["entities"][0]["position"][2])<.001
    anchor=fixed.location.copy()
    initial=lid.location.copy()
    for f in (0,30,80,30):
        s=shots[int(f>=shots[1]["first"])]
        entity_scene.animate(world,s,f,base)
        assert (fixed.location-anchor).length<.001
        if f==30:assert lid.location.z>initial.z+.1
        else:assert (lid.location-initial).length<.001
        d=world_camera(world,s,f,theme)
        cam.location=d["location"]
        cam.data.lens=d["lens"]
        aim(cam,d["target"])
        cinematic_stage.light_pose(scene,d,aim)
        scene.render.filepath=str((root/f"case-{f}.png").resolve())
        bpy.ops.render.render(write_still=True)

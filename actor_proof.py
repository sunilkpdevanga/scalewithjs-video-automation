"""Generate a fixture with Python, then run this file with Blender -b -P."""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
root=Path("actor-proof")
root.mkdir(exist_ok=True)
try:
    import bpy
except ImportError:
    from test_adaptive_storyboard import sample,compile_episode,assign_cuts,compile_world
    shots=assign_cuts(compile_episode(sample(["A scientist carefully scans the chip"]),{}))
    world=compile_world(shots,24)["episode"]
    (root/"fixture.json").write_text(json.dumps([world,shots]))
else:
    import entity_scene,cinematic_stage
    from cinematic_finish import world_camera
    from real_world_scene import box,cylinder,paint,aim
    world,shots=json.loads((root/"fixture.json").read_text())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.render.engine="CYCLES"
    scene.cycles.samples=10
    scene.cycles.max_bounces=3
    scene.cycles.use_denoising=False
    scene.render.resolution_x=270
    scene.render.resolution_y=480
    bpy.ops.object.camera_add()
    cam=scene.camera=bpy.context.object
    theme="midnight teal"
    cinematic_stage.lights(scene,theme,aim)
    entity_scene.build(world,box,cylinder,paint)
    from environment_finish import refine_materials
    refine_materials()
    base=[(o,o.location.copy()) for o in scene.objects if o.type=="MESH"]
    for frame in [0,20,23,40]:
        shot=shots[0]
        entity_scene.animate(world,shot,frame,base)
        d=world_camera(world,shot,frame,theme)
        cam.location=d["location"]
        cam.data.lens=d["lens"]
        cam.data.dof.use_dof=True
        cam.data.dof.focus_distance=d["distance"]
        cam.data.dof.aperture_fstop=d["aperture"]
        aim(cam,d["target"])
        cinematic_stage.light_pose(scene,d,aim)
        cinematic_stage.visibility(base,set(d["entities"]))
        scene.render.filepath=str((root/f"{frame}.png").resolve())
        bpy.ops.render.render(write_still=True)
    # Seek a custom assembly backwards. Its previous turn must survive a later move.
    import adaptive_geometry
    from mathutils import Vector
    obj=box("proof component",(.3,0,0),(.1,.1,.1),paint("proof",(.1,.2,.3)))
    obj["entity_role"]="adaptive_custom"
    actions=[dict(frame=i*10,end=i*10+8,actor="device",target="device",kind=k)
             for i,k in enumerate(["rotate","move","restore"])]
    for f,expected in [(28,(.3,0,0)),(18,(.18,.3,0)),(8,(0,.3,0)),(18,(.18,.3,0))]:
        adaptive_geometry.animate(obj,Vector((.3,0,0)),dict(id="device",position=(0,0,0)),
            dict(actions=actions),{"device":{"visible":True}},[],f)
        assert (obj.location-Vector(expected)).length<.001
    print("Custom assembly seek passed")

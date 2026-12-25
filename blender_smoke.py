"""Native Cycles smoke render, no external assets or paid services."""
import bpy
import tempfile
from pathlib import Path
bpy.ops.wm.read_factory_settings(use_empty=False)
scene=bpy.context.scene
scene.render.engine="CYCLES"
scene.cycles.device="CPU"
scene.cycles.samples=4
scene.cycles.use_denoising=getattr(bpy.app.build_options,"openimagedenoise",False)
scene.render.resolution_x=96
scene.render.resolution_y=96
scene.render.resolution_percentage=100
scene.render.image_settings.file_format="PNG"
with tempfile.TemporaryDirectory() as folder:
    path=Path(folder)/"smoke.png"
    scene.render.filepath=str(path)
    bpy.ops.render.render(write_still=True)
    if not path.is_file() or path.stat().st_size<100:
        raise RuntimeError("Native Blender render failed")
    image=bpy.data.images.load(str(path))
    if tuple(image.size)!=(96,96):
        raise RuntimeError("Unexpected render dimensions")
    print("Native CPU Cycles render verified")

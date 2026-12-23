"""Bake evaluated Blender triangles once and stream per-frame transforms."""
from array import array

def bake(b, root, cfg, pose, cam):
    b.context.view_layer.update()
    deps = b.context.evaluated_depsgraph_get()
    objects = [o for o in b.context.scene.objects if o.type=='MESH']
    materials = ['Obsidian','Titanium','Hit','Miss','Shared','Disk']
    with (root/'model.bin').open('wb') as f:
        array('i',[len(objects)]).tofile(f)
        for o in objects:
            mesh = o.evaluated_get(deps).data
            mesh.calc_loop_triangles()
            array('i',[len(mesh.loop_triangles)]).tofile(f)
            a = array('f')
            for tri in mesh.loop_triangles:
                for v in tri.vertices:
                    a.extend(mesh.vertices[v].co)
                a.extend(tri.normal)
            a.tofile(f)
        for frame,index,u,t in cfg['frames']:
            pose(index,u,t)
            a = array('f',[*cam.location,cam.data.lens,t,index,u])
            for row in cam.rotation_euler.to_matrix().transposed():
                a.extend(row)
            for o in objects:
                a.extend([*o.location,0 if o.hide_render else o.scale.x,
                          materials.index(o.data.materials[0].name)])
            a.tofile(f)

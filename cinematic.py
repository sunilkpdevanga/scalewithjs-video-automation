"""Blender background renderer. Coordinates run from clients (-Y) to storage (+Y)."""
import bpy as b
from mathutils import Vector
import json, math, random, sys
from pathlib import Path

root = Path(sys.argv[-1]).resolve()
cfg = json.loads((root/'shots.json').read_text())
b.ops.wm.read_factory_settings(use_empty=True)
s = b.context.scene
s.render.engine = 'CYCLES'
s.cycles.samples = cfg['samples']
s.cycles.max_bounces = 3
s.cycles.use_denoising = False
s.render.use_persistent_data = True
s.render.resolution_x = cfg['width']
s.render.resolution_y = cfg['width']*16//9
s.render.resolution_percentage = 100
s.render.image_settings.file_format = 'PNG'
s.world = b.data.worlds.new('Midnight')
s.world.color = (.022,.04,.08)
rng = random.Random(42)

def material(name, rgb, power=0):
    m = b.data.materials.new(name)
    m.use_nodes = True
    node = m.node_tree.nodes.get('Principled BSDF')
    node.inputs['Base Color'].default_value = (*rgb,1)
    node.inputs['Metallic'].default_value = .68
    node.inputs['Roughness'].default_value = .27
    if power:
        node.inputs['Emission Color'].default_value = (*rgb,1)
        node.inputs['Emission Strength'].default_value = power
    return m

steel = material('Titanium',(.16,.23,.32))
dark = material('Obsidian',(.026,.049,.085))
blue = material('Hit',(.015,.63,1),4)
red = material('Miss',(1,.052,.009),5)
mint = material('Shared',(.04,1,.46),4)
gold = material('Disk',(1,.42,.065),3)

cache = {}
def shape(pos, size, mat, kind='box', bevel=.035):
    key = (size,kind,bevel,mat.name)
    if key in cache:
        o = cache[key].copy()
        o.data = o.data.copy()
        s.collection.objects.link(o)
        o.location = pos
        return o
    if kind == 'box':
        b.ops.mesh.primitive_cube_add(size=1, location=pos)
    elif kind == 'disk':
        b.ops.mesh.primitive_cylinder_add(vertices=64, radius=.5, depth=1, location=pos)
    else:
        b.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=.5,location=pos)
    o = b.context.object
    o.scale = size
    b.ops.object.transform_apply(location=False,rotation=False,scale=True)
    o.data.materials.append(mat)
    if bevel and kind != 'dot':
        mod = o.modifiers.new('Edge highlights','BEVEL')
        mod.width = bevel
        mod.segments = 3
    cache[key] = o
    return o

def aim(o,target):
    o.rotation_euler = (Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()

for pos, color, power, size in [
    ((-4,-3,7),(.48,.78,1),950,5),((3,5,5),(1,.36,.12),1250,3),
    ((4,-1,3),(.12,.39,1),520,2)]:
    b.ops.object.light_add(type='AREA',location=pos)
    light = b.context.object
    light.data.color,light.data.energy,light.data.size = color,power,size
    aim(light,(0,0,1))
b.ops.object.camera_add()
cam = s.camera = b.context.object
cam.data.lens = 47
cam.data.dof.use_dof = True
cam.data.dof.aperture_fstop = 2.2
shape((0,0,-.15),(80,80,.3),dark)
for x in [-4,4]:
    for y in range(3,12,2):
        shape((x,y,2), (1.6,1.8,4),steel)
        for i in range(10):
            shape((x*.795,y,.24+i*.39),(.05,1.62,.30),dark,bevel=.012)
            shape((x*.785,y+.55,.24+i*.39),(.04,.25,.045),blue,bevel=0)
for i in range(4):
    shape((0,2.35,.35+i*.67),(2.1,2.1,.63),steel,'disk')
    shape((0,2.35,.57+i*.67),(2.13,2.13,.055),gold,'disk')
strips = []
for i in range(3):
    shape((0,-.65,.32+i*.52),(2.35,1.55,.49),steel)
    shape((0,-1.43,.32+i*.52),(2.19,.05,.36),dark)
    strips.append(shape((0,-1.47,.32+i*.52),(1.85,.03,.065),blue))
for i in range(-3,4):
    shape((i*.63,-4,.05),(.035,5,.05),steel,bevel=0)
packets = [shape((0,0,0),(.14,.32,.14),blue) for _ in range(42)]
dust = [(shape((0,0,0),(.022,)*3,gold,'dot'),rng.uniform(-3,3),
         rng.uniform(-4,5),rng.random()*5) for _ in range(58)]
s.use_nodes = True
tree = s.node_tree
glow = tree.nodes.new('CompositorNodeGlare')
glow.glare_type = 'FOG_GLOW'
glow.quality = 'HIGH'
glow.size = 6
tree.links.new(tree.nodes.get('Render Layers').outputs[0],glow.inputs[0])
tree.links.new(glow.outputs[0],tree.nodes.get('Composite').inputs[0])

def pose(index,u,t):
    state = [blue,blue,red,red,mint,mint][index]
    for strip in strips:
        strip.data.materials[0] = state
    for j,o in enumerate(packets):
        lane = j%7-3
        phase = (t*.45+j//7/6+abs(lane)*.027)%1
        outbound = index >= 2 and phase>.59
        o.hide_render = outbound and index>=4 and (lane!=0 or j//7!=0)
        y = -5.6+phase*(7 if index>=2 else 4.1)
        x = lane*.63*min(1,max(.14,(-y-.45)/2))
        o.location = (x,y,.55+(1.65*math.exp(-((y+.55)/1.95)**2) if index>=2 else 0))
        o.data.materials[0] = state if outbound else blue
    for o,x,y,z in dust:
        o.location = (x+.13*math.sin(t+z),y,(z+t*.21)%5)
    angle,height,radius,focus = [
        (-.52,6,10,0),(.33,3.2,8,-.7),(-.28,8,7,0),
        (.87,4,7,1.65),(-.7,9,7,0),(.17,5,10,0)][index]
    ease = u*u*(3-2*u)
    angle += (ease-.5)*.53
    radius -= 1.1*ease
    target = Vector((0,focus,1))
    cam.location = (radius*math.sin(angle),focus-radius*math.cos(angle),height+.5-u)
    aim(cam,target)
    cam.data.dof.focus_distance = (cam.location-target).length

for frame,index,u,t in cfg['frames']:
    pose(index,u,t)
    s.render.filepath = str(root/f'{frame:05}.png')
    b.ops.render.render(write_still=True)

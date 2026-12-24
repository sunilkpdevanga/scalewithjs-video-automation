"""Blender scene plates for the objects named in a news episode."""
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector


def paint(name, rgb, roughness=.45, metal=0):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*rgb, 1)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metal
    return material


def box(name, loc, size, material, bevel=.04):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    rounded = obj.modifiers.new("Soft edges", "BEVEL")
    rounded.width = bevel
    rounded.segments = 3
    obj.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")
    return obj


def cylinder(name, loc, radius, depth, material, rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius, depth=depth,
                                      location=loc, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(material)
    return obj


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def render(prop, width, output):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = False
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    scene.render.resolution_x = width
    scene.render.resolution_y = width * 16 // 9
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.world = bpy.data.worlds.new("Sky fill")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (.25,.37,.55,1)
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = .27

    asphalt = paint("Asphalt", (.035,.043,.046), .73)
    concrete = paint("Concrete", (.27,.29,.31), .82)
    black = paint("Charcoal", (.018,.024,.038), .42)
    silver = paint("Brushed metal", (.36,.39,.46), .28, .7)
    glass = paint("Reflective glass", (.025,.12,.20), .16, .35)
    blue = paint("Enamel paint", (.025,.20,.32), .27, .38)
    warm = paint("Warm accent", (.93,.50,.12), .37)
    green = paint("Leaves", (.08,.23,.069), .8)
    white = paint("Painted lines", (.82,.86,.81), .51)
    indoor = prop in {"phone","money","power"}
    box("Surface", (0,0,-.16), (26,26,.3), concrete if indoor else asphalt)

    if indoor:
        box("Worktop", (0,0,.12), (7,6,.24), black)
        for x in (-3.5, 3.5):
            box("Studio wall", (x,3,1.1), (3,.2,2.8), concrete)
    else:
        for side in (-1,1):
            box("Pavement", (side*2.5,0,.06), (1.35,20,.15), concrete)
            for n in range(5):
                x,y = side*(3.7+n%2*.6), 2.2+n*1.65
                h = 2.3+(n%3)*.65
                box("Street frontage", (x,y,h/2), (1.35,1.3,h), concrete)
                for floor in range(2):
                    box("Window", (x,y-.662,.8+floor*.58), (.85,.035,.32), glass)
        for y in range(-6,8,2):
            box("Lane marking", (0,y,.005), (.055,.85,.012), white, .005)

    if prop == "vehicle":
        box("Car body", (0,0,.49), (1.35,2.5,.51), blue, .13)
        box("Cabin glass", (0,.13,.92), (1.07,1.24,.42), glass, .14)
        for x in (-.64,.64):
            for y in (-.78,.78):
                cylinder("Tyre", (x,y,.32), .28,.16,black,(0,math.pi/2,0))
                cylinder("Hub", (x*1.13,y,.32), .15,.04,silver,(0,math.pi/2,0))
            box("Headlight", (x*.78,-1.25,.57), (.30,.035,.15), white)
    elif prop == "building":
        box("Facade", (0,0,1.36), (2.1,1.45,2.7), concrete)
        box("Entrance", (0,-.746,.52), (.57,.05,1.04), glass)
        for x in (-.72,0,.72):
            for z in (1.32,1.91,2.48):
                box("Window panel", (x,-.75,z), (.45,.06,.37), glass)
    elif prop == "water":
        reflection = paint("Wet surface", (.045,.12,.16), .10, .45)
        for x,y,r in ((0,0,.8),(.5,.35,.59),(-.5,.3,.41)):
            cylinder("Standing water", (x,y,.023), r,.02,reflection)
        box("Drain frame", (1,.65,.015), (.55,.63,.06), silver)
        for n in range(5):
            box("Drain slots", (1,.42+n*.11,.049), (.45,.047,.017), black)
    elif prop == "road":
        for x in (-1.55,1.55):
            for y in (-.8,.8):
                box("Road barrier", (x,y,.30), (.63,.16,.58), white)
                box("Reflective stripe", (x,y-.089,.33), (.55,.026,.14), warm)
    elif prop == "nature":
        for x,y,height in ((0,0,1.05),(.8,1.15,1.25),(-.8,.7,.86)):
            cylinder("Tree trunk",(x,y,height*.46),.09,height*.92,warm)
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=.54, location=(x,y,height))
            bpy.context.object.data.materials.append(green)
    elif prop == "phone":
        box("Phone chassis", (0,0,.38), (1.03,1.92,.21), silver,.095)
        box("Screen glass", (0,0,.49), (.95,1.83,.055), glass,.079)
        for y in (-.48,-.16,.16,.48):
            box("Screen content", (0,y,.522), (.68,.16,.012), blue,.021)
    elif prop == "money":
        for x,y,count in ((-.48,-.15,4),(.12,.22,7),(.55,-.32,2)):
            for n in range(count):
                cylinder("Coin", (x,y,.26+n*.055), .31,.048,warm)
                cylinder("Coin relief", (x,y,.286+n*.055), .23,.009,silver)
    elif prop == "power":
        box("Power unit", (0,0,.61), (1.28,.91,.73), blue,.085)
        box("Control panel", (0,-.47,.70), (.76,.04,.30), glass)
        for x in (-.31,0,.31):
            cylinder("Terminal", (x,0,1.06), .095,.19,silver)
    else:
        raise ValueError("Unsupported real-world scene")

    for name, position, energy, color, size in (
        ("Key", (-3,-4,6), 850, (1,.83,.69), 4),
        ("Fill", (3,-1,4), 500, (.58,.75,1), 3),
        ("Rim", (1,4,5), 1000, (.73,.87,1), 3),
    ):
        data = bpy.data.lights.new(name, type="AREA")
        data.energy, data.color, data.shape, data.size = energy, color, "DISK", size
        light = bpy.data.objects.new(name, data)
        scene.collection.objects.link(light)
        light.location = position
        aim(light, (0,0,.4))

    camera_data = bpy.data.cameras.new("Portrait lens")
    camera_data.lens = 43
    camera = bpy.data.objects.new("Camera", camera_data)
    scene.collection.objects.link(camera)
    camera.location = (2.6,-4.3,3.7) if indoor else (3.2,-5.7,3.1)
    aim(camera, (0,.1,.7 if prop == "building" else .36))
    camera_data.dof.use_dof = True
    camera_data.dof.focus_distance = (camera.location-Vector((0,0,.48))).length
    camera_data.dof.aperture_fstop = 5.6
    scene.camera = camera
    scene.render.filepath = str(Path(output).resolve())
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    prop, width, output = sys.argv[sys.argv.index("--")+1:]
    render(prop, int(width), output)

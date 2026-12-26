"""Procedural, physically grounded set dressing and material variation.

All textures are generated from native shader nodes; no image service or
extra dependency. Scenery remains outside the interactive actor corridor.
"""
import math


def refine_materials():
    import bpy
    for material in bpy.data.materials:
        if not material.use_nodes:continue
        shader=material.node_tree.nodes.get("Principled BSDF")
        if not shader:continue
        name=material.name.lower()
        target=("floor" in name or "concrete" in name or "asphalt" in name or
                "plaster" in name or "wood" in name or "architectural panel" in name or
                "workstation" in name or "metal" in name or "titanium" in name)
        if not target or shader.inputs["Base Color"].is_linked:continue
        rgb=tuple(shader.inputs["Base Color"].default_value[:3])
        nodes,links=material.node_tree.nodes,material.node_tree.links
        tex=nodes.new("ShaderNodeTexCoord")
        noise=nodes.new("ShaderNodeTexNoise");noise.inputs["Scale"].default_value=5 if "wood" in name else 14
        noise.inputs["Detail"].default_value=3
        if "wood" in name:
            scale=nodes.new("ShaderNodeVectorMath");scale.operation="MULTIPLY";scale.inputs[1].default_value=(.30,12,2)
            links.new(tex.outputs["Object"],scale.inputs[0]);links.new(scale.outputs[0],noise.inputs["Vector"])
        else:links.new(tex.outputs["Object"],noise.inputs["Vector"])
        ramp=nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color=(*tuple(max(.005,v*(.89 if "plaster" in name else .84)) for v in rgb),1)
        ramp.color_ramp.elements[1].color=(*tuple(min(1,v*(1.08 if "plaster" in name else 1.13)+.007) for v in rgb),1)
        links.new(noise.outputs["Fac"],ramp.inputs[0])
        if "floor" in name:
            # A real floor grid in world coordinates, visible under grazing light.
            brick=nodes.new("ShaderNodeTexBrick")
            wood="wood" in name
            brick.inputs["Scale"].default_value=1.0 if wood else 1.8
            brick.inputs["Brick Width"].default_value=1.8 if wood else .9
            brick.inputs["Row Height"].default_value=.20 if wood else .9
            brick.inputs["Mortar Size"].default_value=.003 if wood else .012
            brick.inputs["Mortar Smooth"].default_value=.001 if wood else .002
            brick.offset=.5 if wood else 0
            brick.inputs["Mortar"].default_value=(*tuple(max(.008,v*.45) for v in rgb),1)
            brick.inputs["Color1"].default_value=(*tuple(min(1,v*1.13+.009) for v in rgb),1)
            brick.inputs["Color2"].default_value=(*tuple(max(.008,v*.86) for v in rgb),1)
            links.new(tex.outputs["Object"],brick.inputs["Vector"])
            mix=nodes.new("ShaderNodeMixRGB");mix.blend_type="MULTIPLY";mix.inputs[0].default_value=.30
            links.new(brick.outputs["Color"],mix.inputs[1]);links.new(ramp.outputs["Color"],mix.inputs[2])
            links.new(mix.outputs[0],shader.inputs["Base Color"])
            bump=nodes.new("ShaderNodeBump");bump.invert=True
            bump.inputs["Strength"].default_value=.32;bump.inputs["Distance"].default_value=.006
            links.new(brick.outputs["Fac"],bump.inputs["Height"])
            previous=shader.inputs["Normal"]
            if previous.is_linked:links.new(previous.links[0].from_socket,bump.inputs["Normal"])
            links.new(bump.outputs["Normal"],previous)
        else:links.new(ramp.outputs["Color"],shader.inputs["Base Color"])


def set_dressing(world,box,cylinder,paint):
    """Detailed rear-wall set distinct from the explanatory 3D entities."""
    import bpy
    rows=max(1,math.ceil(len(world["entities"])/3))
    rear=(rows-1)*2.25+1.90
    layout=world["layout"]
    black=paint("Equipment charcoal polymer",(.035,.041,.046),.52)
    steel=paint("Environment satin metal",(.27,.29,.31),.38,.6)
    cable=paint("Cable black rubber",(.026,.028,.031),.50)
    blue=paint("Cable insulation blue",(.055,.16,.38),.49)
    warm=paint("Cable insulation copper",(.55,.20,.06),.49)
    wood=paint("Natural light oak wood",(.34,.20,.095),.55)
    white=paint("Wall outlet ivory",(.58,.59,.56),.64)
    def wire(name,points,mat,r=.012):
        c=bpy.data.curves.new(name,"CURVE");c.dimensions="3D";c.bevel_depth=r;c.bevel_resolution=2
        spline=c.splines.new("BEZIER");spline.bezier_points.add(len(points)-1)
        for b,p in zip(spline.bezier_points,points):b.co=p;b.handle_left_type="AUTO";b.handle_right_type="AUTO"
        o=bpy.data.objects.new("Environment "+name,c);bpy.context.collection.objects.link(o);c.materials.append(mat)
    if layout in {"network lab","operations center"}:
        # Visible cable management rooted in actual patch-panel sockets.
        for j,x in enumerate((-1.58,0,1.58)):
            for k in range(4):
                px=x-.38+k*.20
                wire("Patch lead",[(px,rear-.31,2.67),(px,rear-.50,2.40),
                    (px+.16,rear-.42,2.13),(x+.46,rear-.28,2.0),(x+.46,rear-.22,1.82)],
                    (blue,cable,warm,cable)[k])
            for z in (1.44,1.72):
                box("Environment cable raceway",(x,rear-.25,z),(1.31,.12,.12),black,.014)
                for k in range(3):box("Environment cable clip",(x-.44+k*.44,rear-.321,z),(.055,.026,.095),steel,.006)
        box("Environment technical raised floor channel",(0,rear-.65,.012),(5.0,.26,.022),steel,.006)
        for k in range(14):
            box("Environment floor ventilation slit",(-2.29+k*.35,rear-.65,.028),(.19,.09,.012),black,.003)
    elif layout=="workbench":
        # Real workbench clutter, at the back only. Cables and tool handles
        # create parallax and shape diversity without stealing the foreground.
        box("Environment rear worktop",(0,rear-.17,.97),(3.9,.51,.11),wood,.035)
        for x in (-1.70,1.70):box("Environment rear bench leg",(x,rear-.17,.47),(.075,.075,.94),steel,.009)
        for x in (-1.1,.95):
            box("Environment mains socket",(x,rear-.20,1.35),(.15,.04,.095),white,.012)
            for dx in (-.036,.036):box("Environment socket hole",(x+dx,rear-.226,1.35),(.018,.008,.038),black,.003)
        wire("Lamp cable",[(.95,rear-.24,1.35),(.94,rear-.40,1.16),(.62,rear-.44,1.02),(.50,rear-.42,1.03)],cable)
        cylinder("Environment desk lamp base",(.5,rear-.34,1.06),.12,.065,steel)
        cylinder("Environment desk lamp upright",(.5,rear-.34,1.35),.024,.54,black)
        cylinder("Environment desk lamp shade",(.5,rear-.34,1.62),.15,.12,steel)
        for j in range(3):
            box("Environment organizer drawer",(-1.3,rear-.37,1.10+j*.095),(.38,.28,.087),black,.012)
            box("Environment organizer handle",(-1.3,rear-.522,1.10+j*.095),(.13,.035,.025),steel,.005)
    else:
        for x in (-2.8,2.8):
            box("Environment acoustic base trim",(x,rear-.20,.18),(.52,.11,.23),wood,.015)
            for k in range(5):box("Environment acoustic vent",(x-.18+k*.09,rear-.266,.18),(.035,.012,.15),black,.003)

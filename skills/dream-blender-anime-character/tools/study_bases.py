"""Inspect bundled sources in one disposable Blender process, without saving them."""
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Quaternion, Vector


def coords(obj):
    bpy.context.view_layer.update()
    geo = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    points = np.empty((len(geo.data.vertices), 3), dtype='f')
    geo.data.vertices.foreach_get('co', points.ravel())
    assert np.isfinite(points).all()
    transform = np.asarray(geo.matrix_world)
    return points @ transform[:3, :3].T + transform[:3, 3]


def view(path, obj, face, angle=0, wire=False):
    scene = bpy.context.scene
    cam = bpy.data.objects.new("Study", bpy.data.cameras.new("Study"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = .164 if face else 1.02
    cam.rotation_euler = (math.pi/2, 0, math.radians(angle))
    cam.location = Vector((0, 0, .924 if face else .445)) + cam.rotation_euler.to_matrix() @ Vector((0, 0, 2))
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x, scene.render.resolution_y = 720, 864
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.display.render_aa = '8'
    shade = scene.display.shading
    shade.color_type = 'MATERIAL'
    shade.show_specular_highlight = False
    scene.world.color = (.8, .85, .88)
    if wire:
        # Last shot of each file. Draw the neutral, evaluated control cage.
        parts = [obj, bpy.data.objects['Rin.HeadBack']] if face else [obj]
        for item in scene.objects:
            if item.type == 'MESH' and item not in parts:
                item.hide_render = True
        ink = bpy.data.materials.new('Edges')
        ink.diffuse_color = (.006, .012, .018, 1)
        for part in parts:
            for mod in part.modifiers:
                if mod.type == 'SUBSURF':
                    mod.show_render = mod.show_viewport = False
            for mat in part.data.materials:
                mat.diffuse_color = (.57, .73, .79, 1)
            lines = part.copy()
            lines.data = part.data.copy()
            scene.collection.objects.link(lines)
            for i in range(len(lines.data.materials)):
                lines.data.materials[i] = ink
            mod = lines.modifiers.new('Edges', 'WIREFRAME')
            mod.use_even_offset = False
            mod.thickness = .00022 if face else .00075
            mod.offset = 1
    scene.render.filepath = str(path)
    if path.exists() or bpy.ops.render.render(write_still=True) != {'FINISHED'} or not path.is_file():
        raise RuntimeError(f"Could not save {path.name}")


def check(folder, kind, output=None):
    file = folder / ('Rin_' + kind + '.blend')
    fingerprint = hashlib.sha256(file.read_bytes()).hexdigest()
    bpy.ops.wm.open_mainfile(filepath=str(file), load_ui=False, use_scripts=False)
    data = bpy.data
    assert Path(data.filepath).resolve() == file.resolve()
    assert not (data.images or data.textures or data.actions or data.texts or data.libraries)
    assert not any(bpy.utils.blend_paths(packed=True))
    assert not any(n.type.startswith('TEX_') for m in data.materials if m.node_tree
                   for n in m.node_tree.nodes)
    owners = [*data.objects, *data.shape_keys, *data.armatures, *data.meshes, *data.scenes]
    anim = [o.animation_data for o in owners if o.animation_data]
    assert not any(a.action or a.nla_tracks for a in anim)
    rig = data.objects['RinRig']
    assert len(rig.data.bones) == 248
    face = kind == 'Face'
    mesh = data.objects['Rin.Head' if face else 'Rin.Body.V17']
    assert len(mesh.data.vertices) == (3094 if face else 10039)
    assert len(mesh.data.shape_keys.key_blocks) == (93 if face else 324)
    assert mesh.data.uv_layers and any(g.weight > 0 for v in mesh.data.vertices for g in v.groups
                                      if mesh.vertex_groups[g.group].name in rig.data.bones)
    assert any(m.type == 'ARMATURE' and m.object == rig for m in mesh.modifiers)
    rest = coords(mesh)
    assert all(f.driver.is_valid for a in anim for f in a.drivers)
    scale = float(rig['cm_per_bu'])*10
    props = {'source': file.name, 'sha256': fingerprint, 'object': mesh.name,
             'vertices': len(mesh.data.vertices), 'quads': sum(len(p.vertices)==4 for p in mesh.data.polygons),
             'shapes': len(mesh.data.shape_keys.key_blocks), 'mm_per_unit': scale,
             'controls': {}, 'rig_bones': len(rig.data.bones), 'images': [],
             'landmarks': [g.name for g in mesh.vertex_groups if g.name.startswith(('LOOP_', 'ARC_'))]}

    def shot(label, angle=0, wire=False):
        if output is None:
            return
        name = kind + '-' + label + '.png'
        view(output / name, mesh, face, angle, wire)
        props['images'].append(name)

    def response(name, enable, restore, label=None):
        enable()
        dist = np.linalg.norm(coords(mesh)-rest, axis=1)*scale
        assert dist.max() > .1, name
        if label:
            shot(label, 28 if face else 34)
        restore()
        reset = float(np.linalg.norm(coords(mesh)-rest, axis=1).max())*scale
        assert reset < .002, (name, reset)
        props['controls'][name] = {'max_mm': round(float(dist.max()), 5),
                                  'reset_mm': round(reset, 6), 'over_0.1mm': int((dist > .1).sum())}

    shot('front')
    shot('profile', 90)
    shot('turn', 28 if face else 34)
    if face:
        assert len(data.objects['Rin.HeadBack'].data.shape_keys.key_blocks) == 33
        assert not data.objects['.Fit12.NeckRim'].visible_get()
        ctrl = data.objects['RinFace']
        def set_control(key, amount):
            ctrl[key] = amount
            ctrl.update_tag()
        for key in ('eyeBlinkLeft','eyeBlinkRight','jawOpen','mouthSmileLeft'):
            old = ctrl[key]
            response(key, lambda: set_control(key, .7), lambda: set_control(key, old),
                     'blink' if key=='eyeBlinkLeft' else 'jaw' if key=='jawOpen' else None)
    else:
        for key in ('lowerarm_l','calf_l'):
            joint = rig.pose.bones[key]
            old = joint.rotation_quaternion.copy()
            turn = old @ Quaternion((1,0,0), .4)
            response(key, lambda: setattr(joint,'rotation_quaternion',turn),
                     lambda: setattr(joint,'rotation_quaternion',old), key)
    shot('wire', 22, True)
    assert hashlib.sha256(file.read_bytes()).hexdigest() == fingerprint
    print('Base passed:', kind, flush=True)
    return props


def study(root, output=None, parts=('Body','Face')):
    if not bpy.app.background or not __debug__:
        raise RuntimeError('Run in background with assertions enabled')
    if bpy.app.version < (5, 2, 0):
        raise RuntimeError("Bundled bases require Blender 5.2 or newer")
    summary = {}
    for kind in parts:
        tag = 'body' if kind == 'Body' else 'head'
        summary[kind] = check(root / ('dream-blender-anime-' + tag) / 'assets', kind, output)
    return {'blender': bpy.app.version_string, 'assets': summary}


if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--')+1:]
    dest = Path(args[0]).resolve()
    result = study(Path(__file__).resolve().parents[2], dest if args[1]=='views' else None, args[2:])
    with (dest/'study.json').open('x',encoding='utf8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)

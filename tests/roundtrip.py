"""Blender 4.3 integration test, invoked by tests/run.py. No game files needed."""
from pathlib import Path
import sys
from struct import pack

import bpy

archive, tmp = map(Path, sys.argv[sys.argv.index('--') + 1:])
preferences = bpy.ops.preferences
assert preferences.addon_install(filepath=str(archive)) == {'FINISHED'}
assert preferences.addon_enable(module='m3addon') == {'FINISHED'}
import m3addon
from m3addon import m3import, shared

assert Path(m3addon.__file__).resolve().is_relative_to(tmp.resolve())
assert bpy.app.version[:2] == (4, 3)
assert m3import.keyFramePosition(0) == 0
assert 0 < m3import.keyFramePosition(16) < 1
assert m3import.keyFramePosition(33) == 1
assert m3import.keyFramePosition(66) == 2
assert preferences.addon_disable(module='m3addon') == {'FINISHED'}
assert not hasattr(bpy.types.Scene, 'm3_animations')
assert not hasattr(bpy.types.Mesh, 'm3_material_name')
assert not hasattr(bpy.types.Bone, 'm3_bind_scale')
assert preferences.addon_enable(module='m3addon') == {'FINISHED'}
print('PASS install, enable, disable and re-enable', bpy.app.version_string)


def check_panels():
    for cls in m3addon.classes:
        if issubclass(cls, bpy.types.Panel) and hasattr(cls, 'poll'):
            cls.poll(bpy.context)


def reset():
    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    check_panels()
    scene.render.fps = 30
    return scene


def export_file(path, version):
    scene = bpy.context.scene
    scene.m3_export_options.modlVersion = version
    objects = set(scene.objects)
    assert bpy.ops.m3.export(filepath=str(path)) == {'FINISHED'}
    assert set(scene.objects) == objects
    assert path.read_bytes()[:4] == b'43DM'
    parsed = m3addon.m3.loadModel(str(path))
    assert parsed.structureDescription.structureVersion == int(version)
    return parsed


def load_file(path, preset='EVERYTHING', preview=True, sharp=True):
    scene = reset()
    scene.m3_import_options.contentPreset = preset
    scene.m3_import_options.rootDirectory = str(tmp / 'content')
    scene.m3_import_options.generateBlenderMaterials = preview
    scene.m3_import_options.markSharpEdges = sharp
    scene.m3_import_options.applySmoothShading = sharp
    scene.render.engine = 'CYCLES' if preset == 'EVERYTHING' else 'BLENDER_EEVEE_NEXT'
    engine = scene.render.engine
    assert getattr(bpy.ops.m3, 'import')(filepath=str(path)) == {'FINISHED'}
    check_panels()
    assert scene.render.engine == engine
    return scene, next(ob for ob in scene.objects if ob.type == 'MESH')


def make_fixture(animated):
    scene = reset()
    bpy.ops.mesh.primitive_cube_add()
    obj = bpy.context.object
    mesh = obj.data
    check_panels()
    assert bpy.ops.m3.create_material_for_mesh(materialName='Test') == {'FINISHED'}
    mat = scene.m3_standard_materials['Test']
    directory = tmp / 'content' / 'Assets' / 'Textures'
    directory.mkdir(parents=True, exist_ok=True)
    for name in ('Diffuse', 'Normal', 'Emissive', 'Specular'):
        if name == 'Diffuse':
            # One uncompressed 4x4 DDS, BGRA8 with alpha.
            header = pack('<31I', 124, 0x100F, 4, 4, 16, 0, 0, *([0] * 11),
                          32, 0x41, 0, 32, 0xff0000, 0xff00, 0xff, 0xff000000,
                          0x1000, 0, 0, 0, 0)
            (directory / 'Diffuse.dds').write_bytes(b'DDS ' + header + bytes([204, 102, 26, 128]) * 16)
            mat.layers[name].imagePath = r'Assets\Textures\Diffuse.dds'
            continue
        image = bpy.data.images.new(name, width=4, height=4, alpha=True)
        image.generated_color = (0.1, 0.4, 0.8, 0.5)
        image.filepath_raw = str(directory / (name + '.png'))
        image.file_format = 'PNG'
        image.save()
        mat.layers[name].imagePath = 'Assets\\Textures\\' + name + '.png'
    for _ in range(3):
        mesh.uv_layers.new()
    mesh.uv_layers[3].data[0].uv = (0.125, 0.25)
    signs = mesh.attributes.new('m3sign', 'INT', 'FACE')
    signs.data[0].value = 1
    colors = mesh.color_attributes.new(name='color', type='FLOAT_COLOR', domain='POINT')
    for value in colors.data:
        value.color = (1.0, 0.5, 0.0, 0.75)
    if not animated:
        return

    bpy.ops.object.armature_add(enter_editmode=True)
    rig = bpy.context.object
    rig.name = 'Rig'
    parent = rig.data.edit_bones[0]
    parent.name = 'Root'
    child = rig.data.edit_bones.new('Tip')
    child.head = (0, 0, 1)
    child.tail = (0.5, 0.5, 1.5)
    child.parent = parent
    child.roll = 0.57
    child.m3_bind_scale = (-0.8, -0.8, -0.8)
    bpy.ops.object.mode_set(mode='OBJECT')
    obj.modifiers.new('Skin', 'ARMATURE').object = rig
    for name, weight in (('Root', 0.75), ('Tip', 0.25)):
        obj.vertex_groups.new(name=name).add(range(len(mesh.vertices)), weight, 'REPLACE')
    point = scene.m3_attachment_points.add()
    point.bl_update = False
    point.name = 'tip'
    point.boneName = 'Tip'
    point.bl_update = True
    anim = scene.m3_animations.add()
    anim.name = 'Stand'
    anim.startFrame = 0
    anim.exlusiveEndFrame = 12
    anim.transformationCollections.add().name = 'full'
    scene.m3_animation_index = 0
    pose = rig.pose.bones['Root']
    for frame, x in ((0, 0.0), (6, 0.5), (12, 0.0)):
        pose.location.x = x
        pose.keyframe_insert(data_path='location', frame=frame)
    scene.frame_set(0)
    return rig.data.bones['Tip'].matrix_local.copy()


def verify_mesh(obj, preview=True):
    mesh = obj.data
    assert len(mesh.polygons) == 12
    assert len(mesh.uv_layers) == 4
    assert any(tuple(loop.uv) == (0.125, 0.25) for loop in mesh.uv_layers[3].data)
    assert sum(v.value for v in mesh.attributes['m3sign'].data) == 2
    c = mesh.color_attributes['color'].data[0].color
    assert max(abs(x-y) for x, y in zip(c, (1.0, 0.5, 0.0, 0.75))) < 0.005, tuple(c)
    assert mesh.m3_material_name == 'Test'
    if preview:
        tree = mesh.materials[0].node_tree
        shader = next(node for node in tree.nodes if node.type == 'BSDF_PRINCIPLED')
        for name in ('Base Color', 'Normal', 'Emission Color', 'Specular IOR Level'):
            assert shader.inputs[name].is_linked, name
        images = [node.image for node in tree.nodes if node.type == 'TEX_IMAGE']
        assert len(images) == 4 and all(img.size[:] == (4, 4) for img in images)
        assert any(image.filepath.endswith('Diffuse.dds') for image in images)
        shared.createBlenderMaterialsFromM3Materials(bpy.context.scene)
        assert len(mesh.materials) == 1
    else:
        assert not mesh.materials


for version in ('23', '26', '29'):
    path = tmp / ('probe' + version + '.m3')
    make_fixture(False)
    model = export_file(path, version)
    assert len(model.bones) == 1
    scene, obj = load_file(path)
    verify_mesh(obj)
    assert all(len(v.groups) == 1 and v.groups[0].weight == 1.0 for v in obj.data.vertices)
    export_file(tmp / 'static-again.m3', version)
    print('PASS static MODL', version, 'with four UV sets, colors, signs and textures')

path = tmp / 'animated.m3'
rest = make_fixture(True)
export_file(path, '26')
for preset in ('MESH_MATERIALS', 'MESH_MATERIALS_VERTEX_GROUP', 'MESH_MATERIALS_RIG', 'EVERYTHING'):
    everything = preset == 'EVERYTHING'
    rigged = everything or preset == 'MESH_MATERIALS_RIG'
    scene, obj = load_file(path, preset, preview=rigged, sharp=everything)
    verify_mesh(obj, preview=rigged)
    assert all(poly.use_smooth == everything for poly in obj.data.polygons)
    assert bool(obj.vertex_groups) == (preset != 'MESH_MATERIALS')
    assert bool(scene.m3_animations) == everything
    assert (obj.find_armature() is not None) == rigged
    if rigged:
        arm = obj.find_armature()
        assert arm.data.bones['Tip'].parent.name == 'Root'
        actual = arm.data.bones['Tip'].matrix_local
        assert max(abs(x-y) for a,b in zip(actual, rest) for x,y in zip(a,b)) < 0.0001
        assert all(abs(obj.vertex_groups['Tip'].weight(v.index)-0.25) < 0.005 for v in obj.data.vertices)
    print('PASS preset', preset)
assert scene.m3_animations[0].name == 'Stand'
assert len(arm.data.bones) == 2
assert scene.m3_attachment_points[0].boneName == 'Tip'
scene.frame_set(6)
assert abs(arm.pose.bones['Root'].location.x - 0.5) < 0.001
export_file(tmp / 'animated-again.m3', '26')
scene, obj = load_file(tmp / 'animated-again.m3')
scene.frame_set(6)
assert abs(obj.find_armature().pose.bones['Root'].location.x - 0.5) < 0.001
print('PASS mirrored bind, weighted rig, animation playback and second import')

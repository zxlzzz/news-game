"""Run inside Blender (background): blender --python blender_sample.py -- in.fbx out.json

Same sampling as football-solo/import_mixamo_blender.py (which produced the
v9/_raw Mixamo files v10 reads): evaluated pose-bone head/tail in world space,
Blender Z-up -> Y-up (+Z forward), FBX importer units. Bone-name prefixes
such as 'mixamorig:' are stripped.
"""
import bpy, sys, json, hashlib
from pathlib import Path

argv = sys.argv[sys.argv.index('--') + 1:]
src, dst = Path(argv[0]), Path(argv[1])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(src), use_anim=True, automatic_bone_orientation=False)
arms = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE']
if len(arms) != 1:
    raise RuntimeError(f'FBX 里应有 1 个骨架，实际 {len(arms)} 个')
arm = arms[0]; scene = bpy.context.scene
if not (arm.animation_data and arm.animation_data.action):
    raise RuntimeError('FBX 里没有动画')
start, end = arm.animation_data.action.frame_range
start, end = int(round(start)), int(round(end))
names = [p.name.split(':')[-1] for p in arm.pose.bones]
if len(set(names)) != len(names):
    raise RuntimeError('去掉前缀后骨头重名')
frames = []
for frame in range(start, end + 1):
    scene.frame_set(frame)
    evaluated = arm.evaluated_get(bpy.context.evaluated_depsgraph_get())
    rows = []
    for bone in evaluated.pose.bones:
        head = evaluated.matrix_world @ bone.head; tail = evaluated.matrix_world @ bone.tail
        rows.append([[head.x, head.z, -head.y], [tail.x, tail.z, -tail.y]])
    frames.append(rows)
d = dict(name=src.stem, names=names, frames=frames, source_frames=[start, end],
         fps=scene.render.fps / scene.render.fps_base, sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
         axis='Blender world X,Z,-Y -> X,Y,Z; FBX import units')
dst.write_text(json.dumps(d, separators=(',', ':')), 'utf-8')
print('MIXAMO_SAMPLE', src.name, len(frames), start, end, d['fps'], flush=True)

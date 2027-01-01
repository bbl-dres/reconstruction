"""Pictures of a GLB with Blender (headless), through render.sh:  sh render.sh a.glb[,b.glb] views.json OUTDIR [view ...]
views.json: {"views": {"name": {"eye": [x,y,z], "target": [x,y,z], "lens": 28}  or  {"ortho": "south|north|west|east|top", "box": [u0, v0, u1, v1], "clip": [near, far]}}, "lamps": [[x,y,z,watt]], "world": 0.7, "exposure": 0.3, "sun": [azimuth, height, strength], "size": [1500, 1000], "samples": 48, "final": true}   (without "final" at most 16 samples: check pictures)
Coordinates are the model's (metres). ortho: straight on, the picture shows exactly the box in model coordinates, for laying over a drawing; clip = distance range from the plane 200 m in front.
"az": view direction in degrees counter-clockwise from x, with "box": [u0, z0, u1, z1]; "depth": [d0, d1] cuts it along the view direction."""
import bpy, sys, json, math, os
from mathutils import Vector, Matrix
glb, vj, out, *names = sys.argv[sys.argv.index('--') + 1:]; V = json.load(open(vj, encoding='utf-8')); bpy.ops.wm.read_factory_settings(use_empty=True)
for g in glb.split(','): bpy.ops.import_scene.gltf(filepath=g)
sc = bpy.context.scene
for m in bpy.data.materials:
    b = m.node_tree and next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if b: b.inputs['Roughness'].default_value = b.inputs['Roughness'].default_value or 0.8
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; bg = w.node_tree.nodes['Background']; bg.inputs[0].default_value = (0.85, 0.92, 1, 1); bg.inputs[1].default_value = V.get('world', 0.7)
if V.get('sun', [205, 42, 3]):
    a, h, e = V.get('sun', [205, 42, 3]); l = bpy.data.lights.new('s', 'SUN'); l.energy = e; l.angle = 0.01; o = bpy.data.objects.new('s', l); sc.collection.objects.link(o); a, h = math.radians(a), math.radians(h)
    o.matrix_world = (-Vector((math.sin(a) * math.cos(h), math.cos(a) * math.cos(h), math.sin(h)))).to_track_quat('-Z', 'Y').to_matrix().to_4x4()
for x, y, z, e in V.get('lamps', []): l = bpy.data.lights.new('l', 'POINT'); l.energy = e; l.shadow_soft_size = 0.4; o = bpy.data.objects.new('l', l); o.location = (x, y, z); sc.collection.objects.link(o)
sc.render.engine = 'CYCLES'; sc.cycles.transparent_max_bounces = 64
sc.render.engine = 'CYCLES'; sc.cycles.samples = V.get('samples', 48) if V.get('final') else min(V.get('samples', 16), 16); sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.05; sc.cycles.use_denoising = True; sc.cycles.max_bounces = 5 if V.get('final') else 3; sc.render.use_persistent_data = True      # the scene is prepared once, not for every picture
p = bpy.context.preferences.addons['cycles'].preferences
if os.environ.get('RENDER_CPU'): sc.render.threads_mode = 'FIXED'; sc.render.threads = 10
for t in () if os.environ.get('RENDER_CPU') else ('OPTIX', 'CUDA', 'HIP', 'ONEAPI'):
    try:
        p.compute_device_type = t; p.get_devices(); ok = [d for d in p.devices if d.type == t]
        if ok:
            for d in p.devices: d.use = d.type == t
            sc.cycles.device = 'GPU'; sc.cycles.denoising_use_gpu = True; break
    except Exception: pass
sc.view_settings.view_transform = 'AgX'; sc.view_settings.exposure = V.get('exposure', 0.3); c = bpy.data.cameras.new('c'); cam = bpy.data.objects.new('c', c); sc.collection.objects.link(cam); sc.camera = cam
print('BOUNDS triangles', sum(len(o.data.polygons) for o in sc.objects if o.type == 'MESH'), 'device', sc.cycles.device)
import time
for n in names or V['views']:
    t0 = time.time()
    q = V['views'][n]; W, H = V.get('size', [1500, 1000]); c.clip_start, c.clip_end = 0.05, 2000
    if 'ortho' in q:
        u0, v0, u1, v1 = q['box']; s = q['ortho']; m = (u0 + u1) / 2, (v0 + v1) / 2; H = round(W * (v1 - v0) / (u1 - u0)); c.type = 'ORTHO'; c.sensor_fit = 'HORIZONTAL'; c.ortho_scale = u1 - u0; Z = Vector((0, 0, 1))
        e, f = {'south': ((m[0], -200, m[1]), (0, 1, 0)), 'north': ((m[0], 200, m[1]), (0, -1, 0)), 'west': ((-200, m[0], m[1]), (1, 0, 0)), 'east': ((200, m[0], m[1]), (-1, 0, 0)), 'top': ((m[0], m[1], 200), (0, 0, -1))}[s]
        cam.matrix_world = Matrix.Translation(Vector(e)) @ Vector(f).to_track_quat('-Z', 'Y').to_matrix().to_4x4(); c.clip_start, c.clip_end = q.get('clip', [0.1, 1000])
    elif 'az' in q:
        u0, v0, u1, v1 = q['box']; W2 = q.get('size', [W, H])[0]; H = round(W2 * (v1 - v0) / (u1 - u0)); W = W2; c.type = 'ORTHO'; c.sensor_fit = 'HORIZONTAL'; c.ortho_scale = u1 - u0; a = math.radians(q['az']); f, r = Vector((math.cos(a), math.sin(a), 0)), Vector((math.sin(a), -math.cos(a), 0)); d0, d1 = q.get('depth', [-300, 300]); c.clip_start, c.clip_end = 1.0, d1 - d0 + 1
        cam.matrix_world = Matrix.Translation(r * ((u0 + u1) / 2) + f * (d0 - 1) + Vector((0, 0, (v0 + v1) / 2))) @ f.to_track_quat('-Z', 'Y').to_matrix().to_4x4(); q = {k: v for k, v in q.items() if k != 'size'}
    else: e, t = Vector(q['eye']), Vector(q['target']); c.type = 'PERSP'; c.lens = q.get('lens', 28); cam.matrix_world = Matrix.Translation(e) @ (t - e).to_track_quat('-Z', 'Y').to_matrix().to_4x4()
    sc.render.resolution_x, sc.render.resolution_y = q.get('size', [W, H]); sc.render.filepath = os.path.join(out, n + '.png'); bpy.ops.render.render(write_still=True); print('BOUNDS', n, round(time.time() - t0, 1), 's')

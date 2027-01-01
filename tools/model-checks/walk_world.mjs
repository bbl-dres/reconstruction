// The solid world of a building in the code of the real viewer, for walk_check.py.
//   node walk_world.mjs <building folder> <output folder>
// Reads the first model of models/catalog.json, keeps what the viewer keeps for walking (its building policy, and the terrain
// of the surroundings) and writes triangles.f32 (x, y, z of the model, z up) and world.json (one entry per mesh). Floors, stairs
// and ground that are not solid come last with solid: false, so that a hole can be explained.
// Then it answers walks, one JSON line each: {"from": [x, y, z], "to": [[x, y], ...]} -> {"arrived", "at": [x, y, z], "lowest"}.
import { registerHooks } from 'node:module';
import { readFile, writeFile } from 'node:fs/promises';
import { createInterface } from 'node:readline';
import { pathToFileURL } from 'node:url';
import path from 'node:path';

const root = new URL('../../', import.meta.url), at = file => new URL(file, root).href;
const folder = pathToFileURL(path.resolve(process.argv[2]) + path.sep), out = process.argv[3], models = new URL('models/', folder);
registerHooks({ resolve(s, c, next) {
  if (s === 'three') return { url: at('viewer/vendor/three/build/three.module.js'), shortCircuit: true };
  if (s === 'building-policy') return { url: at('viewer/js/policy-default.js'), shortCircuit: true };
  if (s.startsWith('three/addons/')) return { url: at('viewer/vendor/three/examples/jsm/' + s.slice(13)), shortCircuit: true };
  return next(s, c);
} });
globalThis.ProgressEvent ??= class { constructor(type, init) { this.type = type; Object.assign(this, init); } };
const { collisionCandidate } = await import(at('viewer/js/policy-default.js'));
const { collisionInput, buildCollisionData, unpackCollision } = await import(at('viewer/js/collision-data.js'));
const { prepareStaticModel } = await import(at('viewer/js/asset-loader.js'));
const { Walker, combineWorlds } = await import(at('viewer/js/walking.js'));
const { readGLBBytes } = await import(at('tests/helpers/glb-bytes.mjs'));
const { PerspectiveCamera, Vector3 } = await import('three');
const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js');
const { MeshoptDecoder } = await import(at('viewer/vendor/meshoptimizer/meshopt_decoder.mjs'));

// Geometry only: pictures and materials do not matter for walking and cannot be read without a browser.
async function meshesOf(file) {
  const bytes = await readGLBBytes(new URL(file, models)), length = bytes.readUInt32LE(12), plain = JSON.parse(bytes.subarray(20, 20 + length));
  plain.buffers[0].uri = 'data:application/octet-stream;base64,' + bytes.subarray(28 + length, 28 + length + plain.buffers[0].byteLength).toString('base64');
  for (const key of ['materials', 'textures', 'images', 'samplers']) delete plain[key];
  for (const mesh of plain.meshes) for (const primitive of mesh.primitives) delete primitive.material;
  const { scene } = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(JSON.stringify(plain), '');
  // As in main.js: rules on names read the name of the source.
  const meshes = await prepareStaticModel(scene, { yieldControl: async () => {}, onMesh: mesh => { mesh.name = mesh.userData.viewer_source_name || mesh.name; } });
  return { scene, meshes };
}

const catalog = JSON.parse(await readFile(new URL('catalog.json', models), 'utf8')), [entry] = catalog.models;
const GROUND = new Set(['floor-finish', 'slab', 'landing', 'ramp', 'stair', 'terrain', 'paving', 'lawn', 'road', 'opening']);
const list = [], worlds = [], parts = [];
let triangles = 0;
async function keep(meshes, options, source, solid = true) {
  if (!meshes.length) return;
  const data = buildCollisionData((await collisionInput(meshes, undefined, () => true, options)).data);
  for (const mesh of meshes) {
    const { viewer_id, viewer_element_id, viewer_role, viewer_category, viewer_room_ids, viewer_floor_ids } = mesh.userData;
    const count = (mesh.geometry.index?.count ?? mesh.geometry.attributes.position.count) / 3;
    list.push({ id: viewer_element_id || viewer_id, name: mesh.name, role: viewer_role, category: viewer_category, rooms: viewer_room_ids || [], storeys: viewer_floor_ids || [], source, solid, first: triangles, count });
    triangles += count;
  }
  parts.push(data.vertices);
  if (solid) worlds.push(unpackCollision(data).world);
}
const { meshes } = await meshesOf(entry.building);
await keep(meshes.filter(collisionCandidate), {}, 'building');
if (entry.surroundings) {
  // As prepareTerrain in main.js: only the terrain, and every triangle turned to face up.
  const { scene } = await meshesOf(entry.surroundings), terrain = new Set();
  scene.traverse(node => { if (node.userData.viewer_role === 'terrain') node.traverse(mesh => { if (mesh.isMesh) terrain.add(mesh); }); });
  await keep([...terrain], { upward: true }, 'surroundings');
}
await keep(meshes.filter(mesh => !collisionCandidate(mesh) && GROUND.has(mesh.userData.viewer_category)), {}, 'building', false);
const flat = new Float32Array(triangles * 9);
let offset = 0;
for (const vertices of parts) for (let i = 0; i < vertices.length; i += 3, offset += 3) { flat[offset] = vertices[i]; flat[offset + 1] = -vertices[i + 2]; flat[offset + 2] = vertices[i + 1]; }
await writeFile(path.join(out, 'triangles.f32'), flat);
const { radius, duckHeight } = new Walker(new PerspectiveCamera(), worlds[0]);
await writeFile(path.join(out, 'world.json'), JSON.stringify({ model: entry.id, bim: entry.bim, radius, height: duckHeight + radius, meshes: list }));
const world = worlds.length > 1 ? combineWorlds(worlds) : worlds[0], forward = new Set(['KeyW']), none = new Set();
console.log(JSON.stringify({ ready: true, triangles }));

const feet = w => w.capsule.start.y - w.radius, place = w => [w.capsule.end.x, -w.capsule.end.z, feet(w)].map(v => +v.toFixed(3));
function walk({ from: [x, y, z], to }) {
  const w = new Walker(new PerspectiveCamera(), world);
  w.placeAt(new Vector3(x, z, -y));
  for (let i = 0; i < 30 && !w.grounded; i++) w.step(1 / 60, none);
  let lowest = feet(w);
  if (!w.grounded || Math.hypot(w.capsule.end.x - x, w.capsule.end.z + y) > .1 || Math.abs(feet(w) - z) > .4) return { arrived: false, stood: false, at: place(w), lowest };
  for (const [p, q] of to) {
    const off = () => Math.hypot(p - w.capsule.end.x, -q - w.capsule.end.z);
    let best = Infinity, idle = 0;
    // No progress for a quarter of a second: something is in the way.
    while (off() > .08 && idle < 30) {
      w.camera.lookAt(p, w.camera.position.y, -q); w.step(1 / 120, forward); w.camera.position.copy(w.capsule.end);
      const distance = off(); if (distance < best - .002) { best = distance; idle = 0; } else idle++;
      lowest = Math.min(lowest, feet(w));
      if (lowest < z - 40) break;
    }
    if (off() > .12) return { arrived: false, stood: true, at: place(w), lowest: +lowest.toFixed(3) };
  }
  return { arrived: true, stood: true, at: place(w), lowest: +lowest.toFixed(3) };
}
for await (const line of createInterface({ input: process.stdin })) if (line.trim()) console.log(JSON.stringify(walk(JSON.parse(line))));

// The published Bundeshaus model against the model contract (docs/delivery-guide.md): the shared default policy,
// floors, registry, rights and the standing points of building.json.
import { registerHooks } from 'node:module';
import { readFile } from 'node:fs/promises';
import assert from 'node:assert/strict';
import test from 'node:test';

const root = new URL('../', import.meta.url), building = new URL('reconstructions/bundeshaus/public/', root), models = new URL('models/', building);
registerHooks({ resolve(s, c, next) {
  if (s === 'three') return { url: new URL('viewer/vendor/three/build/three.module.js', root).href, shortCircuit: true };
  if (s === 'building-policy') return { url: new URL('viewer/js/policy-default.js', root).href, shortCircuit: true };
  if (s.startsWith('three/addons/')) return { url: new URL('viewer/vendor/three/examples/jsm/' + s.slice(13), root).href, shortCircuit: true };
  return next(s, c);
} });
globalThis.ProgressEvent ??= class { constructor(type, init) { this.type = type; Object.assign(this, init); } };
const { parseCatalog } = await import('../viewer/js/model-catalog.js');
const { parseMetadata } = await import('../viewer/js/model-metadata.js');
const { visibleInMode, collisionCandidate } = await import('../viewer/js/policy-default.js');
const { readGLBBytes } = await import('./helpers/glb-bytes.mjs');
const { collisionThroughWorker } = await import('./helpers/collision-worker.mjs');
const { prepareStaticModel } = await import('../viewer/js/asset-loader.js');
const { Walker } = await import('../viewer/js/walking.js');
const { PerspectiveCamera } = await import('three');
const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js');
const { MeshoptDecoder } = await import('../viewer/vendor/meshoptimizer/meshopt_decoder.mjs');

const [entry] = parseCatalog(JSON.parse(await readFile(new URL('catalog.json', models), 'utf8')));
const parts = await Promise.all(['building', 'surroundings'].map(async key => {
  const bytes = await readGLBBytes(new URL(entry[key], models)), length = bytes.readUInt32LE(12);
  return { bytes, length, doc: JSON.parse(bytes.subarray(20, 20 + length)) };
}));
const registry = JSON.parse(await readFile(new URL(entry.bim, models), 'utf8'));
const nodes = parts[0].doc.nodes.filter(node => node.mesh !== undefined);

test('the entry page uses the shared default policy', async () => {
  assert.match(await readFile(new URL('index.html', new URL('../', building)), 'utf8'), /"building-policy":"\.\.\/\.\.\/viewer\/js\/policy-default\.js/);
});

test('every component is reviewed and belongs to one product', () => {
  assert.equal(nodes.length, entry.meshCount);
  const ids = nodes.map(node => node.extras.viewer_id);
  assert.equal(new Set(ids).size, ids.length);
  assert.equal(registry.sourceSha256, entry.sourceSha256);
  assert(registry.unresolvedComponents.every(part => /^bundeshaus-walking-limits/.test(part.id) && part.reason), 'only the invisible walking limits have no category');
  const limits = new Set(nodes.filter(node => /^bundeshaus-walking-limits/.test(node.extras.viewer_element_id || node.extras.viewer_id)).map(node => node.extras.viewer_id));
  assert.deepEqual(new Set(registry.elements.flatMap(element => element.components.map(component => component.id))), new Set(ids.filter(id => !limits.has(id))));
});

test('views and places load, and every offered floor has something to show', async () => {
  const metadata = parseMetadata(JSON.parse(await readFile(new URL(entry.metadata, models), 'utf8')), entry.levels);
  assert.deepEqual(metadata.issues, []);
  const objects = nodes.map(node => ({ name: node.name, userData: node.extras }));
  for (const floor of entry.levels) {
    const shown = objects.filter(object => visibleInMode(object, 'dollhouse', floor, entry.levelDefinitions));
    assert(shown.some(object => object.userData.viewer_role === 'floor'), `${floor}: floors`);
    assert(shown.every(object => object.userData.viewer_cutaway_role === 'interior' || floor === 'all' && object.userData.viewer_covered), `${floor}: no outer walls or roofs`);
  }
});

test('Dollhouse opens the public rooms: no lining of the outer walls, no plain cover over them', () => {
  const role = id => new Set(nodes.filter(node => node.extras.viewer_element_id === id).map(node => node.extras.viewer_cutaway_role));
  const slab = nodes.find(node => node.extras.viewer_element_id === 'bundeshaus-pg-og2-geschosse-slab-001');
  assert.deepEqual([...role('bundeshaus-pg-og2-geschosse-slab-001')], ['interior'], 'the floor of the second floor stays');
  assert(!visibleInMode({ name: slab.name, userData: slab.extras }, 'dollhouse', 'og1', entry.levelDefinitions), 'but it does not cover the rooms of the first floor');
  assert(nodes.every(node => !/-lantern-/.test(node.extras.viewer_element_id) || node.extras.viewer_cutaway_role !== 'interior'), 'the lantern goes with the dome');
  const panelling = nodes.filter(node => /-og1-101-|-og3-301-/.test(node.extras.viewer_element_id) && node.extras.viewer_category === 'wall-finish');
  assert(panelling.some(node => node.extras.viewer_cutaway_role === 'enclosure') && panelling.some(node => node.extras.viewer_cutaway_role === 'interior'), 'panelling is split at the outer wall');
  assert(nodes.every(node => !/room-closure/.test(node.extras.viewer_element_id)), 'no plates behind the windows');
});

// The model tree shows a product on its main storey only (main.js, inLevel).
test('the sunken National Council chamber is shown with the first floor', () => {
  const chamber = registry.elements.filter(element => element.id.startsWith('bundeshaus-pg-og1-124-'));
  const floor = chamber.find(element => element.category === 'slab' && element.bounds[0][1] < 5);
  assert.equal(floor.primaryStorey, 'og1');
  assert(floor.bounds[0][1] >= entry.levelDefinitions.og1.min, 'the floor plan must not cut the chamber floor away');
  const low = chamber.filter(element => ['desk', 'chair'].includes(element.category) && element.bounds[1][1] < 9);
  assert(low.length > 200 && low.every(element => element.primaryStorey === 'og1'), `${low.length} desks and seats`);
});

test('works without cleared rights carry no picture, and no private source leaves the workspace', () => {
  for (const { doc } of parts) {
    for (const material of doc.materials.filter(item => /^(Ceramic tiles, mean colour|Wallpaper, red|Wallpaper, woven border|Wallpaper, red, border)$/.test(item.name))) assert.equal(material.pbrMetallicRoughness.baseColorTexture, undefined, material.name);
  }
  for (const name of ['Ceramic tiles, mean colour', 'Wallpaper, red', 'Wallpaper, woven border']) assert(parts[0].doc.materials.some(item => item.name === name), name);
  assert.doesNotMatch(JSON.stringify([registry, ...parts.map(part => part.doc.nodes)]), /[A-Z]:[\\/]|references\/|panorama \d/);
});

test('walkers can stand at every reference point', async () => {
  const meshes = [];
  for (const { bytes, length, doc } of parts) {
    const plain = structuredClone(doc);
    plain.buffers[0].uri = 'data:application/octet-stream;base64,' + bytes.subarray(28 + length, 28 + length + plain.buffers[0].byteLength).toString('base64');
    delete plain.materials; delete plain.textures; delete plain.images; delete plain.samplers;
    for (const mesh of plain.meshes) for (const primitive of mesh.primitives) delete primitive.material;
    const { scene } = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(JSON.stringify(plain), '');
    meshes.push(...await prepareStaticModel(scene, { yieldControl: async () => {}, onMesh: mesh => { mesh.name = mesh.userData.viewer_source_name || mesh.name; } }));
  }
  const { world } = await collisionThroughWorker(meshes, collisionCandidate);
  const { walkStarts } = JSON.parse(await readFile(new URL('building.json', building), 'utf8'));
  assert(Object.keys(walkStarts).length >= 3);
  for (const [name, start] of Object.entries(walkStarts)) {
    const walker = new Walker(new PerspectiveCamera(), world);
    assert(walker.spawn(start.position, start.target), name);
    assert(walker.hasSafePosition, name);
  }
});

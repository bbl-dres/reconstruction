// No install or build required: node --test --test-isolation=none tests/viewer.test.mjs
import { registerHooks } from 'node:module';
import { readFile } from 'node:fs/promises';
import assert from 'node:assert/strict';
import test from 'node:test';
import { collisionThroughWorker } from './helpers/collision-worker.mjs';
import { readGLBBytes } from './helpers/glb-bytes.mjs';

registerHooks({ resolve(specifier, context, next) {
  if (specifier === 'three') return { url: new URL('../viewer/vendor/three/build/three.module.js', import.meta.url).href, shortCircuit: true };
  if (specifier === 'building-policy') return { url: new URL('../reconstructions/bundeshaus/public/policy/model-policy.js', import.meta.url).href, shortCircuit: true };
  if (specifier.startsWith('three/addons/')) return { url: new URL('../viewer/vendor/three/examples/jsm/' + specifier.slice(13), import.meta.url).href, shortCircuit: true };
  return next(specifier, context);
} });
globalThis.ProgressEvent ??= class { constructor(type, init) { this.type = type; Object.assign(this, init); } };

const THREE = await import('three');
const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js');
const { MeshoptDecoder } = await import('../viewer/vendor/meshoptimizer/meshopt_decoder.mjs');
const { Octree } = await import('three/addons/math/Octree.js');
const { visibleInMode, collisionCandidate, WALK_STARTS, LEVELS, isStaircaseSculpture, isPublicEntrance, belongsToUpperRoom } = await import('../reconstructions/bundeshaus/public/policy/model-policy.js');
const { createCollisionWorld, Walker } = await import('../viewer/js/walking.js');
const { OrbitControls } = await import('three/addons/controls/OrbitControls.js');
const { captureView, restoreView, navigateView } = await import('../viewer/js/view-navigation.js');
const { createSurroundingsStyle } = await import('../viewer/js/surroundings-style.js');
const { modelScope } = await import('../viewer/js/model-scope.js');
const { parseMetadata, describeElement } = await import('../viewer/js/model-metadata.js');
const { pickElement, highlightElement } = await import('../viewer/js/inspection.js');
const { parseCatalog, chooseModel } = await import('../viewer/js/model-catalog.js');
const { localParts, localInstant, dayOfYear, daysInYear, solarDirection, solarState, calendarSelection, calendarDate, studioSunFor } = await import('../viewer/js/solar-time.js');
const { Daylight } = await import('../viewer/js/daylight.js');
const { prepareStaticModel } = await import('../viewer/js/asset-loader.js');

// Exercise the real GLTFLoader and actual model geometry. Browser image decode
// and WebGL rendering are separate checks, so omit textures only in this test.
const catalog = parseCatalog(JSON.parse(await readFile(new URL('../reconstructions/bundeshaus/public/models/catalog.json', import.meta.url), 'utf8')));
// Only the latest version is published. The geometry tests use retired versions (v003, v010, up to v020)
// from the local, gitignored reconstructions/bundeshaus/work/archive/models/ and are skipped where it is missing, as in a fresh clone.
const archiveRoot = new URL('../reconstructions/bundeshaus/work/archive/models/', import.meta.url);
const archive = await readFile(new URL('catalog.json', archiveRoot), 'utf8').then(text => parseCatalog(JSON.parse(text)), () => null);
const archiveTest = archive ? test : (name, fn) => test(name, { skip: 'needs the local model archive (reconstructions/bundeshaus/work/archive/models/)' }, fn);
const meshes = [];
let collision;
if (archive) {
  const bytes = await readFile(new URL(archive.find(entry => entry.version === 3).building, archiveRoot));
  const jsonLength = bytes.readUInt32LE(12);
  const doc = JSON.parse(bytes.subarray(20, 20 + jsonLength).toString());
  const binStart = 20 + jsonLength + 8;
  doc.buffers[0].uri = 'data:application/octet-stream;base64,' + bytes.subarray(binStart, binStart + doc.buffers[0].byteLength).toString('base64');
  delete doc.materials; delete doc.textures; delete doc.images; delete doc.samplers;
  for (const mesh of doc.meshes) for (const primitive of mesh.primitives) delete primitive.material;
  const { scene } = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(JSON.stringify(doc), '');
  scene.updateMatrixWorld(true);
  scene.traverse(mesh => {
    if (!mesh.isMesh) return;
    mesh.name = mesh.userData.viewer_source_name || mesh.name.replaceAll('_', ' ');
    mesh.userData.bounds = new THREE.Box3().setFromObject(mesh);
    meshes.push(mesh);
  });
  collision = createCollisionWorld(meshes);
  console.log(`Real model: ${meshes.length} meshes; collision index: ${collision.meshes} meshes / ${collision.triangles} triangles`);
}

archiveTest('all building geometry is restored when leaving dollhouse for 3D or walk', () => {
  assert.equal(meshes.length, 662);
  const shell = meshes.filter(mesh => mesh.userData.viewer_dollhouse_hidden);
  assert.ok(shell.length > 200);
  for (const mesh of shell) {
    assert.equal(visibleInMode(mesh, 'dollhouse'), isStaircaseSculpture(mesh), mesh.name);
    assert.equal(visibleInMode(mesh, 'orbit'), true, mesh.name);
    assert.equal(visibleInMode(mesh, 'walk'), true, mesh.name);
  }
});

archiveTest('floor plan retains exterior walls and removes roofs, ceilings and upper rooms', () => {
  const principal = meshes.filter(mesh => visibleInMode(mesh, 'plan', 'principal'));
  assert.ok(principal.length > 150);
  assert.ok(principal.some(mesh => mesh.userData.viewer_role === 'exterior'));
  assert.ok(principal.some(mesh => mesh.name === 'NR floor'));
  assert.ok(!principal.some(mesh => ['roof', 'ceiling'].includes(mesh.userData.viewer_role)));
  assert.ok(!principal.some(mesh => mesh.name === '301 parquet floor'));
  const upper = meshes.filter(mesh => visibleInMode(mesh, 'plan', 'upper'));
  assert.ok(upper.some(mesh => mesh.name === '301 parquet floor'));
  assert.ok(!upper.some(mesh => mesh.name === 'NR floor'));
});

for (const [name, start] of Object.entries(WALK_STARTS)) {
  archiveTest(`real-model walking start is clear and supported: ${name}`, () => {
    const camera = new THREE.PerspectiveCamera();
    const walker = new Walker(camera, collision.world);
    assert.equal(walker.spawn(start.position, start.target), true, `No valid spawn near ${start.position}`);
    const original = camera.position.clone();
    for (let i = 0; i < 300; i++) walker.update(1 / 60, new Set());
    assert.ok(Math.abs(camera.position.y - original.y) < 0.15, `Start falls from ${original.y} to ${camera.position.y}`);
    assert.ok(walker.grounded);
  });
}

function testWorld() {
  const group = new THREE.Group();
  const floor = new THREE.Mesh(new THREE.BoxGeometry(20, 0.2, 20));
  floor.position.y = -0.1;
  const wall = new THREE.Mesh(new THREE.BoxGeometry(10, 4, 0.2));
  wall.position.set(0, 2, -2);
  group.add(floor, wall);
  return new Octree().fromGraphNode(group);
}

test('walking stops at a wall and survives a large paused-frame delta', () => {
  const camera = new THREE.PerspectiveCamera();
  const walker = new Walker(camera, testWorld());
  assert.ok(walker.spawn([0, 0, 0], [0, 1.65, -5]));
  for (let i = 0; i < 240; i++) walker.update(1 / 60, new Set(['KeyW', 'ShiftLeft']));
  assert.ok(camera.position.z > -1.7 && camera.position.z < -1, `Wall penetration: z=${camera.position.z}`);
  walker.update(10, new Set(['KeyW', 'ShiftLeft']));
  assert.ok(camera.position.z > -1.7);
  assert.ok(camera.position.y > 1.5 && camera.position.y < 1.8);
});

test('fly mode passes walls, and returning to walking restores a supported position', () => {
  const camera = new THREE.PerspectiveCamera();
  const walker = new Walker(camera, testWorld());
  walker.spawn([0, 0, 0], [0, 1.65, -5]);
  for (let i = 0; i < 60; i++) walker.update(1 / 60, new Set());
  walker.setFlying(true);
  for (let i = 0; i < 90; i++) walker.update(1 / 60, new Set(['KeyW']));
  assert.ok(camera.position.z < -3);
  walker.setFlying(false);
  assert.ok(camera.position.z > -1);
  assert.ok(camera.position.y > 1.5);
});

test('walking climbs ordinary low stair risers', () => {
  const group = new THREE.Group();
  const floor = new THREE.Mesh(new THREE.BoxGeometry(20, 0.2, 20));
  floor.position.y = -0.1;
  group.add(floor);
  for (let i = 0; i < 5; i++) {
    const height = (i + 1) * 0.15;
    const tread = new THREE.Mesh(new THREE.BoxGeometry(4, height, 0.5));
    tread.position.set(0, height / 2, -1 - i * 0.5);
    group.add(tread);
  }
  const camera = new THREE.PerspectiveCamera();
  const walker = new Walker(camera, new Octree().fromGraphNode(group));
  walker.spawn([0, 0, 0], [0, 1.65, -5]);
  for (let i = 0; i < 65; i++) walker.update(1 / 60, new Set(['KeyW']));
  assert.ok(camera.position.z < -2.2, `Did not advance up stairs: ${camera.position.toArray()}`);
  assert.ok(camera.position.y > 2.1, `Did not climb stairs: ${camera.position.toArray()}`);
});

// A floor along z with solid boxes [width, height, depth, x, y, z] on and over it.
function boxes(...list) {
  const group = new THREE.Group();
  for (const [w, h, d, x, y, z] of [[20, 0.2, 40, 0, -0.1, 0], ...list]) { const box = new THREE.Mesh(new THREE.BoxGeometry(w, h, d)); box.position.set(x, y, z); group.add(box); }
  return new Octree().fromGraphNode(group);
}

test('the visitor ducks under a low beam, stands up behind it, and stops where it is too low', () => {
  for (const [under, passes] of [[1.7, true], [1.62, true], [1.5, false]]) {
    const camera = new THREE.PerspectiveCamera(), walker = new Walker(camera, boxes([20, 2, 0.5, 0, under + 1, -2])), heights = [];
    assert.ok(walker.spawn([0, 0, 0], [0, 1.65, -5]));
    for (let i = 0; i < 150; i++) { walker.update(1 / 60, new Set(['KeyW'])); heights.push(camera.position.y); }
    assert.equal(camera.position.z < -3, passes, `beam at ${under}: z=${camera.position.z}`);
    if (passes) assert.ok(Math.min(...heights) < 1.4 && Math.abs(camera.position.y - 1.65) < 0.03, `ducked and upright again: ${camera.position.y}`);
    assert.ok(heights.every((y, i) => !i || Math.abs(y - heights[i - 1]) < 0.12), 'the camera does not jump');
  }
});

test('a wall, a low table and a narrow gap are no reason to duck', () => {
  for (const world of [testWorld(), boxes([3, 0.8, 1, 0, 0.4, -2]), boxes([4, 3, 0.2, -2.25, 1.5, -2], [4, 3, 0.2, 2.25, 1.5, -2])]) {
    const camera = new THREE.PerspectiveCamera(), walker = new Walker(camera, world);
    walker.spawn([0, 0, 0], [0, 1.65, -5]);
    for (let i = 0; i < 150; i++) { walker.update(1 / 60, new Set(['KeyW'])); assert.ok(!walker.ducked); }
    assert.ok(camera.position.z > -2);
  }
});

test('the head does not stop the visitor on a stair under a slab, up or down', () => {
  // Five steps of 0.16 × 0.28 m up to a landing at 0.80 m; the slab above leaves 1.90 m over the third step.
  const steps = [0, 1, 2, 3, 4].map(k => [4, 0.16 * (k + 1), 0.28, 0, 0.08 * (k + 1), -1 - 0.28 * k]);
  const world = () => boxes(...steps, [4, 0.8, 6, 0, 0.4, -5.26], [4, 0.3, 1.6, 0, 2.53, -0.9]);
  for (const [from, towards, done] of [[[0, 0, 1], -9, c => c.position.z < -3 && c.position.y > 2.4], [[0, 0.8, -4], 9, c => c.position.z > 0.5 && c.position.y < 1.7]]) {
    const camera = new THREE.PerspectiveCamera(), walker = new Walker(camera, world());
    assert.ok(walker.spawn(from, [0, from[1] + 1.65, towards]));
    for (let i = 0; i < 150; i++) walker.update(1 / 60, new Set(['KeyW']));
    assert.ok(done(camera), `${camera.position.toArray()}`);
  }
});

test('a visitor brought into a low room is ducked from the start', () => {
  const camera = new THREE.PerspectiveCamera(), walker = new Walker(camera, boxes([20, 0.2, 40, 0, 1.8, 0]));
  assert.ok(walker.spawn([0, 0, 0], [0, 1.3, -5]));
  for (let i = 0; i < 30; i++) walker.update(1 / 60, new Set(['KeyW']));
  assert.ok(walker.ducked && Math.abs(camera.position.x) < 0.05 && camera.position.z < -0.5 && Math.abs(camera.position.y - 1.3) < 0.03, `${camera.position.toArray()}`);
});

// A corridor of floor plates along z with a hole in it, and a floor below when `below` is given.
async function corridorWithHole(below) {
  const group = new THREE.Group();
  for (const [z, depth] of [[1, 8], [-9, 6]]) { const floor = new THREE.Mesh(new THREE.BoxGeometry(4, 0.2, depth)); floor.position.set(0, -0.1, z); group.add(floor); }
  if (below) { const cellar = new THREE.Mesh(new THREE.BoxGeometry(20, 0.2, 30)); cellar.position.y = below - 0.1; group.add(cellar); }
  group.updateMatrixWorld(true);
  return (await collisionThroughWorker(group.children, () => true)).world;
}

function warnings(run) {
  const list = [], { warn } = console;
  console.warn = text => list.push(text);
  try { run(); } finally { console.warn = warn; }
  return list;
}

test('a visitor who falls through a missing floor comes back once, away from the edge, with one warning', async () => {
  for (const below of [null, -3]) {
    const camera = new THREE.PerspectiveCamera(), walker = new Walker(camera, await corridorWithHole(below)), keys = new Set(['KeyW']);
    assert.ok(walker.spawn([0.1, 0, 4], [0.1, 1.65, -5]));
    let returned = 0, lowest = 0;
    const list = warnings(() => { for (let i = 0; i < 600; i++) { if (walker.update(1 / 60, keys)) returned++; lowest = Math.min(lowest, camera.position.y); } });
    assert.equal(returned, 1, 'no loop: held keys are released');
    assert.equal(keys.size, 0);
    assert.ok(lowest > -1.5, `brought back soon after the fall, not after ${lowest} m`);
    assert.ok(camera.position.z > -3 + 0.9 && Math.abs(camera.position.y - 1.65) < 0.05, `stands safely: ${camera.position.toArray()}`);
    assert.equal(list.length, 1);
    assert.match(list[0], /fell at 0\.1, (2\.9|3\.\d), /, 'the place in model metres, z up');
  }
});

test('falling again at the same place leads further back and does not repeat the warning', async () => {
  const camera = new THREE.PerspectiveCamera(), walker = new Walker(camera, await corridorWithHole()), places = [];
  walker.spawn([0.1, 0, 4], [0.1, 1.65, -5]);
  const list = warnings(() => {
    for (let fall = 0; fall < 3; fall++) for (let i = 0; i < 600; i++) if (walker.update(1 / 60, new Set(['KeyW']))) { places.push(camera.position.z); break; }
  });
  assert.equal(places.length, 3);
  assert.ok(places.every(z => z > -2.1), `every return is on the floor: ${places}`);
  assert.ok(list.length <= 2, 'the same edge is reported once');
});

test('steps, jumps and a low wall are no fall', async () => {
  const camera = new THREE.PerspectiveCamera(), walker = new Walker(camera, await corridorWithHole(-1.6));
  walker.spawn([0.1, 0, 4], [0.1, 1.65, -5]);
  const list = warnings(() => { for (let i = 0; i < 400; i++) assert.equal(walker.update(1 / 60, new Set(i % 40 ? ['KeyW'] : ['KeyW', 'Space'])), false); });
  assert.deepEqual(list, []);
  assert.ok(camera.position.y < 0.2, 'stands on the lower floor');
});

test('returning to a floor plan restores its scale and position after another floor and a resize', () => {
  const camera = new THREE.OrthographicCamera(-80, 80, 50, -50, 0.1, 1000);
  camera.up.set(0, 0, -1);
  camera.position.set(12, 160, -18);
  const control = new OrbitControls(camera);
  control.target.set(12, 10, -18);
  control.update();
  camera.zoom = 2;
  const saved = captureView(camera, control, 'principal');
  camera.top = 200;
  camera.bottom = -200;
  camera.zoom = 0.5;
  camera.position.set(100, 200, 100);
  control.target.set(100, 0, 100);
  restoreView(saved, camera, control, 0.6);
  assert.equal(saved.level, 'principal');
  assert.equal(camera.top, 50);
  assert.equal(camera.bottom, -50);
  assert.equal(camera.right, 30);
  assert.equal(camera.left, -30);
  assert.equal(camera.zoom, 2);
  assert.ok(camera.position.distanceTo(saved.position) < 1e-8);
  assert.ok(control.target.equals(saved.target));
});

test('zoom controls keep the target fixed and respect perspective distance limits', () => {
  const camera = new THREE.PerspectiveCamera(45, 1.6, 0.1, 1000);
  camera.position.set(30, 30, 30);
  const control = new OrbitControls(camera);
  control.minDistance = 2;
  control.maxDistance = 100;
  const target = control.target.clone();
  for (let i = 0; i < 100; i++) navigateView(camera, control, { zoom: 0.8 });
  assert.ok(Math.abs(camera.position.distanceTo(target) - 2) < 1e-8);
  for (let i = 0; i < 100; i++) navigateView(camera, control, { zoom: 1.25 });
  assert.ok(Math.abs(camera.position.distanceTo(target) - 100) < 1e-8);
  assert.ok(control.target.equals(target));
});

test('keyboard navigation pans a plan in screen directions without tilting it', () => {
  const camera = new THREE.OrthographicCamera(-50, 50, 50, -50, 0.1, 1000);
  camera.up.set(0, 0, -1);
  camera.position.set(0, 100, 0);
  const control = new OrbitControls(camera);
  control.enableRotate = false;
  control.minZoom = 0.4;
  control.maxZoom = 12;
  const direction = camera.getWorldDirection(new THREE.Vector3());
  navigateView(camera, control, { vertical: 1 });
  assert.ok(control.target.z < 0, 'screen-up moves toward the top of the plan');
  navigateView(camera, control, { horizontal: 1 });
  assert.ok(control.target.x > 0);
  assert.ok(direction.distanceTo(camera.getWorldDirection(new THREE.Vector3())) < 1e-8);
  for (let i = 0; i < 100; i++) navigateView(camera, control, { zoom: 0.8 });
  assert.equal(camera.zoom, 12);
  for (let i = 0; i < 100; i++) navigateView(camera, control, { zoom: 1.25 });
  assert.equal(camera.zoom, 0.4);
});

test('keyboard rotation stays above the ground and Shift-style pan preserves distance', () => {
  const camera = new THREE.PerspectiveCamera(45, 1.6, 0.1, 1000);
  camera.position.set(30, 30, 30);
  const control = new OrbitControls(camera);
  control.maxPolarAngle = Math.PI * 0.495;
  const distance = camera.position.distanceTo(control.target);
  for (let i = 0; i < 100; i++) navigateView(camera, control, { vertical: -1 });
  assert.ok(camera.position.y > control.target.y);
  assert.ok(Math.abs(camera.position.distanceTo(control.target) - distance) < 1e-8);
  const offset = camera.position.clone().sub(control.target);
  navigateView(camera, control, { horizontal: 1, vertical: 1, pan: true });
  assert.ok(camera.position.clone().sub(control.target).distanceTo(offset) < 1e-8);
});

archiveTest('inspecting the building cannot move or turn a separate walking camera', () => {
  const walkCamera = new THREE.PerspectiveCamera();
  const walker = new Walker(walkCamera, collision.world);
  const start = WALK_STARTS.hall;
  assert.ok(walker.spawn(start.position, start.target));
  walker.update(0.05, new Set(['KeyW']));
  const position = walkCamera.position.clone();
  const heading = walkCamera.quaternion.clone();
  const inspectCamera = new THREE.PerspectiveCamera();
  inspectCamera.position.set(30, 30, 30);
  const control = new OrbitControls(inspectCamera);
  navigateView(inspectCamera, control, { horizontal: 1, zoom: 0.8 });
  assert.ok(walkCamera.position.equals(position));
  assert.ok(walkCamera.quaternion.equals(heading));
  assert.ok(walker.capsule.end.equals(position));
});

test('muted surroundings restore exact original materials, colors and textures', () => {
  const texture = new THREE.Texture();
  const original = new THREE.MeshStandardMaterial({ color: 0x984325, map: texture });
  const other = new THREE.MeshStandardMaterial({ color: 0x124466 });
  const geometry = new THREE.BoxGeometry();
  const root = new THREE.Group();
  const single = new THREE.Mesh(geometry, original);
  const grouped = new THREE.Mesh(geometry, [original, other]);
  const building = new THREE.Mesh(geometry, original); // deliberately shares a material
  root.add(single, grouped);
  const originalArray = grouped.material;
  const originalColor = original.color.clone();
  const style = createSurroundingsStyle(root);
  style.setMuted(true);
  assert.equal(style.materials.length, 2);
  assert.notEqual(single.material, original);
  assert.equal(single.material.map, null);
  assert.equal(grouped.material[0], single.material);
  assert.equal(building.material, original, 'the building is unaffected');
  assert.equal(original.map, texture);
  assert.ok(original.color.equals(originalColor));
  for (let i = 0; i < 5; i++) { style.setMuted(false); style.setMuted(true); }
  style.setMuted(false);
  assert.equal(single.material, original);
  assert.equal(grouped.material, originalArray);
  assert.equal(single.material.map, texture);
});

test('the grey also reaches the site and neighbours delivered in the building file', () => {
  const material = new THREE.MeshStandardMaterial({ color: 0x984325 });
  const root = new THREE.Group();
  const [wall, garden, neighbour] = ['building', 'site', 'surroundings'].map(scope => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(), material);
    mesh.userData.viewer_model_scope = scope; root.add(mesh);
    return mesh;
  });
  const style = createSurroundingsStyle(root, mesh => modelScope(mesh) !== 'building');
  style.setMuted(true);
  assert.equal(wall.material, material, 'the building keeps its material');
  assert.notEqual(garden.material, material);
  assert.equal(neighbour.material, garden.material);
  style.setMuted(false);
  assert.ok([wall, garden, neighbour].every(mesh => mesh.material === material));
  style.dispose();
});

test('muted leaves keep their outline and lose their colours', () => {
  const pixels = new Uint8ClampedArray([10, 200, 30, 0, 10, 200, 30, 255]);
  const picture = { width: 2, height: 1 };
  const context = { drawImage() {}, getImageData: () => ({ data: pixels }), putImageData() {} };
  const before = globalThis.document;
  globalThis.document = { createElement: () => ({ getContext: () => context }) };
  try {
    const map = Object.assign(new THREE.Texture(picture), { flipY: false, wrapS: THREE.RepeatWrapping });
    const leaf = new THREE.MeshStandardMaterial({ map, alphaTest: 0.5, side: THREE.DoubleSide });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(), leaf);
    const style = createSurroundingsStyle(new THREE.Group().add(mesh));
    style.setMuted(true);
    assert.equal(mesh.material.map, null);
    assert.equal(mesh.material.alphaTest, 0.5);
    assert.equal(mesh.material.alphaMap.wrapS, THREE.RepeatWrapping);
    assert.equal(mesh.material.alphaMap.flipY, false);
    assert.deepEqual([...pixels], [0, 0, 0, 255, 255, 255, 255, 255], 'alpha in the green channel');
    style.setMuted(false);
    assert.equal(mesh.material, leaf);
    style.dispose();
  } finally { globalThis.document = before; }
});

test('metadata rejects ambiguous cameras and properties without inference evidence', () => {
  const metadata = parseMetadata({ schemaVersion: 1, coordinates: 'gltf-y-up-meters',
    views: [
      { id: 'good', title: 'Overview', camera: { mode: 'orbit', frame: 'building' } },
      { id: 'bad-plan', title: 'Invalid', camera: { mode: 'plan', level: 'all', frame: 'building' } },
      { id: 'bad-camera', title: 'Invalid', camera: { mode: 'orbit', position: [0, 1, 0], target: [0, 1, 0] } },
    ],
    pointsOfInterest: [{ id: 'good', title: 'Duplicate', camera: { mode: 'orbit', frame: 'site' } }],
    objects: [{ id: 'door-1', title: 'Door', properties: [
      { label: 'Material', value: 'Oak', basis: 'inferred', source: 'Photo' },
      { label: 'Material', value: 'Timber', basis: 'inferred', confidence: 'medium', source: 'Photo' },
    ] }],
  });
  assert.equal(metadata.views.length, 1);
  assert.equal(metadata.pointsOfInterest.length, 0);
  assert.equal(metadata.objects.get('door-1').properties.length, 1);
  assert.equal(metadata.issues.length, 4);
  assert.throws(() => parseMetadata({ schemaVersion: 1, coordinates: 'blender-z-up' }));
});

test('metadata keeps an authored opening view and ignores start flags without an explicit orbit camera', () => {
  const metadata = parseMetadata({ schemaVersion: 1, coordinates: 'gltf-y-up-meters',
    views: [
      { id: 'site', title: 'Site', start: true, camera: { mode: 'orbit', frame: 'site' } },
      { id: 'exterior', title: 'Exterior', start: true, camera: { mode: 'orbit', position: [46, 38, 52], target: [-8, 2, -4] } },
      { id: 'top', title: 'Top', camera: { mode: 'orbit', position: [0, 50, 0], target: [0, 0, 1] } },
    ],
  });
  assert.deepEqual(metadata.views.map(view => [view.id, view.start === true]), [['site', false], ['exterior', true], ['top', false]]);
  assert.equal(metadata.issues.length, 1);
});

test('element fallback labels guesses and world-aligned model measurements', () => {
  const door = new THREE.Mesh(new THREE.BoxGeometry(1, 2, 0.1), new THREE.MeshStandardMaterial());
  door.name = 'Timber door leaf';
  door.userData.bounds = new THREE.Box3().setFromObject(door);
  const info = describeElement(door, { objects: new Map() });
  assert.equal(info.properties[0].value, 'Door');
  assert.equal(info.properties[0].basis, 'inferred');
  assert.equal(info.properties[0].confidence, 'medium');
  assert.equal(info.properties[1].basis, 'measured');
  assert.equal(info.properties[1].value, '1.00 × 2.00 × 0.10 m');
});

archiveTest('picking ignores invisible meshes and surfaces outside the visible floor cut', () => {
  const floor = new THREE.Mesh(new THREE.BoxGeometry(10, 0.2, 10), new THREE.MeshStandardMaterial({ side: THREE.DoubleSide }));
  const roof = new THREE.Mesh(new THREE.BoxGeometry(10, 1, 10), new THREE.MeshStandardMaterial({ side: THREE.DoubleSide }));
  roof.position.y = 5;
  roof.material.clippingPlanes = [new THREE.Plane(new THREE.Vector3(0, -1, 0), 2)];
  floor.updateMatrixWorld(true); roof.updateMatrixWorld(true);
  const ray = new THREE.Raycaster(new THREE.Vector3(0, 10, 0), new THREE.Vector3(0, -1, 0));
  assert.equal(pickElement(ray, [roof, floor]), floor);
  roof.material.clippingPlanes = null;
  assert.equal(pickElement(ray, [roof, floor]), roof);
  roof.visible = false;
  assert.equal(pickElement(ray, [roof, floor]), floor);
});

test('inspection highlighting overlays the element, keeps its own look and cleans up on close', () => {
  const material = new THREE.MeshStandardMaterial({ color: 0xabcdef });
  const first = new THREE.Mesh(new THREE.BoxGeometry(), material);
  const second = new THREE.Mesh(first.geometry, material);
  const restore = highlightElement(first);
  assert.equal(first.material, material);
  assert.equal(second.material, material);
  assert.equal(material.emissive.getHex(), 0);
  const [tint, edges, hidden] = first.children;
  assert.equal(tint.geometry, first.geometry);
  assert.equal(tint.material.color.getHex(), 0x38d9ff);
  assert.ok(tint.material.transparent && tint.material.opacity < 0.5, 'a light tint, never an opaque fill');
  assert.equal(tint.material.depthWrite, false); assert.equal(tint.material.polygonOffset, true);
  assert.equal(edges.geometry.attributes.position.count, 24, 'a box outlines its twelve edges');
  assert.equal(edges.material.depthTest, true);
  assert.equal(hidden.material.depthTest, false); assert.ok(hidden.material.opacity < 0.5);
  assert.ok(first.children.every(part => part.material.toneMapped === false));
  restore();
  assert.equal(first.material, material);
  assert.equal(first.children.length, 0);
  restore(); // Closing/unloading twice must be harmless.
});

test('a selection highlight follows its element into and out of Floor plan clipping', () => {
  const material = new THREE.MeshStandardMaterial();
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(), material);
  const restore = highlightElement(mesh);
  const parts = mesh.children;
  assert.ok(parts.every(part => !part.material.clippingPlanes?.length), 'selected unclipped');
  // Floor plan clips the element after it was selected; the overlay follows when it is drawn next.
  const cut = [new THREE.Plane(new THREE.Vector3(0, -1, 0), 0.2)];
  material.clippingPlanes = cut;
  for (const part of parts) part.onBeforeRender();
  assert.ok(parts.every(part => part.material.clippingPlanes === cut));
  material.clippingPlanes = null;
  for (const part of parts) part.onBeforeRender();
  assert.ok(parts.every(part => !part.material.clippingPlanes?.length), 'back to the full element');
  restore();
});

test('authored interior sculptures are retained even when they share a collection with exterior figures', () => {
  const art = { name: 'New interior artwork', userData: { viewer_category: 'sculpture', viewer_role: 'decoration',
    viewer_environment: 'interior', viewer_dollhouse_hidden: false, viewer_source_collections: ['04 | Sculpture approximations'] } };
  assert(visibleInMode(art, 'dollhouse'));
  assert(!visibleInMode({ ...art, userData: { ...art.userData, viewer_environment: 'exterior' } }, 'dollhouse'));
});

test('dollhouse removes new facade assemblies while retaining interior columns and gallery circulation', () => {
  const column = { name: 'Corinthian column', userData: { viewer_role: 'decoration', viewer_category: 'column',
    viewer_environment: 'exterior', viewer_dollhouse_hidden: false, viewer_source_collections: ['02d | South facade precision v009'] } };
  assert.equal(visibleInMode(column, 'dollhouse'), false);
  assert.equal(visibleInMode(column, 'orbit'), true);
  assert.equal(visibleInMode(column, 'walk'), true);
  assert.equal(visibleInMode(column, 'plan'), true, 'Floor plan retains the envelope for slicing');
  const interior = { ...column, userData: { ...column.userData, viewer_environment: 'interior', viewer_source_collections: ['07 | Kuppelhalle and ceremonial stairs'] } };
  assert.equal(visibleInMode(interior, 'dollhouse'), true);
  const gallery = { name: 'Connector NE upper gallery structural deck', userData: { ...column.userData,
    viewer_dollhouse_hidden: true, viewer_source_collections: ['02b | Connecting galleries'], viewer_floor_ids: ['lower'],
    bounds: new THREE.Box3(new THREE.Vector3(-30, 7.3, -20), new THREE.Vector3(-20, 7.6, -15)) } };
  assert.equal(visibleInMode(gallery, 'dollhouse', 'principal'), true);
  assert.equal(visibleInMode(gallery, 'plan', 'principal'), true);
  assert.equal(visibleInMode(gallery, 'dollhouse', 'lower'), false, 'World bounds still restrict floor membership');
  assert.equal(visibleInMode(gallery, 'dollhouse', 'upper'), false);
  assert.equal(collisionCandidate(gallery), true);
  assert.equal(visibleInMode({ ...gallery, name: 'Connector NE upper cornice tier 01' }, 'dollhouse'), false);
  assert.equal(visibleInMode({ ...gallery, name: 'Connector NE recessed flat roof deck' }, 'dollhouse'), false);
});

test('chamber gallery storey tags do not hide its decks and railings from the principal cutaway', () => {
  const deck = { name: 'NR v019 west gallery corner deck | Oak', userData: {
    viewer_role: 'floor', viewer_floor_ids: ['upper'], viewer_room_ids: ['national-council'],
    bounds: new THREE.Box3(new THREE.Vector3(0, 13.8, 0), new THREE.Vector3(3, 13.96, 3)) } };
  for (const mode of ['dollhouse', 'plan']) {
    assert(visibleInMode(deck, mode, 'principal'));
    assert(!visibleInMode(deck, mode, 'lower'));
    assert(!visibleInMode(deck, mode, 'upper'), 'Room 301 stays separate');
    assert(!visibleInMode({ ...deck, userData: { ...deck.userData, viewer_role: 'ceiling' } }, mode, 'principal'));
  }
  assert(collisionCandidate(deck), 'Authored deck supports walking');
  assert(collisionCandidate({ name: 'NR v019 dais president | Blue carpet', userData: { viewer_role: 'floor' } }));
  const other = { ...deck, userData: { ...deck.userData, viewer_room_ids: ['different-room'] } };
  assert(!visibleInMode(other, 'dollhouse', 'principal'), 'Compatibility correction is scoped to the chamber');
});

test('version catalog selects the highest number and honors explicit previous versions', () => {
  const entry = { id: 'model-9', label: 'v009', version: 9, building: './model-9/building.glb', surroundings: './model-9/surroundings.glb', metadata: './model-9/viewer.json', levels: ['all', 'principal'] };
  const models = parseCatalog({ schemaVersion: 1, models: [entry, { ...entry, id: 'model-10', version: 10, label: 'v010' }, { ...entry, id: 'invalid', building: 'https://example.com/model.glb' }] });
  assert.equal(models.length, 2);
  assert.equal(chooseModel(models, null).version, 10);
  assert.equal(chooseModel(models, 'model-9').version, 9);
  assert.equal(chooseModel(models, 'missing').version, 10);
});

const bern = { latitude: 46.946495525973354, longitude: 7.444211945710425, timeZone: 'Europe/Zurich', enuToModelDegrees: -7 };
const calendarDay = (month, day, year = 2026) => dayOfYear({ year, month, day });

test('date pickers and season sliders agree without browser time zone offsets', () => {
  for (const value of ['1900-01-01', '2026-12-31', '2028-02-29', '2100-12-31']) {
    const selected = calendarSelection(value);
    assert.equal(calendarDate(selected.year, selected.day), value);
  }
  for (const value of ['', '2026-02-29', '2026-13-01', '2026-04-31', '2026-00-01', '1899-12-31', '2101-01-01']) {
    assert.equal(calendarSelection(value), null, value);
  }
  assert.equal(calendarDate(2026, 366), '2026-12-31');
  assert.equal(calendarSelection('2028-02-29').day, 60);
});

test('every Bundeshaus version retains valid daylight georeferencing', () => {
  for (const entry of [...catalog, ...(archive || [])]) {
    assert.ok(entry.location, `${entry.id} needs its authored geographic frame`);
    const result = solarState({ year: 2026, day: 172, minutes: 810, location: entry.location });
    assert.ok(Number.isFinite(result.altitude) && result.direction.every(Number.isFinite));
  }
});

test('daylight uses Bern civil time, including the spring gap and autumn repeated hour', () => {
  assert.equal(localInstant(2026, calendarDay(1, 15), 720, bern.timeZone).date.toISOString(), '2026-01-15T11:00:00.000Z');
  assert.equal(localInstant(2026, calendarDay(7, 15), 720, bern.timeZone).date.toISOString(), '2026-07-15T10:00:00.000Z');
  const gap = localInstant(2026, calendarDay(3, 29), 150, bern.timeZone);
  assert.equal(gap.adjusted, true);
  assert.equal(gap.date.toISOString(), '2026-03-29T01:30:00.000Z');
  assert.equal(localParts(gap.date, bern.timeZone).hour, 3);
  const fold = localInstant(2026, calendarDay(10, 25), 150, bern.timeZone);
  assert.equal(fold.repeated, true);
  assert.equal(fold.date.toISOString(), '2026-10-25T00:30:00.000Z');
});

test('the date slider includes leap day and reaches the last minute of the year', () => {
  assert.equal(daysInYear(2028), 366);
  assert.equal(daysInYear(2100), 365);
  assert.equal(calendarDay(2, 29, 2028), 60);
  const leap = localInstant(2028, 60, 720, bern.timeZone);
  assert.equal(leap.date.toISOString(), '2028-02-29T11:00:00.000Z');
  const last = localParts(localInstant(2028, 366, 1439, bern.timeZone).date, bern.timeZone);
  assert.deepEqual(last, { day: 31, month: 12, year: 2028, hour: 23, minute: 59 });
});

test('geographic sun direction follows the actual ENU-to-model rotation and glTF axes', () => {
  const north = new THREE.Vector3().fromArray(solarDirection(0, 0, -7));
  assert.ok(Math.abs(north.x - 0.1218693434) < 1e-8);
  assert.ok(Math.abs(north.z + 0.9925461516) < 1e-8);
  assert.ok(new THREE.Vector3().fromArray(solarDirection(90, 0, 0)).distanceTo(new THREE.Vector3(1, 0, 0)) < 1e-10);
  assert.ok(new THREE.Vector3().fromArray(solarDirection(180, 0, 0)).distanceTo(new THREE.Vector3(0, 0, 1)) < 1e-10);
  const raised = new THREE.Vector3().fromArray(solarDirection(135, 35, -7));
  assert.ok(Math.abs(raised.length() - 1) < 1e-10);
  assert.ok(Math.abs(raised.y - Math.sin(35 * Math.PI / 180)) < 1e-10);
});

test('solar positions vary by season and sunrise/sunset stay on the selected civil date', () => {
  const summer = solarState({ year: 2026, day: calendarDay(6, 21), minutes: 810, location: bern });
  const winter = solarState({ year: 2026, day: calendarDay(12, 21), minutes: 750, location: bern });
  assert.ok(summer.altitude > 65 && summer.altitude < 68);
  assert.ok(winter.altitude > 19 && winter.altitude < 21);
  assert.ok(Math.abs(summer.azimuth - 180) < 3 && Math.abs(winter.azimuth - 180) < 3);
  for (const month of [6, 12]) {
    const midnight = solarState({ year: 2026, day: calendarDay(month, 21), minutes: 0, location: bern });
    const evening = solarState({ year: 2026, day: calendarDay(month, 21), minutes: 1439, location: bern });
    assert.ok(midnight.altitude < 0);
    assert.equal(localParts(midnight.times.sunrise, bern.timeZone).day, 21);
    assert.equal(localParts(midnight.times.sunset, bern.timeZone).day, 21);
    assert.equal(midnight.times.sunrise.getTime(), evening.times.sunrise.getTime());
    assert.equal(midnight.times.sunset.getTime(), evening.times.sunset.getTime());
  }
});

test('daylight toggles restore studio lights and frame shadows across the visible site', () => {
  const daylightScene = new THREE.Scene();
  daylightScene.background = new THREE.Color(0);
  daylightScene.environmentIntensity = 0.8;
  const light = new THREE.DirectionalLight(0xfff4e1, 2.5);
  // As applyStudioLights leaves it: the sun always casts, shadows are switched on the renderer.
  light.position.set(85, 110, 0); light.target.position.set(0, 10, 0); light.castShadow = true;
  const fill = new THREE.HemisphereLight(0xe8edff, 0x9c866b, 1.6);
  const renderer = { shadowMap: { needsUpdate: false, enabled: true } };
  const bounds = new THREE.Box3(new THREE.Vector3(-400, -10, -300), new THREE.Vector3(400, 70, 300));
  const control = new Daylight({ scene: daylightScene, sun: light, fillLight: fill, renderer, bounds: () => bounds });
  const saved = { position: light.position.clone(), color: light.color.clone(), target: light.target.position.clone(), shadow: light.shadow.camera.left };
  const options = { enabled: true, showSky: true, year: 2026, day: calendarDay(6, 21), minutes: 810, location: bern };
  const solar = control.update(options);
  const sky = control.sky;
  assert.ok(sky.visible && light.intensity > 0);
  assert.ok(light.position.clone().sub(light.target.position).normalize().distanceTo(new THREE.Vector3().fromArray(solar.direction)) < 1e-10);
  for (const x of [bounds.min.x, bounds.max.x]) for (const y of [bounds.min.y, bounds.max.y]) for (const z of [bounds.min.z, bounds.max.z]) {
    const point = new THREE.Vector3(x, y, z).project(light.shadow.camera);
    assert.ok(Math.max(Math.abs(point.x), Math.abs(point.y), Math.abs(point.z)) <= 1 + 1e-9);
  }
  assert.equal(renderer.shadowMap.needsUpdate, true);
  assert.equal(renderer.shadowMap.enabled, true, 'daylight must respect the explicit shadows preference');
  control.update({ ...options, showSky: false });
  assert.equal(sky.visible, false, 'the sky can be hidden for floor plan');
  control.update({ ...options, minutes: 0 });
  assert.equal(light.intensity, 0, 'no light, and so no shadows, from a sun below the horizon');
  assert.equal(light.castShadow, true, 'castShadow never changes: switching it recompiles every material');
  control.update({ enabled: false });
  assert.equal(sky.visible, false);
  assert.ok(light.position.equals(saved.position) && light.target.position.equals(saved.target));
  assert.ok(light.color.equals(saved.color));
  assert.equal(light.intensity, 2.5);
  assert.equal(light.castShadow, true, 'studio lighting keeps the same shadow setting');
  assert.equal(fill.intensity, 1.6);
  assert.equal(daylightScene.environmentIntensity, 0.8);
  assert.equal(daylightScene.background.getHex(), 0);
  assert.equal(light.shadow.camera.left, saved.shadow);
  control.update(options);
  assert.equal(control.sky, sky, 'repeated toggles reuse one sky');
});

test('sun and sky do not request shadow fitting while shadows are off', () => {
  const light = new THREE.DirectionalLight();
  const renderer = { shadowMap: { enabled: false, needsUpdate: false } };
  let fits = 0;
  const control = new Daylight({ scene: new THREE.Scene(), sun: light,
    fillLight: new THREE.HemisphereLight(), renderer, bounds: () => {
      fits++;
      return new THREE.Box3(new THREE.Vector3(-20, 0, -20), new THREE.Vector3(20, 20, 20));
    } });
  const options = { enabled: true, showSky: true, year: 2026, day: calendarDay(6, 21), minutes: 720, location: bern };
  const result = control.update(options);
  assert(control.sky.visible && light.intensity > 0, 'daylight works independently of shadows');
  assert(light.position.clone().sub(light.target.position).normalize().distanceTo(new THREE.Vector3().fromArray(result.direction)) < 1e-10);
  assert.equal(renderer.shadowMap.enabled, false);
  assert.equal(renderer.shadowMap.needsUpdate, false);
  assert.equal(fits, 0);
  renderer.shadowMap.enabled = true;
  control.update(options);
  assert.equal(fits, 1);
  assert.equal(renderer.shadowMap.needsUpdate, true);
  renderer.shadowMap.enabled = false;
  renderer.shadowMap.needsUpdate = false;
  control.update({ ...options, minutes: 900 });
  assert.equal(fits, 1, 'changing the hour does not refit disabled shadows');
  assert.equal(renderer.shadowMap.needsUpdate, false);
  control.update({ enabled: false });
  assert.equal(light.castShadow, false);
  assert.equal(renderer.shadowMap.enabled, false);
});

test('invalid georeferencing disables daylight without hiding the model version', () => {
  const base = { id: 'model', version: 1, label: 'v001', levels: ['all'], building: './model/building.glb', surroundings: './model/surroundings.glb', metadata: './model/viewer.json' };
  for (const location of [{ ...bern, latitude: 91 }, { ...bern, enuToModelDegrees: undefined }, { ...bern, timeZone: 'invalid' }]) {
    const parsed = parseCatalog({ schemaVersion: 1, models: [{ ...base, location }] });
    assert.equal(parsed.length, 1);
    assert.equal(parsed[0].location, null);
  }
  assert.deepEqual(parseCatalog({ schemaVersion: 1, models: [{ ...base, location: bern }] })[0].location, bern);
});

archiveTest('v010 retains all four connecting galleries, walls, room divisions and stair cores', async () => {
  const entry = archive.find(entry => entry.id === 'bundeshaus-v010');
  const bytes = await readGLBBytes(new URL(entry.building, archiveRoot));
  const doc = JSON.parse(bytes.subarray(20, 20 + bytes.readUInt32LE(12)).toString());
  const nodes = doc.nodes.filter(node => node.mesh !== undefined);
  const groups = new Map();
  for (const node of nodes) for (const collection of node.extras.viewer_source_collections) {
    groups.set(collection, (groups.get(collection) || 0) + 1);
  }
  for (const [name, count] of [
    ['02b | Connecting galleries', 432],
    ['07b | Principal-floor wall reconstruction', 18],
    ['07c | Principal-floor room divisions v005', 96],
    ['07d | Principal-floor stair cores v005', 26],
  ]) assert.equal(groups.get(name), count, name);
  for (const direction of ['NW', 'NE', 'SW', 'SE']) {
    const parts = nodes.filter(node => node.extras.viewer_source_name.startsWith(`Connector ${direction} `))
      .map(node => ({ name: node.extras.viewer_source_name, userData: node.extras }));
    assert.ok(parts.some(part => part.userData.viewer_role === 'roof'), `${direction}: roof classification`);
    assert.ok(parts.some(part => /structural deck/.test(part.name) && visibleInMode(part, 'dollhouse') && collisionCandidate(part)), `${direction}: visible, supported gallery deck`);
    for (const part of parts) {
      assert.ok(visibleInMode(part, 'orbit'), part.name);
      const roofAssembly = part.userData.viewer_role === 'roof' || /upper cornice|upper entablature|attic/.test(part.name);
      assert.equal(visibleInMode(part, 'dollhouse'), !roofAssembly, part.name);
    }
  }
});
if (!archive) archiveTest('retired versions: annotations match exported IDs and all walking starts remain supported', () => {});
for (const entry of (archive || []).filter(entry => entry.version <= 26)) {
  test(`${entry.label}: annotations match exported IDs and all walking starts remain supported`, async () => {
    const modelURL = new URL(entry.building, archiveRoot);
    const modelBytes = await readGLBBytes(modelURL);
    const length = modelBytes.readUInt32LE(12);
    const modelDoc = JSON.parse(modelBytes.subarray(20, 20 + length).toString());
    const annotations = parseMetadata(JSON.parse(await readFile(new URL(entry.metadata, archiveRoot), 'utf8')));
    assert.equal(annotations.issues.length, 0);
    const nodeIds = modelDoc.nodes.filter(node => node.mesh !== undefined).map(node => node.extras.viewer_id);
    const sculpture = modelDoc.nodes.filter(node => /^Three Confederates simplified sculpture/.test(node.extras?.viewer_source_name || ''));
    assert(sculpture.length >= 4, 'The complete staircase sculpture group must be present');
    for (const node of sculpture) {
      const part = { name: node.extras.viewer_source_name, userData: node.extras };
      assert(visibleInMode(part, 'dollhouse'), `${part.name} must remain in the cutaway`);
      assert(visibleInMode(part, 'orbit'));
      assert(visibleInMode(part, 'walk'));
    }
    for (const node of modelDoc.nodes.filter(node => node.mesh !== undefined)) {
      const data = node.extras || {}, part = { name: data.viewer_source_name || node.name, userData: data };
      if ((data.viewer_source_collections || []).some(name => name.startsWith('09 |'))) assert(!visibleInMode(part, 'dollhouse'), 'Removable ceiling/glass must stay hidden');
      if ((data.viewer_source_collections || []).some(name => name.startsWith('04 |')) && !part.name.startsWith('Three Confederates')) assert(!visibleInMode(part, 'dollhouse'), 'Facade figures must stay hidden');
    }
    assert.equal(new Set(nodeIds).size, nodeIds.length, 'IDs must be unique');
    for (const id of annotations.objects.keys()) assert.ok(nodeIds.includes(id), id);
    modelDoc.buffers[0].uri = 'data:application/octet-stream;base64,' + modelBytes.subarray(28 + length, 28 + length + modelDoc.buffers[0].byteLength).toString('base64');
    delete modelDoc.materials; delete modelDoc.textures; delete modelDoc.images; delete modelDoc.samplers;
    for (const mesh of modelDoc.meshes) for (const primitive of mesh.primitives) delete primitive.material;
    const { scene: imported } = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(JSON.stringify(modelDoc), '');
    const importedMeshes = await prepareStaticModel(imported, { yieldControl: async () => {}, onMesh: mesh => {
      mesh.name = mesh.userData.viewer_source_name || mesh.name;
    } });
    assert.equal(importedMeshes.length, entry.meshCount);
    assert.equal(new Set(importedMeshes.map(mesh => mesh.userData.viewer_id)).size, entry.meshCount);
    if (entry.version >= 10) {
      assert(entry.levels.includes('entrance'));
      assert.equal(annotations.pointsOfInterest.find(place => place.id === 'south-public-entrance').camera.level, 'entrance');
      const entrance = importedMeshes.filter(isPublicEntrance);
      assert(entrance.length > 1200, 'The complete public entrance inventory survives loading');
      const floors = entrance.filter(mesh => mesh.userData.viewer_role === 'floor' && mesh.userData.bounds.max.y < -1);
      assert(floors.length > 400, 'The lobby floor and stone slabs are present');
      for (const floor of floors) for (const mode of ['dollhouse', 'plan']) {
        assert(visibleInMode(floor, mode, 'entrance'), `${floor.name}: below-ground lobby floor`);
        assert(!visibleInMode(floor, mode, 'lower'), `${floor.name}: does not belong to the lower hall at zero`);
      }
      for (const mesh of entrance) {
        assert(visibleInMode(mesh, 'orbit'), mesh.name);
        assert(visibleInMode(mesh, 'walk'), mesh.name);
        if (mesh.userData.viewer_role === 'ceiling') assert(!visibleInMode(mesh, 'dollhouse', 'entrance'), mesh.name);
        else if (!mesh.userData.viewer_dollhouse_hidden) assert(visibleInMode(mesh, 'dollhouse'), `${mesh.name}: interior retained`);
      }
      const room301 = importedMeshes.filter(mesh => (mesh.userData.viewer_source_collections || []).some(name => name.startsWith('07c | Conference room 301')));
      assert(room301.length > 500);
      assert(room301.every(belongsToUpperRoom), 'Both Room 301 collection aliases are recognized');
      assert(room301.some(mesh => visibleInMode(mesh, 'dollhouse', 'upper')), 'Room 301 is not silently filtered out');
    }
    if (entry.version >= 11) {
      for (const prefix of ['05b |', '06b |', '07j |', '07k | Secondary ceremonial flights', '08g |']) {
        const additions = importedMeshes.filter(mesh => (mesh.userData.viewer_source_collections || []).some(name => name.startsWith(prefix)));
        // v024 replaces the SR gallery supports with explicit whole-column products.
        assert(additions.length >= (entry.version >= 24 && prefix === '06b |' ? 1 : 10), `${prefix}: v011 additions survive the import`);
        for (const mesh of additions.filter(mesh => mesh.userData.viewer_role !== 'ceiling')) {
          const removable = /^(NR v011 (gallery recess wall|rear arcade with fifteen open bays|upper cornices and patterned frieze)|SR v011 mural spandrels and layered timber cornice|Dome v011 (circular glass support mouldings|arch mouldings|four curved corner pendentives|great supporting arch)|v014 North (timber arched transom|inner arched reveal|marble pier panels))/.test(mesh.name);
          assert.equal(visibleInMode(mesh, 'dollhouse'), !removable, mesh.name);
        }
      }
    }
    if (entry.version >= 12) {
      const repairs = importedMeshes.filter(mesh => (mesh.userData.viewer_source_collections || []).includes('07k | Final accuracy corrections v012'));
      assert.equal(repairs.length, 24, 'All new repair placements survive the import');
      const upperRepairs = repairs.filter(mesh => mesh.userData.viewer_room_ids?.includes('room-301'));
      assert.equal(upperRepairs.length, 14, 'Room 301 walls, diffuser and twelve fixture components');
      for (const mesh of repairs) {
        assert(visibleInMode(mesh, 'orbit'), mesh.name);
        assert(visibleInMode(mesh, 'walk'), mesh.name);
        const upper = upperRepairs.includes(mesh);
        assert.equal(belongsToUpperRoom(mesh), upper, `${mesh.name}: semantic room membership`);
        if (upper && mesh.userData.viewer_role !== 'ceiling') {
          assert(mesh.userData.bounds.max.y <= LEVELS.upper.max, `${mesh.name}: upper cut must preserve the complete wall/fixture`);
        }
        for (const mode of ['dollhouse', 'plan']) {
          const covered = mesh.userData.viewer_role === 'ceiling' || (mode === 'dollhouse' && mesh.name.startsWith('v012 Room301 walls fitted'));
          const floor = mesh.userData.viewer_floor_ids[0];
          assert.equal(visibleInMode(mesh, mode, floor), !covered, `${mesh.name}: correct floor`);
          assert.equal(visibleInMode(mesh, mode, 'all'), !covered, `${mesh.name}: complete cutaway`);
          assert(!visibleInMode(mesh, mode, upper ? 'principal' : 'upper'), `${mesh.name}: no floor leakage`);
        }
      }
    }
    if (entry.version >= 19) {
      const gallery = importedMeshes.filter(mesh => /^NR v019 .+gallery/.test(mesh.name));
      assert.equal(gallery.length, 11, 'Complete rear/corner deck and balustrade replacements');
      for (const mesh of gallery) {
        assert(visibleInMode(mesh, 'dollhouse', 'principal'), mesh.name);
        assert(!visibleInMode(mesh, 'dollhouse', 'upper'), `${mesh.name}: not Room 301`);
      }
      const supports = importedMeshes.filter(mesh => /^NR v019 /.test(mesh.name) && mesh.userData.viewer_role === 'floor');
      assert.equal(supports.length, 9, 'Six platform components and three gallery decks');
      for (const floor of supports) assert(collisionCandidate(floor), `${floor.name}: walking support`);
    }
    for (const mesh of importedMeshes) if (mesh.userData.viewer_role === 'ceiling') {
      assert.equal(visibleInMode(mesh, 'dollhouse'), false, mesh.name);
    }
    if (entry.version >= 5) for (const direction of ['NW', 'NE', 'SW', 'SE']) {
      const gallery = importedMeshes.filter(mesh => mesh.name.startsWith(`Connector ${direction} `));
      const decks = gallery.filter(mesh => mesh.name.includes('structural deck'));
      assert(decks.length, `${direction}: gallery deck is exported`);
      for (const deck of decks) {
        assert(visibleInMode(deck, 'dollhouse'), deck.name);
        assert(visibleInMode(deck, 'dollhouse', 'principal'), `${deck.name}: principal floor`);
        assert(visibleInMode(deck, 'plan', 'principal'), `${deck.name}: floor plan`);
        assert(collisionCandidate(deck), `${deck.name}: walking support`);
      }
      const piers = gallery.filter(mesh => /lower piers|broad passage vault spandrels and soffits/.test(mesh.name));
      assert(piers.length, `${direction}: supporting arches are exported`);
      for (const pier of piers) {
        assert(visibleInMode(pier, 'dollhouse'), pier.name);
        assert(collisionCandidate(pier), `${pier.name}: collision support`);
      }
      for (const part of gallery) {
        assert(visibleInMode(part, 'orbit'), part.name);
        assert(visibleInMode(part, 'walk'), part.name);
        if (/\b(?:roof|attic|upper cornice|upper entablature)\b/i.test(part.name)) assert(!visibleInMode(part, 'dollhouse'), part.name);
      }
    }
    for (const mesh of importedMeshes) {
      if ((mesh.userData.viewer_source_collections || []).some(name => name.startsWith('02d |'))) {
        assert(!visibleInMode(mesh, 'dollhouse'), mesh.name);
        assert(visibleInMode(mesh, 'orbit'), mesh.name);
        assert(visibleInMode(mesh, 'walk'), mesh.name);
      }
      if (/^(NR monumental columns|SR marble columns|Hall colossal pilasters)\b/.test(mesh.name)) assert(visibleInMode(mesh, 'dollhouse'), mesh.name);
    }
    const { world } = await collisionThroughWorker(importedMeshes);
    if (entry.version >= 19) {
      const decks = importedMeshes.filter(mesh => /^NR v019 .*gallery .*deck/.test(mesh.name));
      assert.equal(decks.length, 3);
      for (const deck of decks) {
        const bounds = deck.userData.bounds;
        // The rear gallery wraps an open chamber; its box center is in the
        // opening. Sample an actual top face, not that empty bounding-box area.
        const position = deck.geometry.attributes.position, index = deck.geometry.index;
        const triangle = new THREE.Triangle(), normal = new THREE.Vector3();
        let origin, largest = 0;
        for (let i = 0; i < (index?.count ?? position.count); i += 3) {
          for (const [offset, vertex] of [triangle.a, triangle.b, triangle.c].entries()) {
            vertex.fromBufferAttribute(position, index ? index.getX(i + offset) : i + offset).applyMatrix4(deck.matrixWorld);
          }
          const area = triangle.getArea();
          if (triangle.getNormal(normal).y > 0.99 && area > largest
              && [triangle.a, triangle.b, triangle.c].every(vertex => Math.abs(vertex.y - bounds.max.y) < 0.01)) {
            origin = triangle.getMidpoint(new THREE.Vector3());
            largest = area;
          }
        }
        assert(origin, `${deck.name}: upward walking face`);
        origin.y += 0.05;
        const hit = world.rayIntersect(new THREE.Ray(origin, new THREE.Vector3(0, -1, 0)));
        assert(hit && Math.abs(hit.position.y - bounds.max.y) < 0.01, `${deck.name}: actual collision surface`);
      }
    }
    for (const [room, start] of Object.entries(WALK_STARTS)) {
      const walker = new Walker(new THREE.PerspectiveCamera(), world);
      assert.ok(walker.spawn(start.position, start.target), room);
      const original = walker.camera.position.clone();
      for (let i = 0; i < 60; i++) walker.update(1 / 60, new Set());
      assert.ok(Math.abs(walker.camera.position.y - original.y) < 0.15, room);
    }
  });
}

test('the default sun of a building stands where the sun really is at its day and time', async () => {
  const bern = { latitude: 46.9465553, longitude: 7.4442295, timeZone: 'Europe/Zurich', enuToModelDegrees: 0 };
  const [east, up, south] = studioSunFor({ date: '2026-04-20', time: '10:30' }, bern);
  assert.ok(Math.abs(Math.hypot(east, up, south) - 1) < 1e-9);
  assert.ok(east > 0.4 && south > 0.2 && up > 0.5 && up < 0.75, 'a spring morning: from the south-east, at about 39 degrees');
  assert.ok(studioSunFor({ date: '2026-04-20', time: '16:15' }, bern)[0] < 0, 'afternoon: from the west');
  assert.equal(studioSunFor({ date: '2026-04-20', time: '02:00' }, bern), null, 'below the horizon');
  assert.equal(studioSunFor(undefined, bern), null);
  assert.equal(studioSunFor({ date: '2026-04-20', time: '10:30' }, null), null, 'no geographic record');
});

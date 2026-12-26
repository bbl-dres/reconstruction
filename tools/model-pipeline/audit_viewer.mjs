// Repeatable asset/CPU audit, not a GPU or browser benchmark. No dependencies.
// node tools/model-pipeline/audit_viewer.mjs [output.json]
import { registerHooks } from 'node:module';
import { readFile, writeFile } from 'node:fs/promises';
import { cpus, platform, arch } from 'node:os';
import assert from 'node:assert/strict';
import { collisionThroughWorker } from '../../tests/helpers/collision-worker.mjs';
import { readGLBBytes } from '../../tests/helpers/glb-bytes.mjs';
import { buildingPolicyURL } from '../../viewer/perf/building-policy.mjs';
// The policy the Bundeshaus page uses with the published model.
const page = new URL('../../reconstructions/bundeshaus/index.html', import.meta.url);
const policyURL = buildingPolicyURL(await readFile(page, 'utf8'), page);
registerHooks({ resolve(specifier, context, next) {
  if (specifier === 'three') return { url: new URL('../../viewer/vendor/three/build/three.module.js', import.meta.url).href, shortCircuit: true };
  if (specifier === 'building-policy') return { url: policyURL, shortCircuit: true };
  if (specifier.startsWith('three/addons/')) return { url: new URL('../../viewer/vendor/three/examples/jsm/' + specifier.slice(13), import.meta.url).href, shortCircuit: true };
  return next(specifier, context);
} });
globalThis.ProgressEvent ??= class { constructor(type, data) { Object.assign(this, data); } };
const THREE = await import('three');
const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js');
const { MeshoptDecoder } = await import('../../viewer/vendor/meshoptimizer/meshopt_decoder.mjs');
const { pickElement } = await import('../../viewer/js/inspection.js');
const { visibleInMode, collisionCandidate, LEVELS } = await import('building-policy');
const { fitDirectionalShadow } = await import('../../viewer/js/shadow-fit.js');

async function asset(path) {
  const bytes = await readGLBBytes(new URL('../../reconstructions/bundeshaus/public/models/' + path.replace(/^\.\//, ''), import.meta.url));
  const length = bytes.readUInt32LE(12);
  const doc = JSON.parse(bytes.subarray(20, 20 + length).toString());
  const objects = doc.nodes.filter(node => node.mesh !== undefined).map(node => ({
    name: node.extras?.viewer_source_name || node.name,
    triangles: doc.meshes[node.mesh].primitives.reduce((sum, primitive) => sum + doc.accessors[primitive.indices ?? primitive.attributes.POSITION].count / 3, 0),
  }));
  const summary = { path, bytes: bytes.length, meshNodes: objects.length, uniqueMeshes: doc.meshes.length,
    primitivesAcrossNodes: doc.nodes.filter(node => node.mesh !== undefined).reduce((sum, node) => sum + doc.meshes[node.mesh].primitives.length, 0),
    trianglesAcrossNodes: objects.reduce((sum, object) => sum + object.triangles, 0), materials: doc.materials?.length || 0,
    doubleSidedMaterials: doc.materials?.filter(material => material.doubleSided).length || 0,
    alphaModes: [...new Set(doc.materials?.map(material => material.alphaMode || 'OPAQUE'))],
    embeddedImages: doc.images?.length || 0, extensions: doc.extensionsUsed || [],
    largestObjects: objects.sort((a, b) => b.triangles - a.triangles).slice(0, 10) };
  return { bytes, length, doc, summary };
}

const catalog = JSON.parse(await readFile(new URL('../../reconstructions/bundeshaus/public/models/catalog.json', import.meta.url)));
const latest = [...catalog.models].sort((a, b) => b.version - a.version)[0];
const levels = latest.levelDefinitions || LEVELS;
// The main floor of either level naming.
const planLevel = ['principal', 'og1'].find(level => levels[level]) || Object.keys(levels)[0];
const building = await asset(latest.building);
const context = await asset(latest.surroundings);
async function geometry({ doc, bytes, length }) {
  doc.buffers[0].uri = 'data:application/octet-stream;base64,' + bytes.subarray(28 + length, 28 + length + doc.buffers[0].byteLength).toString('base64');
  delete doc.materials; delete doc.textures; delete doc.images; delete doc.samplers;
  for (const mesh of doc.meshes) for (const primitive of mesh.primitives) delete primitive.material;
  const { scene } = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(JSON.stringify(doc), '');
  scene.updateMatrixWorld(true);
  return scene;
}
const beforeLoad = performance.now();
const scene = await geometry(building);
const geometryLoadMs = performance.now() - beforeLoad;
const meshes = [];
scene.traverse(mesh => {
  if (!mesh.isMesh) return;
  mesh.name = mesh.userData.viewer_source_name || mesh.name;
  mesh.userData.bounds = new THREE.Box3().setFromObject(mesh);
  mesh.material = new THREE.MeshStandardMaterial({ side: THREE.DoubleSide });
  meshes.push(mesh);
});
// The collision data as the viewer builds it, in a worker. (Three.js's own Octree, which this audit once
// built for comparison, copies triangles into its leaves and runs out of memory on a detailed model.)
const walkable = meshes.filter(collisionCandidate);
const collision = { meshes: walkable.length, triangles: walkable.reduce((sum, { geometry }) => sum + (geometry.index?.count ?? geometry.attributes.position.count) / 3, 0) };
console.log(`Loaded ${latest.id}; collision ${collision.meshes} meshes / ${collision.triangles} triangles`);
let lastTick = performance.now(), maxHeartbeatGap = 0, heartbeats = 0;
const heartbeat = setInterval(() => { const now = performance.now(); maxHeartbeatGap = Math.max(maxHeartbeatGap, now - lastTick); lastTick = now; heartbeats++; }, 10);
let worker;
try { worker = await collisionThroughWorker(meshes, collisionCandidate); } finally { clearInterval(heartbeat); }

function baseline(ray) {
  return ray.intersectObjects(meshes.filter(mesh => mesh.visible), false).find(hit => !hit.object.material.clippingPlanes?.some(plane => plane.distanceToPoint(hit.point) < -1e-5))?.object || null;
}
function percentile(values, fraction) { const sorted = [...values].sort((a, b) => a - b); return sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * fraction))]; }
const scenarios = [];
for (const mode of ['orbit', 'dollhouse', 'plan']) {
  const level = mode === 'plan' ? planLevel : 'all';
  const bounds = new THREE.Box3();
  const planes = [new THREE.Plane(new THREE.Vector3(0, -1, 0), levels[planLevel].elevation + 2), new THREE.Plane(new THREE.Vector3(0, 1, 0), -levels[planLevel].min)];
  for (const mesh of meshes) {
    mesh.visible = visibleInMode(mesh, mode, level, levels);
    mesh.material.clippingPlanes = mode === 'plan' ? planes : null;
    if (mesh.visible) bounds.union(mesh.userData.bounds);
  }
  const center = bounds.getCenter(new THREE.Vector3());
  const camera = new THREE.PerspectiveCamera(45, 1.6, 0.08, 1500);
  const radius = bounds.getSize(new THREE.Vector3()).length() / 2;
  camera.position.copy(center).addScaledVector(new THREE.Vector3(mode === 'plan' ? 0 : 0.95, mode === 'plan' ? 1 : 1.1, mode === 'plan' ? 0.0001 : -1.35).normalize(), radius / Math.sin(Math.PI / 8));
  camera.lookAt(center); camera.updateMatrixWorld(true);
  const rays = [];
  for (let y = -3; y <= 3; y++) for (let x = -5; x <= 5; x++) {
    const ray = new THREE.Raycaster(); ray.setFromCamera(new THREE.Vector2(x / 7, y / 5), camera); rays.push(ray);
  }
  for (const ray of rays.slice(30, 40)) { baseline(ray); pickElement(ray, meshes); }
  const oldTimes = [], newTimes = [], exactRaycasts = [];
  let mismatches = 0, hits = 0;
  for (let index = 0; index < rays.length; index++) {
    const ray = rays[index]; const stats = {};
    let oldHit, newHit;
    const oldRun = () => { const start = performance.now(); oldHit = baseline(ray); oldTimes.push(performance.now() - start); };
    const newRun = () => { const start = performance.now(); newHit = pickElement(ray, meshes, stats); newTimes.push(performance.now() - start); };
    if (index % 2) { newRun(); oldRun(); } else { oldRun(); newRun(); }
    if (oldHit !== newHit) mismatches++;
    if (newHit) hits++;
    exactRaycasts.push(stats.raycasts);
  }
  assert.equal(mismatches, 0, `${mode}: selection must match the baseline on actual geometry`);
  scenarios.push({ mode, level, rays: rays.length, hits, matchingSelections: rays.length - mismatches,
    visibleMeshes: meshes.filter(mesh => mesh.visible).length,
    baselineMs: { median: percentile(oldTimes, .5), p95: percentile(oldTimes, .95), total: oldTimes.reduce((a,b) => a+b,0) },
    optimizedMs: { median: percentile(newTimes, .5), p95: percentile(newTimes, .95), total: newTimes.reduce((a,b) => a+b,0) },
    exactMeshRaycasts: { median: percentile(exactRaycasts, .5), max: Math.max(...exactRaycasts), total: exactRaycasts.reduce((a,b) => a+b,0) } });
}
const bounds = new THREE.Box3(); meshes.forEach(mesh => bounds.union(mesh.userData.bounds));
const site = new THREE.Box3().setFromObject(await geometry(context)).union(bounds);
const light = new THREE.DirectionalLight(); light.position.set(1, 1, 1); light.shadow.mapSize.set(1024, 1024);
fitDirectionalShadow(light, bounds, site);
const shadow = { resolution: 1024, direction: [1, 1, 1], previousSiteWidthMeters: Math.max(50, site.getSize(new THREE.Vector3()).length()/2)*2.3,
  buildingWidthMeters: light.shadow.camera.right - light.shadow.camera.left,
  buildingHeightMeters: light.shadow.camera.top - light.shadow.camera.bottom };
const result = { measuredAt: new Date().toISOString(), environment: { node: process.version, platform: platform(), arch: arch(), cpu: cpus()[0].model },
  scope: 'CPU geometry-only Node benchmark. Texture decode, GPU rendering, browser frame rates and physical devices are not measured. 10 warm-up rays per mode; alternating baseline/optimized order; 77 deterministic rays per mode.',
  model: latest.id, assets: { building: building.summary, surroundings: context.summary }, geometryLoadMs,
  collision: { meshes: collision.meshes, triangles: collision.triangles,
    worker: { ...worker.timings, heartbeats, maxHeartbeatGapMs: maxHeartbeatGap, heartbeatIntervalMs: 10 } }, picking: scenarios, shadow };
if (process.argv[2]) await writeFile(process.argv[2], JSON.stringify(result, null, 2) + '\n');
console.log(JSON.stringify({ model: result.model, collision: result.collision, picking: scenarios, shadow }, null, 2));

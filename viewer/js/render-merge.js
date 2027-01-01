import { Box3, BufferAttribute, BufferGeometry, Group, Matrix3, Matrix4, Mesh, Sphere, Vector3 } from 'three';
import { ELEMENT_LAYER, batchable, createRenderInstances, drawOrder, isStatic } from './render-instances.js?v=merge-1';
import { isShown, materialsOf } from './scene-utils.js?v=1';

// Static batching. A building has thousands of elements but few materials, and the cost of a frame
// follows the number of draw calls, so the elements are drawn in two ways:
// - repeated geometry (chairs, balusters) as GPU instances (render-instances.js), where copying it once
//   per placement would cost noticeable memory;
// - everything else merged per material: vertices in world coordinates in shared buffers, one draw call
//   for all visible elements of a chunk. A chunk holds up to 65,535 vertices (16-bit indices) of
//   neighbouring elements, so what lies outside the view is still skipped chunk by chunk.
// Materials that differ only in their base colour are drawn as one: the colour moves into the vertices.
// The buffers never change after loading. Hiding, cutaways and floor filters choose which ranges of the
// index buffer are drawn; elements that are usually shown and hidden together lie next to each other,
// so that a view needs few ranges, each one draw call.
// The source meshes keep their IDs, metadata, bounds and hierarchy, stay on the element layer for
// picking, and remain the authority for collisions and the selection highlight. They are not part of
// the drawn scene: the renderer visits every node of a scene twice per frame, thousands of them for
// nothing. Only the meshes that still draw themselves are listed for it (`loose`).
export const CHUNK_VERTICES = 65535;
// Copies of a geometry beyond its first placement are instanced once they would add this many vertices.
const INSTANCE_VERTICES = 6000;
// Chunks larger than this in metres and triangles are divided further, for culling inside the building.
const CHUNK_EXTENT = 48, CHUNK_SPLIT_TRIANGLES = 12000;

// Blended glass is drawn back to front, chunk by chunk: smaller chunks keep that order meaningful.
// Panes of one material blend alike in any order. Glass that writes depth keeps its own draw calls.
const GLASS_EXTENT = 16;
const mergeable = mesh => isStatic(mesh) && materialsOf(mesh).every(material => material && !material.transmission && !material.isShaderMaterial
  && (!material.transparent || (!material.depthWrite && !Array.isArray(mesh.material))));

const texturesOf = material => Object.values(material).some(value => value?.isTexture);
// The attributes a material draws with; texture coordinates of untextured materials are left out.
function attributeNames(geometry, material) {
  return Object.keys(geometry.attributes).filter(name => name === 'position' || name === 'normal'
    || (/^uv\d*$/.test(name) && texturesOf(material)) || (name === 'tangent' && material.normalMap)
    || (name === 'color' && material.vertexColors)).sort();
}

// A mesh's drawn parts: the whole index, or one range per material group.
function partsOf(mesh) {
  const { geometry } = mesh, total = geometry.index?.count ?? geometry.attributes.position.count;
  if (!Array.isArray(mesh.material)) return [{ mesh, slot: -1, start: 0, count: total }];
  return geometry.groups.map(group => ({ mesh, slot: group.materialIndex, start: group.start, count: Math.min(group.count, total - group.start) }))
    .filter(part => part.count > 0 && mesh.material[part.slot]);
}
const materialOf = part => part.slot < 0 ? part.mesh.material : part.mesh.material[part.slot];

// What a material draws with, apart from its base colour. Materials with the same answer share one.
const IDENTITY = new Set(['uuid', 'name', 'color', 'userData', 'version', 'clippingPlanes']);
const signatures = new WeakMap();
function signatureOf(material) {
  let signature = signatures.get(material);
  if (!signature) signatures.set(material, signature = JSON.stringify([material.type, ...Object.entries(material).filter(([key]) => !IDENTITY.has(key))
    .map(([key, value]) => [key, value?.isTexture ? value.uuid : value?.toArray ? value.toArray() : value])]));
  return signature;
}

// The shared materials the chunks draw with. `coloured` ones take their colour from the vertices; a
// replaced material (the muted surroundings) keeps its own colour.
function createPalette() {
  const shared = new Map();
  return {
    materials: shared,
    of(material, coloured) {
      const key = `${signatureOf(material)}|${coloured ? 'vertices' : material.color?.getHexString()}`;
      let copy = shared.get(key);
      if (!copy) {
        shared.set(key, copy = material.clone());
        if (coloured) { copy.color.set(0xffffff); copy.vertexColors = true; }
      }
      return copy;
    },
  };
}
const takesVertexColour = material => Boolean(material.color) && !material.vertexColors && !material.transparent;

// The range of vertices a part refers to (material groups of a merged primitive are contiguous).
const ranges = new WeakMap();
function vertexRange(part) {
  const { geometry } = part.mesh, { index } = geometry;
  let known = ranges.get(geometry);
  if (!known) ranges.set(geometry, known = new Map());
  let range = known.get(part.start);
  if (!range) {
    let min = Infinity, max = -1;
    if (!index) { min = part.start; max = part.start + part.count - 1; } else for (let i = part.start, end = part.start + part.count; i < end; i++) {
      const vertex = index.array[i];
      if (vertex < min) min = vertex;
      if (vertex > max) max = vertex;
    }
    known.set(part.start, range = { min, count: max - min + 1 });
  }
  return range;
}

// Divides parts into chunks: halved along the longest side until the vertices fit 16-bit indices and
// large, detailed chunks cover a limited area.
function chunksOf(parts, glass) {
  const box = new Box3(), size = new Vector3();
  let vertices = 0, triangles = 0;
  for (const part of parts) { box.expandByPoint(part.center); vertices += part.vertices.count; triangles += part.count / 3; }
  box.getSize(size);
  const extent = Math.max(size.x, size.y, size.z);
  if (parts.length === 1 || (vertices <= CHUNK_VERTICES && (glass ? extent <= GLASS_EXTENT : extent <= CHUNK_EXTENT || triangles <= CHUNK_SPLIT_TRIANGLES))) return [parts];
  const axis = extent === size.x ? 'x' : extent === size.y ? 'y' : 'z';
  const sorted = [...parts].sort((a, b) => a.center[axis] - b.center[axis]);
  let half = 0, cut = 0;
  while (cut < sorted.length - 1 && half < vertices / 2) half += sorted[cut++].vertices.count;
  return [...chunksOf(sorted.slice(0, Math.max(1, cut)), glass), ...chunksOf(sorted.slice(Math.max(1, cut)), glass)];
}

const point = new Vector3(), normalMatrix = new Matrix3();
function bake(attribute, name, first, count, matrix, target, offset, flipped) {
  const size = attribute.itemSize;
  if (name === 'position' || name === 'normal' || name === 'tangent') {
    if (name === 'normal') normalMatrix.getNormalMatrix(matrix);
    for (let i = 0; i < count; i++) {
      point.fromBufferAttribute(attribute, first + i);
      if (name === 'position') point.applyMatrix4(matrix);
      else if (name === 'normal') point.applyNormalMatrix(normalMatrix);
      else point.transformDirection(matrix);
      const at = (offset + i) * size;
      target[at] = point.x; target[at + 1] = point.y; target[at + 2] = point.z;
      if (size === 4) target[at + 3] = flipped ? -attribute.getW(first + i) : attribute.getW(first + i);
    }
  } else if (!attribute.normalized && !attribute.isInterleavedBufferAttribute) {
    target.set(attribute.array.subarray(first * size, (first + count) * size), offset * size);
  } else for (let i = 0; i < count; i++) for (let c = 0; c < size; c++) target[(offset + i) * size + c] = attribute.getComponent(first + i, c);
}

// The data is needed once, for the upload: releasing it afterwards halves the memory of the chunks.
// (A lost WebGL context reloads the page, so nothing uploads it again.)
function releaseAfterUpload() { this.array = new this.array.constructor(0); }

// Elements the views show or hide together: the same cutaway role, level and kind.
const together = ({ mesh: { userData: data } }) => [data.viewer_cutaway_role, data.viewer_covered, data.viewer_role === 'ceiling' || data.viewer_role === 'roof',
  data.viewer_floor_ids, data.viewer_category].join('|');

function createChunk(parts, names, inverse) {
  const count = parts.reduce((sum, part) => sum + part.vertices.count, 0), indices = parts.reduce((sum, part) => sum + part.count, 0);
  const geometry = new BufferGeometry(), matrix = new Matrix4();
  for (const name of names) {
    const { itemSize } = parts[0].mesh.geometry.attributes[name], array = new Float32Array(count * itemSize);
    let offset = 0;
    for (const part of parts) {
      matrix.multiplyMatrices(inverse, part.mesh.matrixWorld);
      bake(part.mesh.geometry.attributes[name], name, part.vertices.min, part.vertices.count, matrix, array, offset, part.flipped);
      part.offset = offset; offset += part.vertices.count;
    }
    geometry.setAttribute(name, new BufferAttribute(array, itemSize).onUpload(releaseAfterUpload));
  }
  if (takesVertexColour(parts[0].base)) {
    // Four 16-bit components: GPUs align attributes to four bytes, and dark colours need the precision.
    const colours = new Uint16Array(count * 4).fill(65535);
    for (const { base, offset: first, vertices } of parts) {
      const [red, green, blue] = base.color.toArray().map(value => Math.round(Math.max(0, Math.min(1, value)) * 65535));
      for (let at = first * 4, end = at + vertices.count * 4; at < end; at += 4) { colours[at] = red; colours[at + 1] = green; colours[at + 2] = blue; }
    }
    geometry.setAttribute('color', new BufferAttribute(colours, 4, true).onUpload(releaseAfterUpload));
  }
  const index = count > 65535 ? new Uint32Array(indices) : new Uint16Array(indices);
  let at = 0;
  for (const part of parts) {
    const source = part.mesh.geometry.index?.array, shift = part.offset - part.vertices.min;
    part.first = at;
    for (let i = part.start, end = part.start + part.count; i < end; i++) index[at++] = (source ? source[i] : i) + shift;
    // A mirrored placement turns its triangles inside out: exchange two corners.
    if (part.flipped) for (let i = part.first; i < at; i += 3) { const corner = index[i + 1]; index[i + 1] = index[i + 2]; index[i + 2] = corner; }
  }
  geometry.setIndex(new BufferAttribute(index, 1).onUpload(releaseAfterUpload));
  geometry.boundingBox = new Box3(); geometry.boundingSphere = new Sphere();
  return geometry;
}

// Draws the ranges of the visible parts, each with the material its mesh has now: Floor plan's uncut
// furniture and the muted surroundings replace the materials of their meshes.
function drawRanges({ parts, shown, geometry, mesh, inverse }) {
  const materials = [], box = geometry.boundingBox.makeEmpty();
  geometry.clearGroups();
  let run = null;
  parts.forEach((part, i) => {
    const material = shown[i];
    if (!material) { run = null; return; }
    box.union(part.bounds);
    if (run?.material === material) { run.group.count += part.count; return; }
    let slot = materials.indexOf(material);
    if (slot < 0) slot = materials.push(material) - 1;
    geometry.addGroup(part.first, part.count, slot);
    run = { material, group: geometry.groups.at(-1) };
  });
  mesh.visible = materials.length > 0;
  if (!mesh.visible) return;
  mesh.material = materials;
  box.applyMatrix4(inverse).getBoundingSphere(geometry.boundingSphere);
}

// The opaque drawing order: nearest first, so that walls hide what lies behind them before it is shaded.
// Inside the building most pixels are covered many times over, and shading dominates the frame there.
// Three.js sorts by material instead, which saves state changes that merged chunks hardly have. Floor
// plan keeps that order: seen from straight above, the foot of a wall and the floor lie in one plane, and
// the material drawn last is the one that shows.
const place = material => drawOrder.get(material) ?? material.id;
export function nearestFirst(isPlan) {
  return (a, b) => a.groupOrder - b.groupOrder || a.renderOrder - b.renderOrder
    || (isPlan() ? place(a.material) - place(b.material) : 0) || a.z - b.z || a.id - b.id;
}

const breathe = () => new Promise(resolve => setTimeout(resolve, 0));

// isPlan tells sync() whether Floor plan is shown, which draws with the elements' own materials, in their
// order (nearestFirst); their untinted programs ignore the colours in the vertices.
// Resolves to the batching once every chunk is prepared; works in short slices (milliseconds).
export async function createRenderMerge(meshes, parent, { signal, wait = breathe, isPlan = () => false, instanceVertices = INSTANCE_VERTICES, slice = 8 } = {}) {
  const root = new Group(); root.name = 'Static render chunks';
  parent.updateWorldMatrix(true, false);
  const inverse = new Matrix4().copy(parent.matrixWorld).invert();
  let sliceStart = performance.now();
  const pause = async () => {
    if (performance.now() - sliceStart < slice) return;
    await wait(); signal?.throwIfAborted(); sliceStart = performance.now();
  };

  // Repeated geometry, where copies would add many vertices, is instanced.
  const repeats = new Map(), candidates = meshes.filter(mergeable);
  for (const mesh of candidates) {
    if (!batchable(mesh)) continue;
    const key = `${mesh.geometry.uuid}|${materialsOf(mesh).map(material => material.uuid)}`;
    if (!repeats.has(key)) repeats.set(key, []);
    repeats.get(key).push(mesh);
  }
  const repeated = new Set();
  for (const list of repeats.values()) if (list.length > 2 && (list.length - 1) * list[0].geometry.attributes.position.count >= instanceVertices) for (const mesh of list) repeated.add(mesh);
  const instances = createRenderInstances([...repeated], parent, { cellSize: 48, copyMaterials: true });
  const entries = [], merged = new Set(), groups = new Map(), palette = createPalette();
  // A part's own colour is in its vertices; Floor plan's uncut copy of its material has the same one.
  // Looked up once per material and update: thousands of parts share a few hundred materials.
  let known = new Map();
  const drawnWith = part => {
    const material = materialOf(part);
    if (isPlan()) return material;
    const coloured = takesVertexColour(part.base) && (material === part.base || (!material.vertexColors && material.color.equals(part.base.color)));
    let answers = known.get(material);
    if (!answers) known.set(material, answers = []);
    return answers[Number(coloured)] ||= palette.of(material, coloured);
  };
  const release = () => {
    for (const mesh of merged) mesh.layers.set(0);
    for (const { geometry } of entries) geometry.dispose();
    for (const material of palette.materials.values()) material.dispose();
    instances.dispose();
  };

  try {
    await pause();
    for (const mesh of candidates) {
      if (mesh.layers.mask !== 1) continue; // instanced
      const flipped = mesh.matrixWorld.determinant() < 0;
      for (const part of partsOf(mesh)) {
        const material = part.base = materialOf(part), names = attributeNames(mesh.geometry, material);
        part.flipped = flipped; part.vertices = vertexRange(part);
        part.bounds = mesh.userData.bounds || new Box3().setFromObject(mesh);
        part.center = part.bounds.getCenter(new Vector3());
        const key = [takesVertexColour(material) ? signatureOf(material) : material.uuid, names.map(name => name + mesh.geometry.attributes[name].itemSize), mesh.castShadow, mesh.receiveShadow, mesh.renderOrder, mesh.frustumCulled].join('|');
        if (!groups.has(key)) groups.set(key, { names, parts: [] });
        groups.get(key).parts.push(part);
      }
      await pause();
    }

    for (const { names, parts: all } of groups.values()) for (const parts of chunksOf(all, materialOf(all[0]).transparent)) {
      for (const part of parts) part.together = together(part);
      parts.sort((a, b) => a.together < b.together ? -1 : a.together > b.together ? 1 : a.base.id - b.base.id);
      const source = parts[0].mesh, geometry = createChunk(parts, names, inverse);
      const mesh = new Mesh(geometry, drawnWith(parts[0]));
      mesh.name = `Merged: ${materialOf(parts[0]).name || source.name}`;
      Object.assign(mesh, { castShadow: source.castShadow, receiveShadow: source.receiveShadow, renderOrder: source.renderOrder, frustumCulled: source.frustumCulled });
      mesh.matrixAutoUpdate = false;
      mesh.raycast = () => {}; // Pick the semantic source node, never a render proxy.
      root.add(mesh);
      entries.push({ mesh, geometry, parts, inverse, shown: null });
      for (const part of parts) { merged.add(part.mesh); part.mesh.layers.set(ELEMENT_LAYER); }
      await pause();
    }
  } catch (error) { release(); throw error; }
  root.add(instances.root);
  // Borrowed, not adopted: the listed meshes keep their parents and world matrices.
  const loose = new Group(); loose.name = 'Ordinary meshes'; loose.matrixAutoUpdate = false;
  root.add(loose); parent.add(root);
  const ordinary = meshes.filter(mesh => !merged.has(mesh) && mesh.layers.mask !== 1 << ELEMENT_LAYER);
  let overlaid = [];
  function listLoose() {
    const listed = new Set();
    for (const mesh of [...ordinary, ...overlaid]) if (isShown(mesh)) listed.add(mesh);
    // A listed mesh brings its descendants along.
    const nested = mesh => { for (let node = mesh.parent; node; node = node.parent) if (listed.has(node)) return true; return false; };
    loose.children = [...listed].filter(mesh => !nested(mesh));
  }

  let disposed = false;
  // Mirrors the sources' visibility and materials; only chunks with a change are touched.
  function sync() {
    if (disposed) return;
    instances.sync();
    known = new Map();
    const visible = new Map();
    const shows = mesh => { let value = visible.get(mesh); if (value === undefined) visible.set(mesh, value = isShown(mesh)); return value; };
    for (const entry of entries) {
      const shown = entry.parts.map(part => shows(part.mesh) ? drawnWith(part) : null);
      if (entry.shown && shown.every((value, i) => value === entry.shown[i])) continue;
      entry.shown = shown;
      drawRanges(entry);
    }
    listLoose();
  }
  sync();
  return {
    root, chunks: entries.map(entry => entry.mesh), batches: instances.batches, placements: merged.size + instances.placements,
    // Meshes that still draw themselves: transparent and otherwise unsuitable ones.
    ordinary,
    // Elements with a selection overlay (children of the source mesh), which must be drawn too.
    overlay(list) { overlaid = list; listLoose(); },
    get materials() { return [...palette.materials.values(), ...instances.materials]; },
    sync,
    dispose() {
      if (disposed) return;
      disposed = true;
      release();
      loose.children = [];
      root.removeFromParent();
      // Source geometry, materials and textures belong to the source asset.
    },
  };
}

import { CanvasTexture, MeshStandardMaterial } from 'three';
import { materialsOf } from './scene-utils.js?v=1';

// The outline of a cut-out (leaves) without its colours: the alpha of the colour texture, moved to the
// green channel an alpha map reads. Null where the picture cannot be read.
function cutoutOf(map) {
  const { image } = map;
  if (!image?.width || typeof document === 'undefined') return null;
  const canvas = Object.assign(document.createElement('canvas'), { width: image.width, height: image.height });
  const context = canvas.getContext('2d');
  context.drawImage(image, 0, 0);
  const pixels = context.getImageData(0, 0, canvas.width, canvas.height), { data } = pixels;
  for (let i = 0; i < data.length; i += 4) { data[i] = data[i + 1] = data[i + 2] = data[i + 3]; data[i + 3] = 255; }
  context.putImageData(pixels, 0, 0);
  const cutout = new CanvasTexture(canvas, map.mapping, map.wrapS, map.wrapT, map.magFilter, map.minFilter);
  Object.assign(cutout, { flipY: map.flipY, anisotropy: map.anisotropy, channel: map.channel, rotation: map.rotation });
  cutout.offset.copy(map.offset); cutout.repeat.copy(map.repeat); cutout.center.copy(map.center);
  return cutout;
}

// Swap only the context materials. The original textures/materials remain intact. `includes` picks the
// meshes: a building file may deliver its site and neighbours along with the building.
// Create the style before the textures are uploaded: their images are released then.
export function createSurroundingsStyle(root, includes = () => true) {
  const materials = new Map(), cutouts = new Map();
  const entries = [];
  const mutedMaterial = original => {
    if (!materials.has(original)) {
      let { alphaMap } = original;
      if (original.alphaTest > 0 && original.map && !alphaMap) {
        if (!cutouts.has(original.map)) cutouts.set(original.map, cutoutOf(original.map));
        alphaMap = cutouts.get(original.map);
        if (!alphaMap) return original; // Better its own colours than a full rectangle per leaf.
      }
      materials.set(original, new MeshStandardMaterial({
        // Neutral mid-grey (albedo ~0.11) tuned for the sun-and-sky studio light (lighting.js): reads as
        // quiet context, keeps terrain relief from the sun and stays clearly darker than the building.
        color: 0x5d5e60, roughness: 1, metalness: 0,
        envMapIntensity: 0.6, side: original.side,
        transparent: original.transparent, opacity: original.opacity,
        depthWrite: original.depthWrite, alphaTest: original.alphaTest, alphaMap,
        polygonOffset: original.polygonOffset, polygonOffsetFactor: original.polygonOffsetFactor, polygonOffsetUnits: original.polygonOffsetUnits,
      }));
    }
    return materials.get(original);
  };
  root.traverse(mesh => {
    if (!mesh.isMesh || !includes(mesh)) return;
    const original = mesh.material;
    const muted = Array.isArray(original) ? materialsOf(mesh).map(mutedMaterial) : mutedMaterial(original);
    entries.push({ mesh, original, muted });
  });
  return {
    materials: [...materials.values()],
    setMuted(enabled) {
      for (const { mesh, original, muted } of entries) mesh.material = enabled ? muted : original;
    },
    dispose() {
      for (const material of materials.values()) material.dispose();
      for (const cutout of cutouts.values()) cutout?.dispose();
    },
  };
}

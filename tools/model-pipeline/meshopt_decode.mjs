// Plain GLB from a compressed one (EXT_meshopt_compression, also gzipped), for checks that read geometry.
//   node tools/model-pipeline/meshopt_decode.mjs <in.glb[.gz]> <out.glb>
import { readFile, writeFile } from 'node:fs/promises';
import { gunzipSync } from 'node:zlib';
import { MeshoptDecoder } from '../../viewer/vendor/meshoptimizer/meshopt_decoder.mjs';
import { readGLB, writeGLB } from './meshopt_glb.mjs';

const [, , source, target] = process.argv;
if (!target) { console.error('node meshopt_decode.mjs <in.glb[.gz]> <out.glb>'); process.exit(2); }
await MeshoptDecoder.ready;
let bytes = await readFile(source);
if (bytes[0] === 0x1f) bytes = gunzipSync(bytes);
const { doc, binary } = readGLB(bytes), parts = [];
let at = 0;
for (const view of doc.bufferViews) {
  const packed = view.extensions?.EXT_meshopt_compression;
  let data;
  if (packed) {
    data = Buffer.alloc(packed.count * packed.byteStride);
    const start = packed.byteOffset || 0;
    MeshoptDecoder.decodeGltfBuffer(data, packed.count, packed.byteStride, binary.subarray(start, start + packed.byteLength), packed.mode, packed.filter);
    if (packed.mode === 'ATTRIBUTES') view.byteStride = packed.byteStride; else delete view.byteStride;
    delete view.extensions;
  } else data = binary.subarray(view.byteOffset || 0, (view.byteOffset || 0) + view.byteLength);
  Object.assign(view, { buffer: 0, byteOffset: at, byteLength: data.length });
  parts.push(data, Buffer.alloc(-data.length & 3));
  at += data.length + (-data.length & 3);
}
doc.buffers = [{ byteLength: at }];
for (const key of ['extensionsUsed', 'extensionsRequired']) if (doc[key]) { doc[key] = doc[key].filter(name => name !== 'EXT_meshopt_compression'); if (!doc[key].length) delete doc[key]; }
await writeFile(target, writeGLB(doc, Buffer.concat(parts)));

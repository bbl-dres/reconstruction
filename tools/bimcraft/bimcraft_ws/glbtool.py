"""Merge GLB files of one coordinate frame into one (BIMCraft writes at most 1.6 million triangles a file). merge(out, [files])"""
import hashlib
import json
import struct

SAMPLER = {'magFilter': 9729, 'minFilter': 9987, 'wrapS': 10497, 'wrapT': 10497}


def read(p):
    b = open(p, 'rb').read(); n = struct.unpack('<I', b[12:16])[0]
    return json.loads(b[20:20 + n]), b[28 + n:]


def merge(out, files):
    g, buf, mats, pics = None, bytearray(), {}, {}
    for p in files:
        a, bin_ = read(p)
        if g is None:
            g = {k: v for k, v in a.items() if k not in ('nodes', 'meshes', 'accessors', 'bufferViews', 'buffers', 'materials', 'scenes', 'scene', 'images', 'samplers', 'textures')}
            g.update(scene=0, scenes=[{'nodes': []}], nodes=[], meshes=[], accessors=[], bufferViews=[], materials=[])
        assert not a.get('skins') and not a.get('animations')
        pv, tx = {q['bufferView'] for q in a.get('images', [])}, []                   # pictures: once each, whatever set they come from
        for q in a.get('textures', []):
            im = a['images'][q['source']]; v = a['bufferViews'][im['bufferView']]; d = bin_[v.get('byteOffset', 0):v.get('byteOffset', 0) + v['byteLength']]; h = hashlib.md5(d).hexdigest()
            if h not in pics:
                pics[h] = len(g.setdefault('textures', [])); g.setdefault('samplers', [dict(SAMPLER)])
                g['bufferViews'].append({'buffer': 0, 'byteOffset': len(buf), 'byteLength': len(d)}); buf += d + b'\0' * (-len(d) % 4)
                g.setdefault('images', []).append(dict(im, bufferView=len(g['bufferViews']) - 1)); g['textures'].append({'source': len(g['images']) - 1, 'sampler': 0})
            tx.append(pics[h])
        o = {k: len(g[k]) for k in ('nodes', 'meshes', 'accessors', 'bufferViews')}; mm = {}; vm = {}
        for i, m in enumerate(a.get('materials', [])):
            if 'baseColorTexture' in m.get('pbrMetallicRoughness', {}):
                m = json.loads(json.dumps(m)); c = m['pbrMetallicRoughness']['baseColorTexture']; c['index'] = tx[c['index']]
            key = json.dumps(m, sort_keys=True)
            if key not in mats: mats[key] = len(g['materials']); g['materials'].append(m)
            mm[i] = mats[key]
        for i, v in enumerate(a['bufferViews']):
            if i in pv: continue
            vm[i] = len(g['bufferViews']); g['bufferViews'].append(dict(v, byteOffset=v.get('byteOffset', 0) + len(buf)))
        if pv:                                                              # texturise lays the pictures at the end of the file: leave them out
            bin_ = bin_[:min(a['bufferViews'][i].get('byteOffset', 0) for i in pv)]
        for v in a['accessors']: g['accessors'].append(dict(v, bufferView=vm[v['bufferView']]))
        for v in a['meshes']:
            g['meshes'].append(dict(v, primitives=[dict(q, attributes={k: x + o['accessors'] for k, x in q['attributes'].items()}, **({'indices': q['indices'] + o['accessors']} if 'indices' in q else {}), **({'material': mm[q['material']]} if 'material' in q else {})) for q in v['primitives']]))
        for v in a['nodes']:
            w = dict(v)
            if 'mesh' in w: w['mesh'] += o['meshes']
            if 'children' in w: w['children'] = [c + o['nodes'] for c in w['children']]
            g['nodes'].append(w)
        g['scenes'][0]['nodes'] += [c + o['nodes'] for c in a['scenes'][a.get('scene', 0)]['nodes']]
        buf += bin_ + b'\0' * (-len(bin_) % 4)
    g['buffers'] = [{'byteLength': len(buf)}]
    j = json.dumps(g, separators=(',', ':')).encode(); j += b' ' * (-len(j) % 4)
    with open(out, 'wb') as f:
        f.write(struct.pack('<4sII', b'glTF', 2, 12 + 8 + len(j) + 8 + len(buf)) + struct.pack('<I4s', len(j), b'JSON') + j + struct.pack('<I4s', len(buf), b'BIN\0')); f.write(buf)
    return triangles(g)


def triangles(g):
    return sum(g['accessors'][q['indices']]['count'] // 3 for n in g['nodes'] if 'mesh' in n for q in g['meshes'][n['mesh']]['primitives'])

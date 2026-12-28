#!/usr/bin/env python3
"""Split core glTF 2.0 GLB into geometry and authenticated exact TRS motion chunks."""
import argparse
import hashlib
import json
import math
import mmap
import os
from pathlib import Path
import shutil
import struct
import tempfile
import zipfile

MAX_KEYS = 200000
MAX_CLIP_BYTES = 32 * 1024 * 1024
MAGIC = b'VSM1'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compact_json(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def glb_read(mm):
    magic, version, size, n, kind = struct.unpack_from('<4sIII4s', mm)
    if (magic, version, size, kind) != (b'glTF', 2, len(mm), b'JSON'):
        raise ValueError('Invalid GLB header')
    doc = json.loads(mm[20:20+n])
    length, kind = struct.unpack_from('<I4s', mm, 20+n)
    start = 28+n
    if kind != b'BIN\0' or start+length != len(mm):
        raise ValueError('Invalid GLB BIN')
    if len(doc['buffers']) != 1 or 'uri' in doc['buffers'][0]:
        raise ValueError('Only embedded GLB supported')
    if doc['buffers'][0]['byteLength'] > length:
        raise ValueError('BIN shorter than buffer')
    return doc, start, length


def require_core(obj):
    if isinstance(obj, dict):
        if obj.get('extensions') or obj.get('extensionsUsed') or obj.get('extensionsRequired'):
            raise ValueError('Extension remapping requires explicit support; retain original GLB')
        for k, v in obj.items():
            if k != 'extras':
                require_core(v)
    elif isinstance(obj, list):
        for v in obj:
            require_core(v)


def aligned(data, pad=0):
    return data + bytes([pad]) * (-len(data) % 4)


def write_glb(path, doc, binary):
    meta = aligned(compact_json(doc), 32)
    binary = aligned(binary)
    with path.open('wb') as f:
        f.write(struct.pack('<4sIII4s', b'glTF', 2, 28+len(meta)+len(binary), len(meta), b'JSON'))
        f.write(meta)
        f.write(struct.pack('<I4s', len(binary), b'BIN\0'))
        f.write(binary)


def build(mm, doc, start, length, out):
    require_core(doc)
    views, accessors, nodes = doc['bufferViews'], doc['accessors'], doc['nodes']
    if not doc.get('animations'):
        raise ValueError('No animations')
    if len(nodes)>16384 or len(doc['animations'])>16384:
        raise ValueError('Runtime index limit')
    def view_span(i):
        v=views[i]
        off, n = v.get('byteOffset',0), v['byteLength']
        if v['buffer'] != 0 or off<0 or n<=0 or off+n>length:
            raise ValueError('Invalid bufferView')
        return off,n
    def span(i, components):
        a=accessors[i]
        if a['componentType']!=5126 or a['type']!={1:'SCALAR',3:'VEC3',4:'VEC4'}[components] or a.get('sparse') or a.get('normalized'):
            raise ValueError('Unsupported accessor; retain original GLB')
        v=views[a['bufferView']]
        offset,n=view_span(a['bufferView'])
        count, within, stride = a['count'], a.get('byteOffset',0), v.get('byteStride',components*4)
        size=(count-1)*stride+components*4
        if count<=0 or count>MAX_KEYS or within<0 or not components*4<=stride<=252 or within+size>n:
            raise ValueError('Invalid motion span')
        return offset+within,count,stride,size

    clips=[]
    target_nodes=set()
    motion_dir=out/'motions'
    motion_dir.mkdir()
    for idx, anim in enumerate(doc['animations']):
        seen=set()
        rows=[]
        spans={}
        data=bytearray()
        duration=0.0
        keys=0
        # Offset of first payload byte depends solely on channel count.
        header_size=8+40*len(anim['channels'])
        for channel in anim['channels']:
            target=channel['target']
            node=target['node']
            if not 0<=node<len(nodes) or 'skin' in nodes[node]:
                raise ValueError(f'Invalid animation target in {idx}')
            kind,components={'translation':(1,3),'rotation':(2,4),'scale':(3,3)}[target['path']]
            if (node,kind) in seen:
                raise ValueError('Duplicate target channel')
            seen.add((node,kind))
            target_nodes.add(node)
            sampler=anim['samplers'][channel['sampler']]
            interp=sampler.get('interpolation','LINEAR')
            if interp not in ('LINEAR','STEP'):
                raise ValueError('Unsupported interpolation; retain original GLB')
            t=span(sampler['input'],1)
            v=span(sampler['output'],components)
            if t[1]!=v[1]:
                raise ValueError('Mismatched motion lengths')
            keys+=t[1]
            if keys>MAX_KEYS:
                raise ValueError('Per clip key budget exceeded')
            prior=-1.0
            for k in range(t[1]):
                when=struct.unpack_from('<f',mm,start+t[0]+k*t[2])[0]
                if not math.isfinite(when) or when<0 or when<=prior:
                    raise ValueError('Invalid motion time')
                vals=struct.unpack_from('<'+'f'*components,mm,start+v[0]+k*v[2])
                if not all(map(math.isfinite,vals)) or (components==4 and sum(x*x for x in vals)<1e-6):
                    raise ValueError('Invalid motion values')
                prior=when
            duration=max(duration,prior)
            def store(s):
                key=(s[0],s[3])
                if key not in spans:
                    spans[key]=header_size+len(data)
                    data.extend(mm[start+s[0]:start+s[0]+s[3]])
                return spans[key]
            rows.extend((node,kind,interp=='STEP',store(t),t[1],t[2],t[3],store(v),v[2],v[3]))
        if not rows:
            raise ValueError('Empty animation')
        if len(data)+header_size>MAX_CLIP_BYTES:
            raise ValueError('Per clip byte budget exceeded')
        payload=struct.pack('<4sI',MAGIC,len(rows))+struct.pack('<'+'i'*len(rows),*rows)+data
        name=f'{idx:06d}.vsm'
        (motion_dir/name).write_bytes(payload)
        # Legacy playback verifies each unique source span in channel order.
        digest=hashlib.sha256()
        seen_spans=set()
        for r in range(0,len(rows),10):
            for off,n in [(rows[r+3],rows[r+6]),(rows[r+7],rows[r+9])]:
                if (off,n) not in seen_spans:
                    digest.update(payload[off:off+n]); seen_spans.add((off,n))
        clips.append(dict(name=anim.get('name',''),length=duration,file=name,size=len(payload),sha=sha(payload),spanSha=digest.hexdigest(),tracks=len(rows)//10,keys=keys))
    # Keep core geometry references only; avoid copying any animation-only view.
    doc.pop('animations')
    refs=[]
    for mesh in doc.get('meshes',[]):
        for p in mesh['primitives']:
            refs.extend((p['attributes'],k) for k in p['attributes'])
            if 'indices' in p:refs.append((p,'indices'))
            for target in p.get('targets',[]):
                refs.extend((target,k) for k in target)
    for skin in doc.get('skins',[]):
        if 'inverseBindMatrices' in skin:refs.append((skin,'inverseBindMatrices'))
    amap={}
    kept=[]
    for obj,k in refs:
        i=obj[k]
        if i not in amap:
            amap[i]=len(kept)
            kept.append(accessors[i])
        obj[k]=amap[i]
    doc['accessors']=kept
    vmap={}
    kept_views=[]
    binary=bytearray()
    def copy_view(i, within=0, size=None):
        off,n=view_span(i)
        size=n-within if size is None else size
        if within<0 or size<=0 or within+size>n:
            raise ValueError('Invalid retained view range')
        key=(i,within,size)
        if key not in vmap:
            binary.extend(b'\0'*(-len(binary)%4))
            v=dict(views[i],byteOffset=len(binary),byteLength=size)
            vmap[key]=len(kept_views)
            kept_views.append(v)
            binary.extend(mm[start+off+within:start+off+within+size])
        return vmap[key]
    def element_size(a):
        c={5120:1,5121:1,5122:2,5123:2,5125:4,5126:4}[a['componentType']]
        k=a['type']
        if k.startswith('MAT'):
            dim=int(k[-1]); return dim*((dim*c+3)//4*4)
        return c*{'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[k]
    for a in kept:
        if 'bufferView' in a:
            i=a['bufferView']; elem=element_size(a)
            stride=views[i].get('byteStride',elem)
            if stride<elem or a['count']<=0:raise ValueError('Invalid retained accessor')
            a['bufferView']=copy_view(i,a.get('byteOffset',0),(a['count']-1)*stride+elem)
            a.pop('byteOffset',None)
        if 'sparse' in a:
            sparse=a['sparse']
            for k,elem in [('indices',{5121:1,5123:2,5125:4}[sparse['indices']['componentType']]),('values',element_size(a))]:
                row=sparse[k]
                row['bufferView']=copy_view(row['bufferView'],row.get('byteOffset',0),elem*sparse['count'])
                row.pop('byteOffset',None)
    for image in doc.get('images',[]):
        if 'uri' in image:raise ValueError('External images not supported')
        image['bufferView']=copy_view(image['bufferView'])
    doc['bufferViews']=kept_views
    doc['buffers'][0]['byteLength']=len(binary)
    extras=doc.setdefault('extras',{})
    if 'valstraxMotionSplit' in extras:raise ValueError('Existing split index')
    extras['valstraxMotionSplit']=dict(version=1,sourceSha=sha(mm),nodes=sorted(target_nodes),clips=clips)
    write_glb(out/'base.glb',doc,binary)
    index=dict(version=1,sourceSha=extras['valstraxMotionSplit']['sourceSha'],baseSha=sha((out/'base.glb').read_bytes()),baseSize=(out/'base.glb').stat().st_size,clips=clips)
    (out/'index.json').write_bytes(compact_json(index))
    return index


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--zip',type=Path,help='Also create an Android local-import package')
    a=p.parse_args()
    if a.output.exists():p.error('Output exists; use a fresh directory')
    if a.zip and a.zip.exists():p.error('ZIP output already exists')
    a.output.parent.mkdir(parents=True,exist_ok=True)
    temp=Path(tempfile.mkdtemp(prefix='.motion-split-',dir=a.output.parent))
    try:
        with a.source.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
            doc,start,length=glb_read(mm)
            result=build(mm,doc,start,length,temp)
        os.rename(temp,a.output)
        if a.zip:
            a.zip.parent.mkdir(parents=True,exist_ok=True)
            fd,tmp=tempfile.mkstemp(prefix='.motion-package-',dir=a.zip.parent)
            os.close(fd)
            try:
                with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_STORED) as z:
                    for path in sorted(a.output.rglob('*')):
                        if path.is_file():z.write(path,str(path.relative_to(a.output)))
                # Do not overwrite an existing archive, including a concurrent writer.
                os.link(tmp,a.zip)
            finally:
                os.unlink(tmp)
        print(json.dumps({k:v for k,v in result.items() if k!='clips'}|{'clipCount':len(result['clips'])}))
    except BaseException:
        shutil.rmtree(temp,ignore_errors=True)
        raise

if __name__=='__main__':main()

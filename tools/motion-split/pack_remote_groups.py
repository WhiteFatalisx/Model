#!/usr/bin/env python3
"""Build authenticated release assets from a Valstrax split package."""
import argparse, base64, hashlib, json, mmap, os, re, shutil, sys, tempfile, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent/'tools/motion-split'))
from split_glb import glb_read, write_glb, compact_json
MAX_GROUP=32*1024*1024
MAX_CLIPS=32

def hashfile(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        while b:=f.read(1024*1024):h.update(b)
    return h.hexdigest()

def run(source, target, stem, default_name=None):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',stem):
        raise ValueError('Unsafe release asset name')
    if target.exists():raise ValueError('Output exists')
    target.parent.mkdir(parents=True,exist_ok=True)
    tmp=Path(tempfile.mkdtemp(prefix='.remote-motion-',dir=target.parent))
    try:
        with (source/'base.glb').open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
            doc,start,size=glb_read(mm)
            index=doc['extras']['valstraxMotionSplit']
            if index['version']!=1 or 'groups' in index:raise ValueError('Unsupported split index')
            clips=index['clips']
            if not 0<len(clips)<=16384:raise ValueError('Invalid clips')
            default_index=0 if default_name is None else next((i for i,c in enumerate(clips) if c['name']==default_name),-1)
            if default_index<0:raise ValueError('Default clip not found')
            default=source/'motions'/clips[default_index]['file']
            if default.stat().st_size<=4*1024*1024:
                index['inlineDefault']=dict(index=default_index,data=base64.b64encode(default.read_bytes()).decode('ascii'))
            groups=[]
            pending=[]
            pending_bytes=0
            def flush():
                nonlocal pending,pending_bytes
                if not pending:return
                num=len(groups)
                filename=f'{stem}-motion-{num:04d}.zip'
                path=tmp/filename
                with zipfile.ZipFile(path,'w',compression=zipfile.ZIP_STORED) as z:
                    for i,clip,p in pending:
                        z.write(p,clip['file'])
                        clip['group']=num
                if path.stat().st_size>MAX_GROUP:raise ValueError("ZIP exceeds 32 MiB")
                groups.append(dict(file=filename,size=path.stat().st_size,sha=hashfile(path),start=pending[0][0],count=len(pending)))
                pending=[];pending_bytes=0
            for i,clip in enumerate(clips):
                name=f'{i:06d}.vsm'
                if clip['file']!=name:raise ValueError('Invalid clip name')
                path=source/'motions'/name
                length=path.stat().st_size
                if length!=clip['size'] or hashfile(path)!=clip['sha'] or not 0<length<=MAX_GROUP:
                    raise ValueError(f'Clip {i} integrity failure')
                # Account for ZIP local/central overhead. A single large clip
                # cannot be split without altering its exact bytes.
                if pending and (pending_bytes+length+256>MAX_GROUP or len(pending)>=MAX_CLIPS):flush()
                pending.append((i,clip,path));pending_bytes+=length+256
            flush()
            index['groups']=groups
            base=tmp/(stem+'.glb')
            write_glb(base,doc,mm[start:start+size])
        manifest=dict(version=1,file=base.name,size=base.stat().st_size,sha=hashfile(base),sourceSha=index['sourceSha'],groups=groups,clips=len(clips))
        (tmp/'release.json').write_bytes(compact_json(manifest))
        os.rename(tmp,target)
        print(json.dumps(manifest,ensure_ascii=False))
    finally:
        if tmp.exists():shutil.rmtree(tmp)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path);p.add_argument('output',type=Path);p.add_argument('stem');p.add_argument('--default-name')
    a=p.parse_args();run(a.source,a.output,a.stem,a.default_name)
if __name__=='__main__':main()

#!/usr/bin/env python3
"""Private source archive intake, exact parameter indexing and GLB cross-check.
No third-party runtime; no model geometry or motion mutation; no network.
"""
import argparse, collections, hashlib, json, math, os, pathlib, re, stat, struct, sys, zipfile
from contextlib import contextmanager
SCHEMA='valstrax.private-source-preservation/1'
BLOCK=1024*1024
META_LIMIT=256*BLOCK
def require(ok,msg):
    if not ok: raise ValueError(msg)
def digest(data):return hashlib.sha256(data).hexdigest()
def u(fmt,data,off=0):return struct.unpack_from('<'+fmt,data,off)
def span(d,o,n):
    require(type(o)==int and type(n)==int and 0<=o<=len(d) and 0<=n<=len(d)-o,'source table bounds')
    return memoryview(d)[o:o+n]
def path_name(s):
    # zip paths must be original canonical relative paths; no drive, symlink, traversal.
    s=s.replace('\\','/')
    require(not s.startswith('/') and ':' not in s and '\x00' not in s,'unsafe source path')
    require(all(p not in ('','.','..') for p in s.split('/')),'unsafe source path segment')
    return s
def kind(name):
    f=pathlib.PurePosixPath(name.lower()).name
    m=re.search(r'\.([a-z0-9_]+)(?:\.\d+)?$',f)
    k=m.group(1) if m else 'untyped'
    if k in ('mod3','mesh'): return 'geometry',k
    if k in ('lmt','motlist','mot','motbank','motfsm','motlistbank'):return 'motion',k
    if k in ('timl','motlistinfo','motsync'):return 'event',k
    if k in ('ctc','ccl','chain','chain2','clsp','spn2','spn'):return 'physics',k
    if k in ('mrl3','mdf','mdf2','tex','rtex','png','dds','tga','jpg','jpeg','sfurov','sfur'):return 'material',k
    if k in ('mpi','mpm','fmtc','pfb','user','ucb','mothead','scn','link'):return 'parts-prefab-parameters',k
    if k in ('actp2','actp','thk','thklst','dtt_grp','col','fsm','fsm2','em_dmg','efx','efl','vfx','sobj','sbkr'):return 'action-state-effect',k
    return 'other-source',k
@contextmanager
def sources(src,prefix):
    src=pathlib.Path(src)
    selected=lambda s:not prefix or any(s.casefold()==p.casefold() or s.casefold().startswith(p.casefold()+'/') for p in prefix)
    records=[];seen=set()
    if src.is_dir():
        for p in sorted(src.rglob('*')):
            require(not p.is_symlink(),'source tree contains symlink; use explicitly resolved copy')
            if not p.is_file(): continue
            rel=path_name(p.relative_to(src).as_posix())
            if selected(rel):records.append((rel,p.stat().st_size,lambda p=p:p.open('rb')))
        handle=None
    else:
        require(src.is_file() and zipfile.is_zipfile(src),'source must be local directory or ZIP')
        handle=zipfile.ZipFile(src)
        for i in handle.infolist():
            if i.is_dir():continue
            rel=path_name(i.filename)
            require(stat.S_IFMT(i.external_attr>>16) not in (stat.S_IFLNK,stat.S_IFCHR,stat.S_IFBLK,stat.S_IFIFO,stat.S_IFSOCK),'archive nonregular entry')
            if selected(rel):records.append((rel,i.file_size,lambda i=i:handle.open(i,'r')))
    try:
        for rel,_,_ in records:
            require(rel.casefold() not in seen,'source casefold or duplicate file collision')
            seen.add(rel.casefold())
        require(records,'scope selected no source files')
        yield sorted(records,key=lambda row:row[0])
    finally:
        if handle:handle.close()
def event_index(d,off):
    if not off:return []
    q,n=u('QQ',span(d,off,16));require(n<=4096,'excessive event groups')
    span(d,q,24*n);groups=[]
    for i in range(n):
        r,m,g,raw=u('QQII',d,q+24*i);require(m<=4096,'excessive event tracks');span(d,r,m*24);tracks=[]
        for j in range(m):
            k,nk,h,ty=u('QQII',d,r+24*j);require(nk<=1000000,'excessive event keys')
            rawkeys=span(d,k,nk*20)
            tracks.append(dict(trackHash=f'{h:08x}',typeRaw=ty,keyOffset=k,keyCount=nk,keyRecordBytes=20,keySha256=digest(rawkeys)))
        groups.append(dict(groupHash=f'{g:08x}',unknownRaw=raw,groupOffset=q+24*i,tracks=tracks))
    return groups
def lmt(d):
    require(d[:4]==b'LMT\0','LMT magic');version,count=u('HH',d,4);require(version==95,'unverified LMT version')
    span(d,16,count*8);slots=[];seen={}
    for i in range(count):
        o,=u('Q',d,16+i*8)
        row=dict(slot=i,headerOffset=o)
        if o:
            span(d,o,96);p,n,f,l=u('Qiii',d,o);require(0<=n<=4096 and 0<=f<=1000000,'LMT motion header')
            if n:span(d,p,n*48)
            event,=u('Q',d,o+88)
            row.update(frameCount=f,loopFrame=l,trackTableOffset=p,trackCount=n,eventOffset=event)
            if o in seen:row['aliasOfSlot']=seen[o]
            else:
                seen[o]=i
                row['events']=event_index(d,event)
        slots.append(row)
    return dict(format='LMT95',sourceUnits='source frames; 60fps common World import convention, preserve source frame values',slots=slots)
def timl(d):
    # Standalone TIML index has 64-bit pointer-table offset and count.
    off,n=u('QQ',d,16);require(n<=4096,'excessive TIML count');span(d,off,n*8)
    return dict(format='standalone-TIML',slots=[dict(slot=i,eventOffset=o,events=event_index(d,o)) for i in range(n) for o, in [u('Q',d,off+i*8)]])
def ctc(d):
    require(d[:4]==b'CTC\0','CTC magic');ver,=u('I',d,4);require(ver==28,'unverified CTC version')
    n,m=u('II',d,16);require(n<=4096 and m<=65536 and len(d)==80+80*n+112*m,'CTC table size')
    groups=[];ix=0
    for i in range(n):
        off=80+i*80;record=span(d,off,80);count,=u('I',record)
        require(0<count<=m-ix,'CTC source node count')
        nodes=[]
        for j in range(count):
            at=80+80*n+112*ix;raw=span(d,at,112);ix+=1
            nodes.append(dict(sourceOffset=at,boneFunctionId=u('I',raw,72)[0],fixedEndRaw=raw[66],matrix=list(u('16f',raw)),radius=u('f',raw,80)[0],unknownFloats=list(u('3f',raw,84)),rawHex=raw.hex()))
        groups.append(dict(sourceOffset=off,collisionRaw=record[4],weightinessRaw=record[5],gravity=list(u('3f',record,32)),damping=u('f',record,48)[0],coneLimitRaw=u('f',record,52)[0],tensionRaw=u('f',record,56)[0],windMultiplierRaw=u('f',record,72)[0],rawHex=record.hex(),nodes=nodes))
    require(ix==m,'CTC node count mismatch')
    return dict(format='CTC28',headerRawHex=span(d,0,80).hex(),groups=groups)
def mod3(d):
    require(d[:4]==b'MOD\0','MOD3 magic')
    ver,bones,meshes,mats=u('HHHH',d,4);require(ver==237 and bones<=512 and meshes<=2048 and mats<=2048,'unverified MOD3 header')
    nb,nf,ne=u('III',d,12);bo,gro,mo,mesh,ve,fa=u('6Q',d,48)
    span(d,bo,bones*152+512);span(d,mo,mats*128);span(d,mesh,meshes*80)
    matlist=[bytes(span(d,mo+i*128,128)).split(b'\0',1)[0].decode('utf-8','backslashreplace') for i in range(mats)]
    bs=[]
    for i in range(bones):
        off=bo+i*24;raw=span(d,off,24);fid,par,child=u('HBB',raw);require(par==255 or par<bones,'MOD3 bone parent out of bounds')
        bs.append(dict(index=i,functionId=fid,parent=par,child=child,recordRawHex=raw.hex(),localMatrixRawHex=span(d,bo+bones*24+i*64,64).hex(),inverseGlobalMatrixRawHex=span(d,bo+bones*88+i*64,64).hex()))
    parts=[]
    for i in range(meshes):
        off=mesh+i*80;raw=span(d,off,80);_,vc,g,mi,lod=u('HHHHI',raw);require(mi<mats,'MOD3 material index');require(lod!=0,'MOD3 empty lod mask')
        parts.append(dict(partIndex=i,visibleConditionRaw=g,lodMask=lod,lodLowestSetBit=(lod&-lod).bit_length()-1,materialIndex=mi,material=matlist[mi],vertexCount=vc,faceIndexCount=u('I',raw,32)[0],recordRawHex=raw.hex(),eyeOverlayCandidate=(g==90)))
    return dict(format='MOD3v237',vertexCountHeader=nb,faceCountHeader=nf,edgeCountHeader=ne,materials=matlist,bones=bs,remapTableRawHex=span(d,bo+bones*152,512).hex(),parts=parts,vertexBufferOffset=ve,faceBufferOffset=fa,visibilityNote='mesh conditions retained as raw values; 90 candidate may be eyelid by source-specific evidence; timing is not inferred')
def mrl3(d):
    require(d[:4]==b'MRL\0','MRL3 magic')
    nm,nt,tx,mt=u('IIQQ',d,16);require(nm<=2048 and nt<=65536,'MRL3 table limit');span(d,tx,nt*272);span(d,mt,nm*56)
    textures=[]
    for i in range(nt):
        off=tx+i*272;raw=span(d,off,272)
        textures.append(dict(index=i+1,path=bytes(raw[16:]).split(b'\0',1)[0].decode('utf8','backslashreplace'),recordRawHex=raw.hex()))
    materials=[]
    for i in range(nm):
        off=mt+i*56;raw=span(d,off,56);_,mh,sh,skin,size=u('5I',raw);n=raw[22]//2;dataOff,=u('I',raw,48);payload=span(d,dataOff,size);require(n*16<=size,'MRL3 resource table')
        resources=[]
        for j in range(n):
            rec=payload[j*16:(j+1)*16];rh,rid=u('II',rec,4);kind=rec[0]&15
            row=dict(typeRaw=rec[0],resourceHashRaw=rh,resourceIdRaw=rid,recordRawHex=rec.hex())
            if kind==2 and 1<=rid<=nt:row['texturePath']=textures[rid-1]['path']
            resources.append(row)
        materials.append(dict(materialIndex=i,materialHashRaw=mh,shaderHashRaw=sh,skinHashRaw=skin,alphaCoefficientByte=raw[24],alphaCoefficientRatio=raw[24]/255,flagsRawHex=raw[24:32].hex(),headerRawHex=raw.hex(),resourceRecords=resources,parameterBlockRawHex=payload[n*16:].hex(),payloadSha256=digest(payload),sourceOffset=dataOff))
    return dict(format='MRL3-bounded',textures=textures,materials=materials,unresolved='Shader property block types need verified source dictionaries; raw bytes retained, no guessing')
def mdf2(d):
    require(d[:4]==b'MDF\0','MDF magic');headVersion,n=u('HH',d,4);require(n<=2048,'MDF count')
    # Verified layout for RE Rise .mdf2.23, caller restricts file suffix.
    span(d,16,n*80)
    def text16(off):
        require(0<=off<len(d) and off%2==0,'MDF string offset')
        end=off
        while end+2<=len(d) and end-off<32768:
            if d[end:end+2]==b'\0\0':return bytes(d[off:end]).decode('utf-16-le','strict')
            end+=2
        raise ValueError('MDF string not terminated')
    out=[]
    for i in range(n):
        raw=span(d,16+i*80,80);name,matHash,block,np,nt,gn,gp,shader,flags=u('Q8I',raw);ph,th,gpu,pd,mmtr=u('5Q',raw,40)
        require(np<=65536 and nt<=65536 and block<=META_LIMIT,'MDF tables');span(d,ph,np*24);span(d,th,nt*32);payload=span(d,pd,block)
        props=[];textures=[]
        for j in range(np):
            rec=span(d,ph+j*24,24);pn,h16,h8,po,pc,flag=u('QIIIHH',rec)
            data=span(payload,po,pc*4);bits=list(u(str(pc)+'I',data));values=list(u(str(pc)+'f',data));values=[x if math.isfinite(x) else None for x in values]
            props.append(dict(name=text16(pn),hashUtf16=h16,hashUtf8=h8,offset=po,count=pc,flagRaw=flag,valueBits=bits,floatInterpretation=values,recordRawHex=rec.hex()))
        for j in range(nt):
            rec=span(d,th+j*32,32);typ,h16,h8,path=u('QIIQ',rec)
            textures.append(dict(type=text16(typ),path=text16(path),hashUtf16=h16,hashUtf8=h8,recordRawHex=rec.hex()))
        out.append(dict(materialName=text16(name),materialHashRaw=matHash,shaderTypeRaw=shader,flagsRaw=flags,mmtrPath=text16(mmtr),headerRawHex=raw.hex(),sourceOffset=pd,parameterBlockRawHex=payload.hex(),properties=props,textures=textures,gpuNameCountRaw=gn,gpuPathCountRaw=gp,gpuTableOffsetRaw=gpu))
    return dict(format='MDF2.23',headerVersionRaw=headVersion,materials=out,semantics='Declared typed property names and all value bit patterns preserved; float interpretation is not native shader behavior')
def motlist(d):
    v,=u('I',d);require(d[4:8]==b'mlst','motlist magic')
    # Rise 528 pointer-table layout proven with actual local source. Unknown headers retained raw.
    require(v==528,'unverified motlist version; preserve original bytes without guessing')
    table,=u('Q',d,16);n,=u('I',d,48);require(n<=50000,'motlist count');span(d,table,n*8)
    slots=[];seen={}
    for i in range(n):
        o,=u('Q',d,table+i*8);row=dict(slot=i,headerOffset=o)
        if o:
            span(d,o,8);magic=bytes(span(d,o+4,4));row['recordTypeRaw']=magic.decode('ascii','backslashreplace')
            if magic!=b'mot ':
                # Motion-tree and other records are real bank entries, not playable clips.
                row['metadataStatus']='opaque table record; source bytes preserved'
                row['recordHeaderHex']=span(d,o,min(32,len(d)-o)).hex()
                if o in seen:row['aliasOfSlot']=seen[o]
                else:seen[o]=i
                slots.append(row);continue
            span(d,o,124)
            version,=u('I',d,o);size,=u('I',d,o+12);frame,=u('f',d,o+96)
            bones,tracked=u('HH',d,o+112);fps,=u('I',d,o+120)
            require(math.isfinite(frame) and frame>=0,'nonfinite motion frames')
            row.update(motVersion=version,declaredBlockSizeRaw=size,frameCountRaw=frame,frameRateRaw=fps,boneCount=bones,trackedBoneCount=tracked,headerSha256=digest(span(d,o,124)))
            nameRel,=u('Q',d,o+88);row['nameRelativeOffsetRaw']=nameRel
            if nameRel:
                start=o+nameRel;span(d,start,2);end=start
                while end+2<=len(d) and end-start<32768 and d[end:end+2]!=b'\0\0':end+=2
                if end+2<=len(d) and d[end:end+2]==b'\0\0':row['motionName']=bytes(d[start:end]).decode('utf-16le','backslashreplace')
                else:row['motionNameStatus']='unterminated; raw source retained'
            if o in seen:row['aliasOfSlot']=seen[o]
            else:seen[o]=i
        slots.append(row)
    return dict(format='RE-motlist528',slotTableOffset=table,slots=slots,semantics='exact pointer slots, duplicate addresses are aliases, no silent clamping or resampling')
def scan(src,prefix,game,model,destination=None):
    require(re.fullmatch(r'[A-Za-z0-9_-]{1,80}',model) is not None,'invalid logical model identity')
    result=dict(schema=SCHEMA,visibility='private',game=game,model=model,scope=prefix,files=[],unknownParametersPolicy='unrecognized source fields and original weights/materials/AI/event bytes remain exactly preserved in verified source archive or staged tree; not all playable in GLB')
    with sources(src,prefix) as records:
        # New destination only. Never replace existing files or source.
        output=pathlib.Path(destination) if destination else None
        if output:
            require(not output.exists(),'staging output already exists')
            require(not (pathlib.Path(src).is_dir() and output.resolve().is_relative_to(pathlib.Path(src).resolve())),'refusing staging within source tree')
            output.mkdir(parents=True)
        for path,size,opener in records:
            group,fmt=kind(path);parse={'lmt':lmt,'timl':timl,'ctc':ctc,'mod3':mod3,'motlist':motlist,'mrl3':mrl3}.get(fmt)
            if fmt=='mdf2' and path.lower().endswith('.mdf2.23'):parse=mdf2
            h=hashlib.sha256();total=0;data=bytearray() if parse and size<=META_LIMIT else None;head=bytearray()
            f_out=None
            try:
                if output:
                    target=output/path;target.parent.mkdir(parents=True,exist_ok=True);f_out=target.open('xb')
                with opener() as original:
                    while True:
                        b=original.read(BLOCK)
                        if not b:break
                        h.update(b);total+=len(b)
                        if len(head)<64:head.extend(b[:64-len(head)])
                        if f_out:f_out.write(b)
                        if data is not None:data.extend(b)
                require(total==size,'source size changed while hashing')
            finally:
                if f_out:f_out.close()
            row=dict(path=path,size=total,sha256=h.hexdigest(),category=group,sourceExtension=fmt,headerPrefixHex=head.hex())
            if parse:
                if data is None:row['metadataStatus']='unparsed: exceeds metadata limit; full bytes hashed'
                else:
                    try:row['metadata']=parse(data);row['metadataStatus']='indexed'
                    except (ValueError,struct.error,OverflowError,UnicodeError) as exc:row['metadataStatus']='unparsed: '+str(exc)
            else:row['metadataStatus']='raw-preserved; no parser claimed'
            result['files'].append(row)
    result['fileCount']=len(result['files']);result['totalBytes']=sum(r['size']for r in result['files'])
    result['countsByCategory']=dict(collections.Counter(r['category']for r in result['files']))
    result['indexStatusCounts']=dict(collections.Counter(r['metadataStatus'].split(':')[0]for r in result['files']))
    return result
def verify(manifest,src):
    expected={r['path']:(r['size'],r['sha256']) for r in manifest['files']};seen={}
    with sources(src,manifest.get('scope',[])) as records:
        for p,n,opener in records:
            with opener()as f:seen[p]=(n,hashlib.file_digest(f,'sha256').hexdigest())
    require(seen==expected,'source file inventory or content hash differs')
    return len(seen)
def glb_audit(manifest,path):
    with pathlib.Path(path).open('rb')as f:
        h=hashlib.file_digest(f,'sha256').hexdigest();size=f.tell();f.seek(0);magic,v,total=u('III',f.read(12));require(magic==0x46546c67 and v==2 and total==os.path.getsize(path),'invalid GLB header')
        n,ty=u('II',f.read(8));require(ty==0x4e4f534a and 0<n<=META_LIMIT and n%4==0,'invalid GLB JSON chunk')
        g=json.loads(f.read(n));k,bt=u('II',f.read(8));require(bt==0x004e4942 and 28+n+k==total,'invalid GLB binary length')
        binsha=hashlib.file_digest(f,'sha256').hexdigest()
    bank={}
    for row in manifest['files']:
        md=row.get('metadata',{})
        if md.get('format')=='LMT95':
            stem=pathlib.PurePosixPath(row['path']).stem.lower()
            for q in md['slots']:
                if q['headerOffset']:bank.setdefault((stem,q['slot']),[]).append((row['path'],q))
    re_bank={}
    for row in manifest['files']:
        md=row.get('metadata',{})
        if md.get('format')=='RE-motlist528':
            stem=re.sub(r'\.motlist\.\d+$','',pathlib.PurePosixPath(row['path']).name,flags=re.I).lower()
            for q in md['slots']:
                if q.get('recordTypeRaw')=='mot ' and q.get('motionName'):
                    re_bank.setdefault((stem,q['motionName']),{}).setdefault((row['path'],q['headerOffset']),[]).append(q)
    matched=[];unmatched=[];used=set();used_re=set()
    for a in g.get('animations',[]):
        name=a.get('name','');m=re.fullmatch(r'[^|]+\|\s*([^|]+?)\s*\|\s*(\d+)',name)
        candidates=bank.get((m[1].lower(),int(m[2])),[]) if m else []
        meta=a.get('extras',{})
        row=dict(exportedName=name,channels=len(a.get('channels',[])),samplers=len(a.get('samplers',[])))
        if len(candidates)==1:
            p,q=candidates[0];row.update(sourcePath=p,sourceSlot=q['slot'],sourceHeaderOffset=q['headerOffset']);used.add((p,q['slot']));matched.append(row)
        else:
            candidates_re=re_bank.get((str(meta.get('sourceBank','')).lower(),meta.get('sourceMotionName')), {})
            if len(candidates_re)==1:
                (p,offset),rows=next(iter(candidates_re.items()));used_re.add((p,offset))
                row.update(sourcePath=p,sourceSlots=[q['slot']for q in rows],sourceHeaderOffset=offset,sourceMotionName=meta['sourceMotionName'],exportedMotionId=meta.get('sourceMotionId'),sourceMotionRole=meta.get('sourceMotionRole'),partialTrackSet=meta.get('partialTrackSet'),mapping='exact native bank + embedded motion name; exported motion ID is NOT pointer slot')
                matched.append(row)
            else:row['reason']='unmapped or ambiguous source identity';unmatched.append(row)
    source_unmapped=[dict(path=p,slot=q['slot'],headerOffset=q['headerOffset'],aliasOfSlot=q.get('aliasOfSlot'))for xs in bank.values()for p,q in xs if (p,q['slot'])not in used]
    re_unmapped=[dict(path=p,headerOffset=off,slots=[q['slot']for q in rows])for xs in re_bank.values()for (p,off),rows in xs.items()if (p,off)not in used_re]
    eye=[]
    for row in manifest['files']:
        for p in row.get('metadata',{}).get('parts',[]):
            if p.get('eyeOverlayCandidate'):eye.append(dict(sourcePath=row['path'],sourcePart=p['partIndex'],group=p['visibleConditionRaw'],material=p['material'],vertices=p['vertexCount'],lod=p['lodLowestSetBit']))
    mesh=[]
    for node in g.get('nodes',[]):
        if 'mesh'in node:
            m=g['meshes'][node['mesh']];mesh.append(dict(name=node.get('name'),extras=node.get('extras',{}),primitives=[dict(attributes=sorted(p.get('attributes',{})),material=p.get('material'))for p in m.get('primitives',[])]))
    return dict(schema='valstrax.private-glb-trace-audit/1',glbSha256=h,glbBytes=total,binSha256=binsha,meshCount=len(g.get('meshes',[])),skinCount=len(g.get('skins',[])),nodeCount=len(g.get('nodes',[])),animationCount=len(g.get('animations',[])),mappedAnimations=matched,unmappedAnimations=unmatched,unreferencedLmtSlots=source_unmapped,unreferencedReMotionPointers=re_unmapped,sourceEyeOverlayCandidates=eye,sampleMeshMetadata=mesh,warning='unreferenced slots are an audit queue, not proof of omission: aliases/dedup/FS/empty/event-only need explicit mapping. No geometry or motion rewritten.')
def public_trace(source_manifest,glb_report,plan):
    """Explicit allowlist: excludes file rows, raw bytes, actual user paths, track keys."""
    require(source_manifest.get('schema')==SCHEMA and glb_report.get('schema')=='valstrax.private-glb-trace-audit/1','trace input schema')
    require(plan.get('rootMotion') in ('preserve','documented-preview-only','unknown'),'root policy required')
    require(plan.get('geometry') in ('source-parts-preserved','documented-omissions','unknown'),'geometry policy required')
    require(plan.get('physics') in ('source-parameters-sidecar','none','unknown'),'physics policy required')
    require(plan.get('units') in ('metres','centimetres','unknown'),'units required')
    require(plan.get('sourceBasis') in ('declared-by-converter','unresolved'),'source basis policy required')
    require(re.fullmatch(r'[A-Za-z0-9_-]{1,80}',source_manifest['model']) is not None,'invalid public model identity')
    return dict(schema='valstrax.conversion-trace/1',game=source_manifest['game'],model=source_manifest['model'],assetSha256=glb_report['glbSha256'],assetBytes=glb_report['glbBytes'],privateSourceManifestSha256=plan['privateSourceManifestSha256'],sourceFileCount=source_manifest['fileCount'],sourceByteCount=source_manifest['totalBytes'],sourceCategoryCounts=source_manifest['countsByCategory'],resultCounts=dict(nodes=glb_report['nodeCount'],meshes=glb_report['meshCount'],skins=glb_report['skinCount'],animations=glb_report['animationCount'],mappedAnimations=len(glb_report['mappedAnimations']),unmappedAnimations=len(glb_report['unmappedAnimations']),unreferencedLmtSlots=len(glb_report['unreferencedLmtSlots']),sourceEyeCandidates=len(glb_report['sourceEyeOverlayCandidates']),unreferencedReMotionPointers=len(glb_report.get('unreferencedReMotionPointers',[])),partialTrackSet=sum(a.get('partialTrackSet') is True for a in glb_report['mappedAnimations'])),policy={k:plan[k]for k in ('rootMotion','geometry','physics','units','sourceBasis')},unresolved=['native-runtime-events-not-inferred','unreferenced-slots-require-reconciliation','original-source-private'])
def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='command',required=True)
    q=s.add_parser('scan');q.add_argument('source');q.add_argument('manifest');q.add_argument('--game',choices=['world','rise','wilds'],required=True);q.add_argument('--model',required=True);q.add_argument('--prefix',action='append',default=[]);q.add_argument('--extract-to')
    q=s.add_parser('verify');q.add_argument('source');q.add_argument('manifest')
    q=s.add_parser('audit-glb');q.add_argument('manifest');q.add_argument('glb');q.add_argument('report')
    q=s.add_parser('public-trace');q.add_argument('manifest');q.add_argument('report');q.add_argument('output');q.add_argument('--root-motion',required=True,choices=['preserve','documented-preview-only','unknown']);q.add_argument('--geometry',required=True,choices=['source-parts-preserved','documented-omissions','unknown']);q.add_argument('--physics',required=True,choices=['source-parameters-sidecar','none','unknown']);q.add_argument('--units',required=True,choices=['metres','centimetres','unknown']);q.add_argument('--source-basis',required=True,choices=['declared-by-converter','unresolved'])
    a=p.parse_args()
    if a.command=='scan':
        # Validate destination before any work. Never overwrite existing manifest.
        out=pathlib.Path(a.manifest);require(not out.exists(),'manifest exists')
        obj=scan(a.source,[path_name(p)for p in a.prefix],a.game,a.model,a.extract_to)
        with out.open('x',encoding='utf-8')as f:json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False)
        print(obj['fileCount'],obj['totalBytes'],obj['countsByCategory'],obj['indexStatusCounts'])
        if a.extract_to:print('verified staged files',verify(obj,a.extract_to))
    elif a.command=='verify':
        print('verified',verify(json.loads(pathlib.Path(a.manifest).read_text()),a.source),'files')
    elif a.command=='audit-glb':
        report=glb_audit(json.loads(pathlib.Path(a.manifest).read_text()),a.glb)
        with pathlib.Path(a.report).open('x',encoding='utf-8')as f:json.dump(report,f,indent=2,ensure_ascii=False,allow_nan=False)
        print(report['animationCount'],'GLB animations:',len(report['mappedAnimations']),'mapped',len(report['unmappedAnimations']),'unmapped',len(report['unreferencedLmtSlots']),'source slot identities not mapped')
    else:
        source_path=pathlib.Path(a.manifest)
        raw=source_path.read_bytes();manifest=json.loads(raw);report=json.loads(pathlib.Path(a.report).read_text())
        obj=public_trace(manifest,report,dict(rootMotion=a.root_motion,geometry=a.geometry,physics=a.physics,units=a.units,sourceBasis=a.source_basis,privateSourceManifestSha256=digest(raw)))
        with pathlib.Path(a.output).open('x',encoding='utf-8')as f:json.dump(obj,f,indent=2,ensure_ascii=False,allow_nan=False)
        print('public metadata only',obj['assetSha256'])
if __name__=='__main__':
    try:main()
    except (OSError,ValueError,zipfile.BadZipFile,struct.error) as exc:sys.exit(str(exc))

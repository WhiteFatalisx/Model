#!/usr/bin/env python3
"""Private, declarative authoring capability inventory. Does not apply controls,
modify GLB or execute a third-party preview engine. Runtime support is explicit."""
import argparse,hashlib,json,math,pathlib,re,struct,sys
def need(v,msg):
    if not v:raise ValueError(msg)
def sha(p):
    with pathlib.Path(p).open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load_glb(p):
    with pathlib.Path(p).open('rb')as f:
        h=hashlib.file_digest(f,'sha256').hexdigest();f.seek(0)
        magic,v,n=struct.unpack('<III',f.read(12));need(magic==0x46546c67 and v==2 and n==pathlib.Path(p).stat().st_size,'GLB header')
        length,t=struct.unpack('<II',f.read(8));need(t==0x4e4f534a and 0<length<=256*1024*1024,'GLB metadata')
        g=json.loads(f.read(length))
    return h,g
def ctrl(id,unit,default,low=None,high=None,step=None,status='not-implemented',effect='preview-only',**target):
    d=dict(id=id,unit=unit,default=default,runtimeStatus=status,effect=effect,**target)
    if low is not None:
        need(type(default) in (int,float) and math.isfinite(default) and low<=default<=high,'control default outside safe declared domain')
        d.update(min=low,max=high,step=step)
    return d
def build(manifest_path,glb_path,main=None,physics=None):
    manifest=json.loads(pathlib.Path(manifest_path).read_text());need(manifest['schema']=='valstrax.private-source-preservation/1','source schema')
    assetSha,g=load_glb(glb_path)
    out=dict(schema='valstrax.private-realtime-authoring/1',assetSha=assetSha,sourceManifestSha=sha(manifest_path),model=manifest['model'],sourceRecords=[],controls=[],unresolved=[],notes=['Values read from actual converted GLB are GLB defaults, not necessarily native engine shader parameters. Native raw source files remain private.', 'Proposed preview ranges are independent editor controls; not claims of native game bounds. No controls are activated by this descriptor.'])
    controls=out['controls']
    materials=g.get('materials',[])
    sourceMaterialPaths=[dict(path=f['path'],sha256=f['sha256'],size=f['size'])for f in manifest['files']if f['sourceExtension']in ('mrl3','mdf','mdf2','tex')]
    out['sourceRecords'].extend(sourceMaterialPaths)
    def number(v,maximum=1):return type(v) in (int,float) and math.isfinite(v) and 0<=v<=maximum
    for i,m in enumerate(materials):
        target={'materialIndex':i,'materialName':m.get('name',''),'evidence':'GLB defaults; native source association unresolved unless separately mapped'}
        pbr=m.get('pbrMetallicRoughness',{})
        for label,k in [('material.metallicFactor','metallicFactor'),('material.roughnessFactor','roughnessFactor')]:
            val=pbr.get(k,1)
            if number(val):controls.append(ctrl(label,'ratio',val,0,1,.01,**target))
            else:out['unresolved'].append(f'material {i} invalid {k}; no slider')
        if 'normalTexture'in m:
            val=m['normalTexture'].get('scale',1)
            if number(val,2.5):controls.append(ctrl('material.normalScale','ratio',val,0,2.5,.05,**target))
            else:out['unresolved'].append(f'material {i} normalScale outside editor bounds')
        if m.get('alphaMode','OPAQUE')=='BLEND':
            v=pbr.get('baseColorFactor',[1,1,1,1])
            if len(v)==4 and number(v[3]):controls.append(ctrl('material.blendOpacity','ratio',v[3],0,1,.01,**target))
        if m.get('alphaMode')=='MASK':
            v=m.get('alphaCutoff',.5)
            if number(v):controls.append(ctrl('material.alphaCutoff','ratio',v,0,1,.01,**target))
        trans=m.get('extensions',{}).get('KHR_materials_transmission')
        if isinstance(trans,dict) and number(trans.get('transmissionFactor',0)) and trans.get('transmissionFactor',0)>0:
            default=trans['transmissionFactor']
            controls.append(ctrl('material.transmissionMultiplier','ratio',1,0,min(1.5,1/default),.05,sourceFactor=default,**target))
        # Changing side mode may require dedicated Filament material variants;
        # never pretend it is live-supported.
        controls.append(ctrl('material.doubleSided','boolean',bool(m.get('doubleSided',False)),**target))
    if main:
        source=next((f for f in manifest['files']if f['path']==main),None)
        need(source and source.get('metadata',{}).get('format')=='MOD3v237','explicit main MOD3 not found')
        byindex={p['partIndex']:p for p in source['metadata']['parts']}
        for i,n in enumerate(g.get('nodes',[])):
            if 'mesh'not in n:continue
            m=re.fullmatch(r'LOD_(\d+)_Group_(\d+)_Sub_(\d+)__(.+)',n.get('name',''))
            if not m:continue
            part=byindex.get(int(m[3]))
            if not part or part['visibleConditionRaw']!=int(m[2]) or part['lodLowestSetBit']!=int(m[1]) or part['material']!=m[4]:continue
            controls.append(ctrl('part.visibility','boolean',True,status='requires-exact-appearance-config',nodeIndex=i,nodeName=n['name'],sourcePartIndex=part['partIndex'],sourceVisibilityConditionRaw=part['visibleConditionRaw'],sourcePath=main,sourceSha=source['sha256'],evidence='exact source part identity; default true describes exported geometry, not native damage or eyelid timing'))
    controls.append(ctrl('animation.smoothingSigma','milliseconds',0,0,250,10,evidence='non-native optional preview processing; never applied to original export'))
    controls.append(ctrl('preview.groundPhysics','boolean',False,evidence='synthetic editor helper; not native mechanics'))
    controls.append(ctrl('preview.hairGroundClamp','boolean',False,evidence='synthetic editor helper; not native mechanics'))
    controls.append(ctrl('preview.legIK','boolean',False,evidence='synthetic editor helper; requires verified rig/limits per model'))
    if physics:
        cfg=json.loads(pathlib.Path(physics).read_text());need(cfg['assetSha']==assetSha and cfg.get('mode')=='source-parameter-reconstruction-v1','physics does not bind exact GLB')
        allNodes=set();sources={f['sha256']:f for f in manifest['files']}
        for i,c in enumerate(cfg['chains']):
            e=c['evidence'];f=sources.get(e['sourceSha']);need(f is not None and f['sourceExtension']=='ctc' and pathlib.PurePosixPath(f['path']).name==e['sourceFile'],'source physics file hash mismatch')
            joints=c['joints'];need(len(set(joints))==len(joints) and not allNodes.intersection(joints),'repeated simulated bone')
            allNodes.update(joints)
            controls.append(ctrl('physics.chainEnabled','boolean',True,status='not-implemented-per-chain',chainIndex=i,joints=joints,sourcePath=f['path'],sourceSha=f['sha256'],sourceParameters={k:c[k]for k in ('lengths','gravity','gravityFactors','damping','radius','angleLimits')},evidence='source-parameter reconstruction; native engine behavior not claimed'))
        controls.append(ctrl('physics.enabled','boolean',bool(cfg['defaultEnabled']),status='supported-valstrax-validated-config',profileSha=sha(physics),evidence='existing validated portable solver'))
        controls.append(ctrl('physics.strength','percent',100,0,150,1,profileSha=sha(physics),evidence='optional editor multiplier; 100% source reconstruction baseline, not native parameter'))
    out['unresolved']+=['exact native shader/controller behavior not inferred','native blink/sleep timing not inferred','unsupported parameters remain privately archived, not exposed as sliders']
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('manifest');p.add_argument('glb');p.add_argument('out');p.add_argument('--source-main');p.add_argument('--physics-profile');a=p.parse_args()
    try:
        result=build(a.manifest,a.glb,a.source_main,a.physics_profile)
        with pathlib.Path(a.out).open('x',encoding='utf8')as f:json.dump(result,f,indent=2,ensure_ascii=False,allow_nan=False)
        print('controls',len(result['controls']),'unresolved',len(result['unresolved']))
    except (OSError,ValueError,KeyError,struct.error)as e:sys.exit(str(e))

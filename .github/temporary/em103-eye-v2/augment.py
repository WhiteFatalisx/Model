import copy,hashlib,json,struct,sys,re
from pathlib import Path
PINS={
 'em103_00':('f43ec6e4fa5dcad2e09b6d428f637a7214de59b9355c7562fc8078c135d34162',107152844,'Nergigante_All_Actions_EyeReflection.glb'),
 'em103_05':('2d4393eb68d6adaff69f7ed1d1f37c6cf1a961e7ab1880a8d98ea48ccd7d9007',144095512,'RuinerNergigante_All_Actions_EyeReflection.glb')}
MAPS={
 'sphere':('eye_sphere_BM.png','31ede2b34d6af66917581daa0cdb0a935ac3bea6bde1097413108ee351ca0c4c',128,128,'005792bf6e99876589be5117db75493ad7a9bd04925d0119189faa5ec2f47926'),
 'environment':('fake_env_BM.png','b719d229a272b3d504702797ade75c666412beda7f5135e382c61e0325a9363b',256,256,'43b85f151a8ecff6731db2ce74c0b04a4a67af8177e9533d26b5d85cf5fdf437')}
RECEIVER='LOD_0_Group_0_Sub_0__Ch_FakeEye_Mt__eye'
MAT='Ch_FakeEye_Mt__eye'
def sha(b):return hashlib.sha256(b).hexdigest()
def parse(p):
 data=p.read_bytes()
 magic,ver,length,jlen,jmagic=struct.unpack_from('<5I',data)
 assert magic==0x46546c67 and ver==2 and length==len(data) and jmagic==0x4e4f534a
 doc=json.loads(data[20:20+jlen])
 bsize,bmagic=struct.unpack_from('<II',data,20+jlen)
 assert bmagic==0x004e4942 and len(data)==28+jlen+bsize
 return doc,data[28+jlen:]
def pack(doc,binary):
 raw=json.dumps(doc,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
 raw+=b' '*((-len(raw))%4)
 binary+=b'\0'*((-len(binary))%4)
 return struct.pack('<5I',0x46546c67,2,len(raw)+len(binary)+28,len(raw),0x4e4f534a)+raw+struct.pack('<II',len(binary),0x004e4942)+binary
def augment(src,out,assets,id):
 pin,size,filename=PINS[id]
 # Exact provenance from the already validated original MRL3 export.
 # Never manually transcribe or pad the packed native parameters.
 readme=(assets/'README.md').read_text()
 params=re.findall(r'parameter bytes \(same(?: for both)?\): ([0-9a-f]+)',readme)
 assert len(params)==2 and all(len(bytes.fromhex(x))==144 for x in params)
 eye_parameters,sphere_parameters=params
 assert src.stat().st_size==size and sha(src.read_bytes())==pin
 orig,oldbin=parse(src);doc=copy.deepcopy(orig);bin=bytearray(oldbin)
 assert len(doc['buffers'])==1 and not doc['buffers'][0].get('uri')
 assert doc['buffers'][0]['byteLength']<=len(oldbin)
 assert 'valstraxEyeReflection' not in doc.get('extras',{})
 node=next(x for x in doc['nodes'] if x.get('name')==RECEIVER)
 assert sum(x.get('name')==RECEIVER for x in doc['nodes'])==1 and 'skin' in node
 mesh=doc['meshes'][node['mesh']];assert len(mesh['primitives'])==1
 prim=mesh['primitives'][0];material=doc['materials'][prim['material']]
 assert material.get('name')==MAT and material.get('alphaMode','OPAQUE')=='OPAQUE'
 assert prim['attributes'].get('TEXCOORD_0') is not None and doc['accessors'][prim['attributes']['POSITION']]['count']==258 and doc['accessors'][prim['indices']]['count']==1440
 pbr=material['pbrMetallicRoughness'];assert 'baseColorTexture' in pbr and 'metallicRoughnessTexture' in pbr and 'normalTexture' in material and 'emissiveTexture' in material
 image_refs={}
 for k,(name,digest,w,h,texsha) in MAPS.items():
  data=(assets/name).read_bytes();assert sha(data)==digest and data[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack_from('>II',data,16)==(w,h)
  while len(bin)%4:bin.append(0)
  view=len(doc['bufferViews']);doc['bufferViews'].append({'buffer':0,'byteOffset':len(bin),'byteLength':len(data)})
  idx=len(doc['images']);doc['images'].append({'name':'Valstrax_SourceEye_'+k,'mimeType':'image/png','bufferView':view})
  bin.extend(data)
  image_refs[k]={'image':idx,'sha256':digest,'width':w,'height':h,'sourceTexSha':texsha}
 while len(bin)%4:bin.append(0)
 doc['buffers'][0]['byteLength']=len(bin)
 doc.setdefault('extras',{})['valstraxEyeReflection']={'schema':1,'effects':[{'shader':'mhwSphereReflectionV1','node':RECEIVER,'primitive':0,'material':MAT,'vertices':258,'indices':1440,'strength':1.0,**image_refs,'source':{'eyeShader':'42365996','sphereShader':'e7752012','eyeParameters':eye_parameters,'sphereParameters':sphere_parameters,'originalAssetSha':pin}}]}
 out.mkdir(exist_ok=True)
 target=out/filename
 target.write_bytes(pack(doc,bytes(bin)))
 new,newbin=parse(target)
 assert newbin[:len(oldbin)]==oldbin
 verified=copy.deepcopy(new)
 verified['extras'].pop('valstraxEyeReflection')
 if 'extras' not in orig and not verified['extras']:del verified['extras']
 verified['bufferViews']=verified['bufferViews'][:len(orig['bufferViews'])]
 verified['images']=verified['images'][:len(orig['images'])]
 verified['buffers'][0]['byteLength']=orig['buffers'][0]['byteLength']
 assert verified==orig
 return {'id':id,'oldSha':pin,'oldSize':size,'file':filename,'sha':sha(target.read_bytes()),'size':target.stat().st_size,'originalBinSha':sha(oldbin),'originalBinBytes':len(oldbin),'animations':len(orig.get('animations',[])),'nodes':len(orig['nodes']),'skins':len(orig['skins']),'metadata':new['extras']['valstraxEyeReflection']}
if __name__=='__main__':
 directory=Path(sys.argv[1]);out=Path(sys.argv[2]);assets=Path(sys.argv[3])
 manifest=[augment(directory/(id+'.glb'),out,assets,id) for id in PINS]
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
 print(json.dumps([{k:v for k,v in m.items() if k!='metadata'} for m in manifest],indent=2))

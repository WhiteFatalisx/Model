"""Offline preflight for the fixed FurCoverageV1 renderer; no shader inputs."""
import hashlib, json, math, mmap, re, struct
PREFIX="valstrax.furCoverage.v1."
def need(ok,msg):
    if not ok: raise ValueError("furCoverage: "+msg)
def keys(o,*allowed):need(isinstance(o,dict) and set(o)<=set(allowed),"unsupported material fields")
def number(o,key,lo,hi):
    if key in o:need(type(o[key]) in (int,float) and math.isfinite(o[key]) and lo<=o[key]<=hi,key)
def vec(o,key,n):
    if key in o:need(isinstance(o[key],list) and len(o[key])==n and all(type(x) in (int,float) and math.isfinite(x) and 0<=x<=1 for x in o[key]),key)
def at(j,k,i):
    need(type(i) is int and 0<=i<len(j[k]), k+" index")
    return j[k][i]
def tex(j,ref,role,b,start,sz):
    if role=="normal":keys(ref,"index","texCoord","scale");number(ref,"scale",0,8)
    elif role=="ao":keys(ref,"index","texCoord","strength");number(ref,"strength",0,1)
    else:keys(ref,"index","texCoord")
    uv=ref.get("texCoord",0);need(type(uv) is int and uv in (0,1),"UV")
    t=at(j,"textures",ref["index"]);keys(t,"source","sampler","name","extras")
    image=at(j,"images",t["source"]);keys(image,"bufferView","mimeType","name","extras")
    v=at(j,"bufferViews",image["bufferView"]);off=v.get("byteOffset",0);n=v["byteLength"]
    need(v["buffer"]==0 and 0<=off and 0<n<=64*1024*1024 and off+n<=sz,"embedded image bounds")
    mime=image["mimeType"];need(mime=="image/png" or (role!="base" and mime=="image/jpeg"),"image MIME")
    if role=="base":
        a=b[start+off:start+off+33]
        need(a[:8]==b"\x89PNG\r\n\x1a\n" and a[12:16]==b"IHDR" and a[25]==6,"RGBA coverage PNG")
        w,h=struct.unpack_from(">II",a,16);need(0<w<=4096 and 0<h<=4096,"coverage atlas size")
    return uv
def validate_fur_coverage(row,model_path=None):
    if "furCoverage" not in row:return
    p=row["furCoverage"];need(isinstance(p,dict) and set(p)=={"schema","baseSha","materials"} and type(p["schema"]) is int and p["schema"]==1,"profile schema")
    need(p["baseSha"]==row["sha"] and re.fullmatch("[0-9a-f]{64}",p["baseSha"]),"base SHA")
    n=p["materials"];need(isinstance(n,list) and 0<len(n)<=8 and all(isinstance(x,str) and re.fullmatch(r"valstrax\.furCoverage\.v1\.[A-Za-z0-9_]{1,80}",x) for x in n) and len(set(n))==len(n),"material set")
    if model_path is None:return
    with model_path.open("rb") as file:
        need(hashlib.file_digest(file,"sha256").hexdigest()==p["baseSha"],"actual GLB SHA")
        with mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ) as b:
            magic,version,total,lenj,t=struct.unpack_from("<IIIII",b)
            need((magic,version,total,t)==(0x46546c67,2,len(b),0x4e4f534a) and 0<lenj<=32*1024*1024,"GLB header")
            j=json.loads(b[20:20+lenj]);length,typ=struct.unpack_from("<II",b,20+lenj);start=28+lenj
            need(typ==0x004e4942 and length==len(b)-start and not j.get("extensionsRequired"),"GLB compatible")
            found={}; mats=j["materials"]
            for i,m in enumerate(mats):
                name=m.get("name","")
                if not name.startswith(PREFIX):continue
                need(name in n and name not in found.values(),"marked material identity")
                found[i]=name
                keys(m,"name","extras","doubleSided","alphaMode","alphaCutoff","pbrMetallicRoughness","normalTexture","occlusionTexture","emissiveTexture","emissiveFactor")
                need(m["extras"]=={"valstraxFurCoverage":1} and m["alphaMode"]=="MASK" and m["alphaCutoff"]==.5,"MASK marker")
                need(type(m.get("doubleSided",False)) is bool,"doubleSided")
                pbr=m["pbrMetallicRoughness"];keys(pbr,"baseColorTexture","metallicRoughnessTexture","baseColorFactor","metallicFactor","roughnessFactor")
                need(tex(j,pbr["baseColorTexture"],"base",b,start,length)==1,"base UV1")
                tex(j,pbr["metallicRoughnessTexture"],"mr",b,start,length)
                need(tex(j,m["normalTexture"],"normal",b,start,length)==0,"normal UV0")
                if "occlusionTexture" in m:tex(j,m["occlusionTexture"],"ao",b,start,length)
                if "emissiveTexture" in m:tex(j,m["emissiveTexture"],"emissive",b,start,length)
                vec(pbr,"baseColorFactor",4);vec(m,"emissiveFactor",3);number(pbr,"metallicFactor",0,1);number(pbr,"roughnessFactor",0,1)
            need(set(found.values())==set(n),"all exact material markers")
            used=set()
            for mesh in j["meshes"]:
                for prim in mesh["primitives"]:
                    if prim.get("material") not in found:continue
                    attrs=prim["attributes"];need({"POSITION","NORMAL","TEXCOORD_0","TEXCOORD_1","COLOR_0"}<=attrs.keys() and not {"COLOR_1","JOINTS_1","WEIGHTS_1"}&attrs.keys() and not prim.get("extensions") and prim.get("mode",4)==4,"primitive attributes")
                    used.add(prim["material"])
            need(used==set(found),"all material markers used")

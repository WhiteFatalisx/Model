"""Offline validation of source-authored SHA-bound eye visibility profiles."""
import json, math, mmap, re, struct

def require(ok, message):
    if not ok: raise ValueError(message)

def names(value, minimum=0):
    require(isinstance(value,list) and minimum<=len(value)<=16 and all(isinstance(v,str) and 0<len(v)<=119 and v.strip() and not any(ord(c)<32 or 127<=ord(c)<=159 for c in v) for v in value),"eye nodes")
    require(len(set(value))==len(value),"duplicate eye nodes")
    return set(value)

def number(v, maximum):
    return type(v) in (int,float) and math.isfinite(v) and 0<=v<=maximum

def durations(path, clips):
    result={}
    with path.open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as b:
        magic,version,total,n,t=struct.unpack_from("<IIIII",b)
        require((magic,version,total,t)==(0x46546c67,2,len(b),0x4e4f534a) and n<=192*1024*1024,"eye GLB header")
        graph=json.loads(b[20:20+n]);bin_size,bin_type=struct.unpack_from("<II",b,20+n);start=28+n
        require(bin_type==0x004e4942 and bin_size==len(b)-start,"eye GLB BIN")
        cache={}
        def final_time(index):
            if index in cache:return cache[index]
            ac=graph["accessors"][index];view=graph["bufferViews"][ac["bufferView"]]
            off=ac.get("byteOffset",0);vo=view.get("byteOffset",0);stride=view.get("byteStride",4);count=ac["count"]
            require(ac.get("componentType")==5126 and ac.get("type")=="SCALAR" and not ac.get("sparse") and not ac.get("normalized") and not ac.get("extensions") and not view.get("extensions") and view["buffer"]==0,"eye animation time format")
            require(type(count) is int and 1<=count<=1000000 and 0<=off and 0<=vo and 4<=stride<=252 and stride%4==0 and off+(count-1)*stride+4<=view["byteLength"] and vo+view["byteLength"]<=bin_size,"eye animation time bounds")
            previous=-1.0
            for i in range(count):
                v=struct.unpack_from("<f",b,start+vo+off+i*stride)[0]
                require(math.isfinite(v) and v>=0 and (i==0 or v>previous),"eye animation key times");previous=v
            cache[index]=previous;return previous
        for anim in graph.get("animations",[]):
            name=anim.get("name")
            if name not in clips:continue
            require(name not in result and anim.get("samplers"),"eye animation unique name and samplers")
            result[name]=max(final_time(s["input"]) for s in anim["samplers"])
        return result

def validate_eye_visibility(row,path=None,renderables=None):
    if "eyeVisibility" not in row:return
    p=row["eyeVisibility"];expected={"baseSha","openNodes","closedNodes","sourceFps","clips"}
    require(isinstance(p,dict) and set(p) in (expected,expected|{"blinkPattern"}) and p["baseSha"]==row["sha"] and re.fullmatch("[a-f0-9]{64}",p["baseSha"]),"eye base SHA/schema")
    require(not {"bodyProfiles","bodyConfiguration"} & row.keys(),"eye profile fixed body required")
    opened,closed=names(p["openNodes"]),names(p["closedNodes"],1)
    defaults=set(row.get("hiddenNodes",[]));reserved=set()
    for mod in row.get("mods",[]):
        reserved.update(mod.get("hideNodes",[]));reserved.update(mod.get("showNodes",[]))
    for attachment in row.get("attachedSkins",{}).get("sets",[]):
        reserved.update(attachment.get("hideNodes",[]))
    require(closed<=defaults and not opened&defaults and not opened&closed and not (opened|closed)&reserved,"eye node ownership")
    fps=p["sourceFps"];clips=p["clips"]
    require(type(fps) is int and 1<=fps<=240 and isinstance(clips,dict) and 1<=len(clips)<=128,"eye source FPS/clips")
    for name,ranges in clips.items():
        require(isinstance(name,str) and 0<len(name)<=180 and not any(ord(c)<32 or 127<=ord(c)<=159 for c in name) and isinstance(ranges,list) and 1<=len(ranges)<=128,"eye clip name/ranges")
        for pair in ranges:require(isinstance(pair,list) and len(pair)==2 and all(number(v,240000) for v in pair) and pair[0]<=pair[1],"eye frame interval")
    if "blinkPattern" in p:
        blink=p["blinkPattern"]
        require(isinstance(blink,dict) and type(blink.get("index")) is int and all(type(blink.get(k)) in (int,float) for k in ("closeMin","closeMax","openMin","openMax")) and blink in ({"index":0,"closeMin":0.1,"closeMax":0.2,"openMin":1,"openMax":3},{"index":1,"closeMin":0.05,"closeMax":0.1,"openMin":25,"openMax":30}),"unverified blink timing")
    if path is not None:
        require((opened|closed)<=set(renderables),"eye renderable not found")
        byclip=durations(path,clips)
        require(set(byclip)==set(clips),"eye clip not found")
        for name,ranges in clips.items():require(all(end<=byclip[name]*fps+0.02 for _,end in ranges),"eye interval exceeds actual motion")

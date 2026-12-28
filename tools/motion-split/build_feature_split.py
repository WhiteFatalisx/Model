#!/usr/bin/env python3
"""Build a version-2 catalog quick model with explicitly SHA-pinned fixed-body features."""
import argparse, copy, json, math, mmap, os, re, shutil, struct, tempfile
from pathlib import Path
from split_glb import build, sha, compact_json, glb_read
from pack_remote_groups import run, hashfile

UNSUPPORTED = {"mods","appearance","attachments","attachedSkins","bodyProfiles",
               "bodyAttachments","bodyConfiguration","nativePhysics","sourceEffect",
               "sourceEffectPack","godotSkin8","skin8","inlineDisplacement",
               "previewScale","furCoverage","motionUpgrade"}

def need(ok, message):
    if not ok:
        raise ValueError(message)

def bind(row, graph, clips, quick_sha):
    """Exact node ownership and source timeline validation, no guessed events."""
    result = {}
    names = {}
    for node in graph["nodes"]:
        if "mesh" in node:
            names[node.get("name","")] = names.get(node.get("name",""),0)+1
    hidden = set(row.get("hiddenNodes",[]))
    reserved = set(hidden)
    if "eyeVisibility" in row:
        eye=copy.deepcopy(row["eyeVisibility"])
        need(eye["baseSha"]==row["sha"],"eye source pin")
        op=eye["openNodes"]; cl=eye["closedNodes"]
        need(isinstance(op,list) and isinstance(cl,list) and cl and len(op)<=16 and len(cl)<=16,"eye nodes")
        need(len(set(op+cl))==len(op+cl) and set(cl)<=hidden and not set(op)&hidden,"eye ownership")
        need(all(names.get(n)==1 for n in op+cl),"eye renderable missing/ambiguous")
        fps=eye["sourceFps"]; need(type(fps) is int and 1<=fps<=240,"eye source FPS")
        counts={}; durations={}
        for c in clips:
            n=c["name"];counts[n]=counts.get(n,0)+1;durations[n]=c["length"]
        need(isinstance(eye["clips"],dict) and 0<len(eye["clips"])<=128,"eye timeline")
        for name, ranges in eye["clips"].items():
            need(counts.get(name)==1 and 0<len(ranges)<=128,"eye clip missing or ambiguous")
            for r in ranges:
                need(isinstance(r,list) and len(r)==2 and all(type(x) in (int,float) and math.isfinite(x) for x in r)
                     and 0<=r[0]<=r[1]<=min(240000,durations[name]*fps+0.02),"eye time out of bounds")
        reserved.update(op+cl);eye["baseSha"]=quick_sha;result["eyeVisibility"]=eye
    if "visibilityModes" in row:
        modes=copy.deepcopy(row["visibilityModes"]);ids=set()
        need(isinstance(modes,list) and len(modes)<=16,"visibility count")
        for m in modes:
            need(m["baseSha"]==row["sha"] and m["id"] not in ids and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}",m["id"]),"visibility identity")
            hide=m["hideNodes"]
            need(isinstance(hide,list) and 0<len(hide)<=128 and len(set(hide))==len(hide)
                 and not reserved.intersection(hide) and all(names.get(x)==1 for x in hide)
                 and set(names)-set(hide),"visibility target conflict")
            ids.add(m["id"]);reserved.update(hide);m["baseSha"]=quick_sha
        result["visibilityModes"]=modes
    return result

def ref(path, asset, tag, default):
    return dict(schema=1, assetSha=asset, releaseTag=tag,file=path.name,size=path.stat().st_size,sha=hashfile(path),defaultEnabled=default)

def audit_physics(config, graph, local, clips):
    """Classify exactly decoded VSM tracks. Runtime independently checks the active clip."""
    need(config.get("schema")==1 and config.get("bodyId")=="body_0000" and
         config.get("mode")=="source-parameter-reconstruction-v1" and config.get("colliders")==[],"physics profile")
    need(type(config.get("allowAnimatedSourceReference",False)) is bool and type(config.get("allowConstantAuthored",False)) is bool,"physics switches")
    names={}
    parent={}
    for i,node in enumerate(graph["nodes"]):
        names.setdefault(node.get("name",""),[]).append(i)
        for child in node.get("children",[]):parent[child]=i
    chain_ids=[]; seen=set()
    def unique(n):
        need(len(names.get(n,[]))==1,"physics joint missing/ambiguous: "+n)
        return names[n][0]
    need(1<=len(config["chains"])<=32,"physics chain count")
    for c in config["chains"]:
        ids=[unique(n) for n in c["joints"]]
        need(2<=len(ids)<=16 and len(set(ids))==len(ids) and not seen.intersection(ids),"physics chain identity")
        need(parent.get(ids[0])==unique(c["anchorParent"]) and all(parent.get(b)==a for a,b in zip(ids,ids[1:])),"physics chain hierarchy")
        seen.update(ids);chain_ids.append(set(ids))
    stats=[dict(root=c["joints"][0],compatible=0,suspended=0) for c in config["chains"]]
    for i,clip in enumerate(clips):
        payload=(local/"motions"/clip["file"]).read_bytes()
        magic, rows=struct.unpack_from("<4sI",payload)
        need(magic==b"VSM1" and rows==clip["tracks"]*10,"VSM descriptor")
        incompatible=set()
        for node,kind,interp,to,count,tstride,tspan,vo,vstride,vspan in struct.iter_unpack("<10i",payload[8:8+rows*4]):
            if node not in seen:continue
            accept=config.get("allowAnimatedSourceReference",False) and kind==2
            if not accept and (config.get("allowConstantAuthored",False) or config.get("allowAnimatedSourceReference",False)) and kind in (1,2,3):
                width=4 if kind==2 else 3
                first=struct.unpack_from("<"+"f"*width,payload,vo)
                accept=all(all(math.isclose(a,b,rel_tol=1e-5,abs_tol=1e-5) for a,b in zip(first,struct.unpack_from("<"+"f"*width,payload,vo+k*vstride))) for k in range(1,count))
            if not accept:incompatible.add(node)
        for members,stat in zip(chain_ids,stats):
            stat["suspended" if members&incompatible else "compatible"]+=1
    need(any(c["compatible"] for c in stats),"no compatible source physics chain/action pair")
    return stats

def convert(source,row_path,output,stem,tag,physics=None,default_enabled=True):
    need(not output.exists(),"output must not exist")
    need(re.fullmatch(r"[A-Za-z0-9_-]{1,75}",stem) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}",tag),"release names")
    row=json.loads(row_path.read_text(encoding="utf-8"))
    unsupported={k for k in UNSUPPORTED if k in row and (k!="mods" or row[k])}
    need(not unsupported,"feature needs explicit adapter: "+", ".join(sorted(unsupported)))
    need(source.stat().st_size==row["size"] and hashfile(source)==row["sha"],"source SHA/size")
    need(("physics" not in row) or physics is not None,"pinned original physics file required")
    output.parent.mkdir(parents=True,exist_ok=True)
    tmp=Path(tempfile.mkdtemp(prefix=".feature-split-",dir=output.parent))
    try:
        local=tmp/"local";local.mkdir()
        with source.open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
            doc,start,size=glb_read(mm)
            graph=copy.deepcopy({k:v for k,v in doc.items() if k!="animations"})
            local_index=build(mm,doc,start,size,local)
        remote=tmp/"remote";run(local,remote,stem,row.get("defaultAnimation") or None)
        release=json.loads((remote/"release.json").read_text())
        need(release["size"]<row["size"],"quick model is not smaller than full source")
        split={k:release[k] for k in ("file","size","sha")}
        split.update(version=2,baseSha=row["sha"],releaseTag=tag)
        split.update(bind(row,graph,local_index["clips"],release["sha"]))
        if physics is not None:
            config=json.loads(physics.read_text(encoding="utf-8"))
            need(config.get("assetSha")==row["sha"] and "splitSourceSha" not in config,"physics source pin")
            audit=audit_physics(config,graph,local,local_index["clips"])
            original=remote/(stem+"-source-physics.json")
            if "physics" in row:
                old=row["physics"]
                need(physics.stat().st_size==old["size"] and hashfile(physics)==old["sha"] and old["assetSha"]==row["sha"],"physics reference mismatch")
                # Reference the original published file; include it unchanged for local acceptance.
                original=remote/old["file"];default_enabled=old["defaultEnabled"]
            need(not original.exists(),"physics filename collision")
            shutil.copyfile(physics,original)
            if "physics" not in row:split["sourcePhysics"]=ref(original,row["sha"],tag,default_enabled)
            active=remote/(stem+"-physics.json")
            config["assetSha"]=release["sha"];config["splitSourceSha"]=row["sha"]
            active.write_bytes(compact_json(config));need(active.stat().st_size<=65536,"physics config size")
            split["physics"]=ref(active,release["sha"],tag,default_enabled)
            (remote/"physics-audit.json").write_bytes(compact_json(dict(clips=len(local_index["clips"]),chains=audit)))
        (remote/"motionSplit.json").write_bytes(compact_json(split))
        row["motionSplit"]=split
        (remote/"entry.json").write_bytes(compact_json(row))
        os.rename(remote,output)
        return split
    finally:
        shutil.rmtree(tmp)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path);p.add_argument("row",type=Path);p.add_argument("output",type=Path)
    p.add_argument("stem");p.add_argument("release_tag");p.add_argument("--source-physics",type=Path)
    p.add_argument("--physics-off",action="store_true")
    a=p.parse_args()
    print(json.dumps(convert(a.source,a.row,a.output,a.stem,a.release_tag,a.source_physics,not a.physics_off),ensure_ascii=False))

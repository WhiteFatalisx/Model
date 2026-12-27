#!/usr/bin/env python3
"""Reject mistaken source/GLB identities before publishing; read-only.
Run alongside the existing mobile validator; this guard cannot prove native timing.
"""
import argparse, hashlib, json, pathlib, re, struct, sys

def require(value, message):
    if not value:
        raise ValueError(message)

def source_select(root, relative, identity, game):
    root = pathlib.Path(root).resolve(strict=True)
    require(root.is_dir(), "source root must be a directory")
    require(re.fullmatch(r"em[0-9]{3,4}_[0-9]{2,4}", identity), "explicit model identity required")
    rel = pathlib.PurePosixPath(relative.replace("\\", "/"))
    require(not rel.is_absolute() and ":" not in str(rel) and ".." not in rel.parts, "explicit relative source path only")
    full = root.joinpath(*rel.parts)
    require(full.resolve(strict=True).is_relative_to(root), "source escapes selected root")
    for q in (full, *full.parents):
        if q == root: break
        require(not q.is_symlink(), "source symlinks not accepted")
    require(full.is_file(), "source file required")
    lower = full.name.lower()
    require(not any(x in lower for x in ("_tail", "_tr00", "_trace", "_damage")) and not any(x.lower()=="trace" for x in rel.parts), "not a primary mesh: trace/tail/damage")
    expected_em, variant = identity.split("_",1)
    if game == "world":
        require(lower == identity+".mod3", "exact World primary MOD3 basename required")
        require(tuple(x.lower() for x in rel.parts[-4:-1]) == (expected_em,variant,"mod"), "expected World source hierarchy EM/variant/mod")
    elif game == "rise":
        require(re.fullmatch(re.escape(identity)+r"\.mesh\.\d+", lower), "exact Rise primary mesh basename required")
        require(tuple(x.lower() for x in rel.parts[-4:-1]) == (expected_em,variant,"mod"), "expected Rise source hierarchy EM/variant/mod")
    else:
        require(re.fullmatch(r"[a-z0-9_]+\.mesh\.\d+",lower), "explicit verified Wilds mesh source required")
    with full.open("rb") as f: h=hashlib.file_digest(f,"sha256").hexdigest()
    out={"identity":identity,"game":game,"sourceRelative":rel.as_posix(),"sourceSha":h,"sourceBytes":full.stat().st_size}
    if game=="world":
        with full.open("rb") as f:
            header=f.read(120)
            require(header[:4]==b"MOD\0","invalid MOD3 signature")
            version,bones,parts,mats=struct.unpack_from("<HHHH",header,4)
            require(version==237 and 0<bones<=512 and 0<parts<=2048 and 0<mats<=2048,"invalid World primary rig")
            materialOffset,=struct.unpack_from("<Q",header,64)
            require(0<=materialOffset<=full.stat().st_size-mats*128,"MOD3 material table bounds")
            f.seek(materialOffset)
            materials=[f.read(128).split(b"\0",1)[0].decode("utf-8","replace") for _ in range(mats)]
        out.update(sourceJointCount=bones,sourcePartCount=parts,sourceMaterials=materials)
    return out

def verify_doc(g, source, expected_joints=None, allowed_shared=()):
    failures=[]; warnings=[]
    ident=source["identity"];em=ident.split("_")[0]
    expected=source.get("sourceJointCount",expected_joints)
    if expected is None:failures.append("source rig count must be independently supplied for this format")
    nodes=g.get("nodes",[]);skins=g.get("skins",[]);meshes=g.get("meshes",[]);materials=g.get("materials",[])
    if not skins or any(not s.get("joints") for s in skins):failures.append("missing/zero-joint skin (trace or incompatible export)")
    joint_union={j for skin in skins for j in skin.get("joints",[]) if type(j) is int}
    if expected is not None and len(joint_union)!=expected:
        failures.append(f"skin joint count does not match verified source ({expected})")
    for x in skins:
        j=x.get("joints",[])
        if len(j)>256 or any(type(i)!=int or not 0<=i<len(nodes) for i in j)or len(set(j))!=len(j):failures.append("invalid skin joint indices")
    names=[m.get("name","")for m in materials]
    if names and all("trace" in str(n).lower() for n in names):failures.append("trace-only materials are not a monster body")
    src_names=source.get("sourceMaterials")
    if src_names is not None:
        primary=[n for n in src_names if re.search(r"ch_"+em+r"[_a-z0-9]*",n.lower()) and "damage" not in n.lower()]
        if primary and not any(any(p.casefold()==str(n).casefold() or str(n).casefold().startswith(p.casefold()+".") for p in primary)for n in names):
            failures.append("no verified primary body material in GLB")
    if not meshes or not any("mesh" in n and "skin" in n for n in nodes):failures.append("no skinned mesh nodes")
    skinned_meshes={n["mesh"] for n in nodes if "mesh" in n and "skin" in n}
    for i,m in enumerate(meshes):
        for q in m.get("primitives",[]):
            attrs=q.get("attributes",{})
            forbidden={key for key in attrs if key=="COLOR_1" or (re.fullmatch(r"(?:JOINTS|WEIGHTS)_[0-9]+",key) and key not in {"JOINTS_0","WEIGHTS_0","JOINTS_1","WEIGHTS_1"})}
            if forbidden:failures.append("unsupported Godot submission attributes: "+",".join(sorted(forbidden)))
            if ("JOINTS_1" in attrs)!=("WEIGHTS_1" in attrs):failures.append("incomplete second skin influence set")
            if i in skinned_meshes and not {"POSITION","JOINTS_0","WEIGHTS_0"}.issubset(attrs):failures.append("missing skinned primitive attributes")
    allowed={em,*allowed_shared}; motion_ids=set()
    for a in g.get("animations",[]):
        e=a.get("extras",{}) or {}
        labels=[str(a.get("name","")),str(e.get("sourceBank","")),str(e.get("sourceMotionName","")),str(e.get("source",""))]
        for label in labels:
            for m in re.finditer(r"(?i)\bem[0-9]{3,4}\b|(?i:em[0-9]{3,4})(?=_)",label):
                motion_ids.add(m.group(0).lower())
    if motion_ids-allowed:failures.append("foreign motion source IDs: "+",".join(sorted(motion_ids-allowed)))
    if g.get("animations") and not motion_ids:warnings.append("no source model identity in animation names/extras; reconcile before publishing")
    if any((n.get("extras",{})or{}).get("visibleCondition",0) in (90,200,203,204,205,206,207) for n in nodes):
        warnings.append("part conditions exist: verify default visibility and source-specific semantics; do not assume native blink")
    if any((a.get("extras",{})or{}).get("legacyPhysics") for a in g.get("animations",[])):
        warnings.append("preview physics baked clip present; not a native authored action")
    if not g.get("animations"):warnings.append("geometry-only output; do not label full actions")
    return dict(status="PASS_PRIMARY_IDENTITY" if not failures else "REJECT",expectedSkinJoints=expected,actualSkinJoints=[len(s.get("joints",[]))for s in skins],materialNames=names,meshCount=len(meshes),animationCount=len(g.get("animations",[])),motionIds=sorted(motion_ids),failures=list(dict.fromkeys(failures)),warnings=warnings,scope="Identity preflight only; run existing mobile validator and per-action/native parameter reconciliation")

def glb(path):
    p=pathlib.Path(path)
    with p.open("rb")as f:
        h=hashlib.file_digest(f,"sha256").hexdigest();f.seek(0)
        magic,version,total=struct.unpack("<III",f.read(12));require(magic==0x46546c67 and version==2 and total==p.stat().st_size,"invalid GLB header")
        n,t=struct.unpack("<II",f.read(8));require(t==0x4e4f534a and 0<n<=256*1024*1024 and n%4==0,"invalid JSON chunk")
        doc=json.loads(f.read(n))
        bn,bt=struct.unpack("<II",f.read(8));require(bt==0x004e4942 and 28+n+bn==total,"invalid GLB BIN span")
    return doc,h,total

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",required=True)
    p.add_argument("--main",required=True)
    p.add_argument("--identity",required=True)
    p.add_argument("--game",choices=["world","rise","wilds"],required=True)
    p.add_argument("--glb")
    p.add_argument("--expected-skin-joints",type=int)
    p.add_argument("--allow-shared-motion",action="append",default=[])
    a=p.parse_args()
    try:
        src=source_select(a.root,a.main,a.identity,a.game)
        if a.glb:
            doc,digest,size=glb(a.glb)
            report=verify_doc(doc,src,a.expected_skin_joints,a.allow_shared_motion)
            report.update(glbSha256=digest,glbBytes=size,source=src)
            print(json.dumps(report,ensure_ascii=True,indent=2))
            sys.exit(0 if report["status"]=="PASS_PRIMARY_IDENTITY"else 1)
        print(json.dumps(src,ensure_ascii=True,indent=2))
    except (OSError,ValueError,struct.error)as ex:sys.exit(str(ex))


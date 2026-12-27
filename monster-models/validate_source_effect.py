"""Validate SHA-pinned Godot source-effect descriptors and optional local bundles."""
import hashlib
import json
import math
import re
import zipfile
from pathlib import Path

MIB = 1024 * 1024
SHA = r"[a-f0-9]{64}"
TAG = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}"

def require(ok, message):
    if not ok:
        raise ValueError("sourceEffect: " + message)

def integer(x, lo, hi):
    return type(x) is int and lo <= x <= hi

def match(x, pattern):
    return isinstance(x, str) and re.fullmatch(pattern, x) is not None

def pin(row, extension, cap):
    require(isinstance(row,dict) and set(row)=={"file","size","sha","releaseTag"}, "asset pin fields")
    require(match(row["file"],rf"[A-Za-z0-9_-]{{1,100}}\.{extension}") and integer(row["size"],1,cap)
            and match(row["sha"],SHA) and match(row["releaseTag"],TAG), "asset pin")
    return row

def entry(row):
    require(isinstance(row,dict) and set(row)=={"path","size","sha"}, "member pin fields")
    path=row["path"]
    require(match(path,r"[A-Za-z0-9_-]+[A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-]+[A-Za-z0-9_.-]*)*")
            and len(path)<=220 and ".." not in path and integer(row["size"],1,32*MIB)
            and match(row["sha"],SHA), "member pin")
    return row

def exact(root, item):
    p=Path(root)/item["file"]
    require(p.is_file() and p.resolve().parent==Path(root).resolve()
            and p.stat().st_size==item["size"], "asset missing or length")
    with p.open("rb") as f:
        require(hashlib.file_digest(f,"sha256").hexdigest()==item["sha"], "asset SHA")
    return p

def unique_keys(pairs):
    result={}
    for k,v in pairs:
        require(k not in result,"duplicate JSON key")
        result[k]=v
    return result

def validate_source_effect(row, root=None):
    if "sourceEffect" not in row:
        return
    cfg=row["sourceEffect"]
    require(isinstance(cfg,dict) and set(cfg)=={"schema","baseSha","index","previewEnergyScale"}
            and type(cfg["schema"]) is int and cfg["schema"]==1 and cfg["baseSha"]==row["sha"], "schema/base SHA")
    scale=cfg["previewEnergyScale"]
    require(type(scale) in (int,float) and math.isfinite(scale) and 0<scale<=.1,"previewEnergyScale")
    index_pin=pin(cfg["index"],"json",512*1024)
    if root is None:
        return
    index=json.loads(exact(root,index_pin).read_text(encoding="utf-8"),object_pairs_hook=unique_keys)
    require(isinstance(index,dict) and set(index)=={"schema","manifest","packs"}
            and type(index["schema"]) is int and index["schema"]==1,"index schema")
    manifest=entry(index["manifest"])
    require(manifest["path"]=="source_state.json" and manifest["size"]<=16*MIB,"manifest")
    packs=index["packs"]
    require(isinstance(packs,list) and 1<=len(packs)<=8,"pack count")
    names=set();asset_shas=set();total=0;download=0;found=False
    for record in packs:
        require(isinstance(record,dict) and set(record)=={"asset","entries"},"pack fields")
        ap=pin(record["asset"],"zip",100*MIB)
        require(ap["sha"] not in asset_shas,"duplicate pack")
        asset_shas.add(ap["sha"]);download+=ap["size"]
        require(download<=256*MIB,"download budget")
        items=record["entries"]
        require(isinstance(items,list) and items,"empty pack")
        expected={}
        for raw in items:
            e=entry(raw)
            require(e["path"].lower() not in names,"duplicate member")
            names.add(e["path"].lower());expected[e["path"]]=e;total+=e["size"]
            require(total<=256*MIB and len(names)<=256,"expanded budget")
            found=found or e==manifest
        with zipfile.ZipFile(exact(root,ap)) as z:
            seen=set()
            for info in z.infolist():
                require(not info.is_dir() and info.filename in expected and info.filename not in seen,
                        "unexpected/duplicate ZIP member")
                seen.add(info.filename);e=expected[info.filename]
                require(info.file_size==e["size"],"member size")
                with z.open(info) as f:
                    require(hashlib.file_digest(f,"sha256").hexdigest()==e["sha"],"member SHA")
            require(seen==set(expected),"missing ZIP member")
    require(found,"manifest absent")

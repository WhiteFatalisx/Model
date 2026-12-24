#!/usr/bin/env python3
"""Author/manager offline guard: python validate_editions.py catalog.json editions.json"""
import json,re,pathlib,sys
MODEL_ID=re.compile(r'(?:em[0-9]{3,5}_[a-z0-9]{1,20}|ch[0-9]{2,5}(?:_[a-z0-9]{1,20}){0,2})')
EDITIONS=set("world rise wilds mh1 portable mh2 p2 p2g tri p3 mh3u mh4 mh4u gen genultimate frontier online".split())
def strict_load(path):
    def distinct(pairs):
        d={}
        for key,value in pairs:
            if key in d: raise ValueError("duplicate JSON field "+key)
            d[key]=value
        return d
    return json.loads(path.read_bytes(),object_pairs_hook=distinct)
def validate(catalog,sidecar):
    if set(sidecar)!={"schema","models"} or type(sidecar["schema"]) is not int or sidecar["schema"]!=1: raise ValueError("edition schema")
    entries={};parent={}
    for row in catalog["models"]:
        model_id=row["id"]
        if model_id in entries: raise ValueError("duplicate catalog ID "+model_id)
        entries[model_id]=row;parent[model_id]=row.get("variantOf",model_id)
        for child in row.get("sourceForms",[]):
            cid=child["id"]
            if cid in entries:raise ValueError("duplicate source ID "+cid)
            entries[cid]=child;parent[cid]=model_id
    meta={}
    if not isinstance(sidecar["models"],list) or len(sidecar["models"])>256:raise ValueError("edition count")
    for row in sidecar["models"]:
        if set(row)!={"id","family","edition"} or not all(isinstance(row[k],str) for k in row):raise ValueError("edition fields")
        id,anchor,key=row["id"],row["family"],row["edition"]
        if not MODEL_ID.fullmatch(id) or not MODEL_ID.fullmatch(anchor) or id in meta or id not in entries or anchor not in entries or key not in EDITIONS:
            raise ValueError("unknown/duplicate id, family or edition "+id)
        meta[id]=row
    for id,row in meta.items():
        a=row["family"]
        if a not in meta or meta[a]["family"]!=a or parent[a]!=a:raise ValueError("family anchor must self-map to stable standalone legacy root")
        # Existing nested sourceForms may span installments, but newly authored
        # explicit variantOf links must be within a game edition.
        if "variantOf" in entries[id]:
            p=entries[id]["variantOf"]
            if p in meta and (meta[p]["edition"]!=row["edition"] or meta[p]["family"]!=a):
                raise ValueError("explicit variantOf crosses installment/family: "+id)
    return len(meta),len({r["family"] for r in meta.values()})
if __name__=="__main__":
    cat,side=map(pathlib.Path,sys.argv[1:])
    if side.stat().st_size>128*1024:raise ValueError("edition file too large")
    records,families=validate(strict_load(cat),strict_load(side))
    print(f"{records} edition metadata records; {families} canonical families; exact model IDs verified")

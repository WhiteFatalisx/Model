#!/usr/bin/env python3
"""Generate and verify the EM information and feature partitions."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "monster-models"))
from validate_godot_skin8 import validate_godot_skin8

LIMIT = 512 * 1024
KEYS = frozenset(
    "id em sourceId title nameEn nameJa game games species detail detailEn icon iconFile iconSha iconSize file size sha releaseTag pendingKey variantOf sourceFormPrimary".split()
)
ROW_ORDER = "id em sourceId variantOf sourceFormPrimary title nameEn nameJa game games species detail detailEn icon iconFile iconSize iconSha releaseTag file size sha pendingKey sourceForms".split()
EM = r"em[0-9]{3,5}"
EMID = EM + r"_[a-z0-9]{1,20}"
SOURCE = r"ch[0-9]{2,5}(?:_[a-z0-9]{1,20}){0,2}"
SHA = r"[a-f0-9]{64}"
KINDS = ("groups", "info", "features")


def need(condition, message):
    if not condition:
        raise ValueError(message)


def pairs(values):
    out = {}
    for k, v in values:
        need(k not in out, "duplicate JSON key: " + k)
        out[k] = v
    return out


def bad_constant(x):
    raise ValueError("invalid JSON constant: " + x)


def decode(raw):
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=bad_constant)


def encoded(x, pretty=False):
    kwargs = {"indent": 2} if pretty else {"separators": (",", ":")}
    return (json.dumps(x, ensure_ascii=False, allow_nan=False, **kwargs) + "\n").encode("utf-8")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def ordered(value):
    if isinstance(value, list):
        return [ordered(v) for v in value]
    if not isinstance(value, dict):
        return value
    preferred = ROW_ORDER if {"id", "file"} <= value.keys() else ()
    keys = [k for k in preferred if k in value] + sorted(k for k in value if k not in preferred)
    return {k: ordered(value[k]) for k in keys}


def ordered_generic(value):
    if isinstance(value, list):
        return [ordered_generic(v) for v in value]
    if isinstance(value, dict):
        return {k: ordered_generic(value[k]) for k in sorted(value)}
    return value


def ordered_feature(row):
    return {
        k: ([ordered_feature(v) for v in row[k]] if k == "sourceForms" else ordered_generic(row[k]))
        for k in (
            "id",
            "sha",
            *sorted(set(row) - {"id", "sha", "sourceForms"}),
            *(["sourceForms"] if "sourceForms" in row else []),
        )
    }


def summary(row):
    out = {k: v for k, v in row.items() if k in KEYS}
    if "sourceForms" in row:
        out["sourceForms"] = [summary(f) for f in row["sourceForms"]]
    return out


def feature(row):
    out = {"id": row["id"], "sha": row["sha"]}
    out.update({k: v for k, v in row.items() if k not in KEYS and k != "sourceForms"})
    if "sourceForms" in row:
        out["sourceForms"] = [feature(v) for v in row["sourceForms"]]
    return out


def merge_row(info, features, depth=0):
    need(isinstance(info, dict) and isinstance(features, dict), "model row must be object")
    need(set(info) <= KEYS | {"sourceForms"}, "feature field in info")
    need(not (set(features) & (KEYS - {"id", "sha"})), "information field in features")
    need({"id", "sha"} <= set(info) and {"id", "sha"} <= set(features), "missing identity")
    need(
        info["id"] == features["id"] and info["sha"] == features["sha"],
        "partition identity mismatch",
    )
    need(
        not ((set(info) & set(features)) - {"id", "sha", "sourceForms"}),
        "duplicate partition field",
    )
    need(("sourceForms" in info) == ("sourceForms" in features), "sourceForms mismatch")
    merged = dict(info)
    merged.update({k: v for k, v in features.items() if k not in ("id", "sha", "sourceForms")})
    if "sourceForms" in info:
        a, b = info["sourceForms"], features["sourceForms"]
        need(
            depth == 0
            and isinstance(a, list)
            and isinstance(b, list)
            and len(a) == len(b)
            and 1 <= len(a) <= 8,
            "sourceForms shape",
        )
        merged["sourceForms"] = [merge_row(x, y, depth + 1) for x, y in zip(a, b)]
    return merged


def doc_rows(doc):
    need(
        isinstance(doc, dict)
        and set(doc) == {"schema", "models"}
        and doc["schema"] == 1
        and type(doc["schema"]) is int,
        "model payload schema",
    )
    rows = doc["models"]
    need(isinstance(rows, list) and 0 < len(rows) <= 256, "model count")
    return rows


def validate_models(rows):
    need(isinstance(rows, list) and 0 < len(rows) <= 256, "model count")
    ids, files = set(), set()
    top = {}

    def entry(r, child=False):
        need(
            isinstance(r, dict)
            and {"id", "title", "sha", "file", "size", "releaseTag"} <= r.keys(),
            "missing model metadata",
        )
        ident = r["id"]
        need(
            isinstance(ident, str)
            and re.fullmatch(EMID if not child else f"(?:{EMID}|{SOURCE})", ident),
            "identity",
        )
        need(isinstance(r["sha"], str) and re.fullmatch(SHA, r["sha"]), "asset SHA")
        need(
            isinstance(r["file"], str) and re.fullmatch(r"[A-Za-z0-9_-]{1,100}\.glb", r["file"]),
            "asset file",
        )
        need(type(r["size"]) is int and 28 <= r["size"] <= 384 * 1024 * 1024, "asset size")
        need(
            isinstance(r["releaseTag"], str)
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", r["releaseTag"]),
            "release tag",
        )
        validate_godot_skin8(r)
        need(ident not in ids and r["file"] not in files, "duplicate model identity or asset")
        ids.add(ident)
        files.add(r["file"])
        if re.fullmatch(EMID, ident):
            need(
                isinstance(r.get("em"), str)
                and ident.startswith(r["em"] + "_")
                and re.fullmatch(EM, r["em"]),
                "EM identity",
            )
            if child:
                need("sourceId" not in r, "EM child identity")
        else:
            need(child and r.get("sourceId") == ident and "em" not in r, "non-EM source identity")
        if child:
            need(
                not ({"sourceForms", "sourceFormPrimary", "variantOf"} & r.keys()),
                "nested source relation",
            )
        if "sourceForms" in r or "sourceFormPrimary" in r:
            need(not child and "variantOf" not in r, "source anchor")
            forms = r["sourceForms"]
            need(isinstance(forms, list) and 1 <= len(forms) <= 8, "source count")
            for f in forms:
                entry(f, True)
            need(r.get("sourceFormPrimary") in {ident, *[f["id"] for f in forms]}, "source primary")

    for row in rows:
        entry(row)
        top[row["id"]] = row
    need(len(ids) <= 256, "total model count")
    for row in rows:
        if "variantOf" in row:
            p = top.get(row["variantOf"])
            need(
                p is not None and p is not row and "variantOf" not in p and p["em"] == row["em"],
                "variant relation",
            )
    return top


def families(rows):
    top = validate_models(rows)
    out = {}
    for row in rows:
        parent = top[row["variantOf"]] if "variantOf" in row else row
        out.setdefault(parent["em"], []).append(row)
    return out


def members(rows):
    return [x["id"] for r in rows for x in [r, *r.get("sourceForms", [])]]


def group_bytes(rows, kind):
    contents = [
        (
            ordered_feature(feature(r))
            if kind == "features"
            else ordered(summary(r) if kind == "info" else r)
        )
        for r in rows
    ]
    return encoded({"schema": 1, "models": contents}, True)


def pin(kind, em, payload):
    need(len(payload) <= LIMIT, "family exceeds byte budget")
    return {"path": f"{kind}/{em}.json", "size": len(payload), "sha": digest(payload)}


def split(doc, root, legacy_raw=None):
    rows = doc_rows(doc)
    grouped = families(rows)
    legacy = encoded(doc) if legacy_raw is None else legacy_raw
    need(decode(legacy) == doc and len(legacy) <= LIMIT, "legacy mismatch or size")
    cat = root / "catalog"
    planned = {}
    g1 = []
    g2 = []
    for em, rs in sorted(grouped.items()):
        refs = {}
        for kind in KINDS:
            raw = group_bytes(rs, kind)
            refs[kind] = pin(kind, em, raw)
            planned[cat / refs[kind]["path"]] = raw
        ids = members(rs)
        g1.append({"id": em, **refs["groups"], "ids": ids})
        g2.append({"id": em, "ids": ids, "info": refs["info"], "features": refs["features"]})
    shared = {"models": [summary(r) for r in rows]}
    tail = {"legacySha": digest(legacy), "legacySize": len(legacy), "legacyBlob": blob(legacy)}
    idx1 = {"schema": 1, **shared, "groups": g1, **tail}
    idx2 = {"schema": 2, **shared, "groups": g2, **tail}
    for name, data in (("index.json", idx1), ("index-v2.json", idx2)):
        raw = encoded(data)
        need(len(raw) <= LIMIT, "index byte budget")
        planned[cat / name] = raw
    planned[root / "catalog.json"] = legacy
    for destination, payload in planned.items():
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(payload)
    for kind in KINDS:
        for old in (cat / kind).glob("em*.json"):
            if re.fullmatch(EM, old.stem) and old.stem not in grouped:
                old.unlink()
    verify(root)
    print(
        f"{len(rows)} model entries, {sum(len(members(rs)) for rs in grouped.values())} identities, {len(grouped)} groups; v1 {len(encoded(idx1))} B, v2 {len(encoded(idx2))} B"
    )


def scan(cat, kind):
    d = cat / kind
    return {p.stem for p in d.glob("em*.json") if re.fullmatch(EM, p.stem)}


def read_kind(cat, kind, em):
    need(re.fullmatch(EM, em), "invalid group path")
    f = cat / kind / (em + ".json")
    need(2 <= f.stat().st_size <= LIMIT, "group size")
    raw = f.read_bytes()
    need(2 <= len(raw) <= LIMIT, "group size")
    return raw, doc_rows(decode(raw))


def read_canonical(cat):
    info, features = scan(cat, "info"), scan(cat, "features")
    need(info and info == features, "unpaired canonical files")
    merged = {}
    for em in sorted(info):
        _, a = read_kind(cat, "info", em)
        _, b = read_kind(cat, "features", em)
        need(len(a) == len(b), "information / feature row count")
        merged[em] = [merge_row(x, y) for x, y in zip(a, b)]
    return merged


def read_compat(cat):
    return {em: read_kind(cat, "groups", em)[1] for em in sorted(scan(cat, "groups"))}


def preserve_order(grouped, index):
    lookup = {i: g["id"] for g in index.get("groups", []) for i in g["ids"]}
    queues = {k: list(v) for k, v in grouped.items()}
    rows = []
    for row in index.get("models", []):
        q = queues.get(lookup.get(row["id"]))
        if q:
            rows.append(q.pop(0))
    for em in sorted(queues):
        rows.extend(queues[em])
    need(families(rows) == grouped, "wrong group assignment or row order")
    return rows


def assemble(root):
    cat = root / "catalog"
    has_info = (cat / "info").is_dir() or (cat / "features").is_dir()
    grouped = read_canonical(cat) if has_info else read_compat(cat)
    idx = cat / "index-v2.json" if (cat / "index-v2.json").is_file() else cat / "index.json"
    index = decode(idx.read_bytes()) if idx.is_file() else {}
    return {"schema": 1, "models": preserve_order(grouped, index)}


def verify(root):
    cat = root / "catalog"
    for n in ("index.json", "index-v2.json"):
        need(2 <= (cat / n).stat().st_size <= LIMIT, "index size")
    i1 = decode((cat / "index.json").read_bytes())
    i2 = decode((cat / "index-v2.json").read_bytes())
    mandatory = {"schema", "models", "groups", "legacySha", "legacySize", "legacyBlob"}
    need(
        set(i1) == mandatory
        and set(i2) == mandatory
        and type(i1["schema"]) is int
        and type(i2["schema"]) is int
        and i1["schema"] == 1
        and i2["schema"] == 2,
        "index schema",
    )
    need(
        all(i2[k] == i1[k] for k in ("models", "legacySha", "legacySize", "legacyBlob")),
        "index versions disagree",
    )
    grouped = read_canonical(cat)
    need(scan(cat, "groups") == set(grouped), "unindexed compatibility files")
    by1 = {g["id"]: g for g in i1["groups"]}
    by2 = {g["id"]: g for g in i2["groups"]}
    need(
        len(by1) == len(i1["groups"])
        and len(by2) == len(i2["groups"])
        and by1.keys() == by2.keys() == grouped.keys(),
        "index groups",
    )
    need(2 <= (root / "catalog.json").stat().st_size <= LIMIT, "legacy size")
    raw = (root / "catalog.json").read_bytes()
    legacy = decode(raw)
    need(
        2 <= len(raw) <= LIMIT
        and type(i1["legacySize"]) is int
        and type(i2["legacySize"]) is int
        and i1["legacySize"] == len(raw)
        and i1["legacySha"] == digest(raw)
        and i1["legacyBlob"] == blob(raw),
        "legacy fingerprint",
    )
    rows = doc_rows(legacy)
    need(families(rows) == grouped, "legacy and partitions differ")
    need(i1["models"] == [summary(r) for r in rows], "index summary mismatch")
    for em, rs in grouped.items():
        a, b = by1[em], by2[em]
        need(
            set(a) == {"id", "path", "size", "sha", "ids"}
            and set(b) == {"id", "ids", "info", "features"},
            "reference schema",
        )
        need(a["ids"] == b["ids"] == members(rs), "group member mismatch")
        need(
            type(a["size"]) is int and all(type(b[k]["size"]) is int for k in ("info", "features")),
            "reference sizes must be integers",
        )
        actual, complete = read_kind(cat, "groups", em)
        need(
            complete == rs
            and {k: a[k] for k in ("path", "size", "sha")} == pin("groups", em, actual),
            "compatibility group mismatch",
        )
        for kind in ("info", "features"):
            data, _ = read_kind(cat, kind, em)
            need(b[kind] == pin(kind, em, data), "partition reference mismatch")
    return legacy


def cli():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["split", "assemble", "verify"])
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path, nargs="?")
    args = parser.parse_args()
    try:
        if args.mode == "split":
            need(args.out is not None, "output directory required")
            original = args.source.read_bytes()
            doc = decode(original)
            # Maintain the established compact UTF-8 representation in legacy.
            split(doc, args.out)
        elif args.mode == "assemble":
            split(assemble(args.source), args.out or args.source)
        else:
            verify(args.source)
            print("verified v1 and v2")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(cli())

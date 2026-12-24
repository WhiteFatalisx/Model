"""Author-side verification of optional exact original-texture flame materials."""

import hashlib, math, re, struct


def validate_flame_cards(profile, path=None, doc=None):
    if "fireCards" not in profile:
        return
    cards = profile["fireCards"]

    def need(flag, message):
        if not flag:
            raise ValueError("fireCards: " + message)

    need(isinstance(cards, list) and 1 <= len(cards) <= 4, "descriptor count")
    bounds = {
        "tile": (0.01, 8),
        "rate": (-2, 2),
        "intensity": (0, 8),
        "alpha": (0, 4),
        "cutoff": (0, 1),
    }
    fields = set(bounds) | {"node", "primitive", "baseImage", "noiseImage", "baseSha", "noiseSha"}
    used = set()
    for q in cards:
        need(isinstance(q, dict) and set(q) == fields, "invalid fields")
        need(q["node"] in profile["nodes"], "not a visible render node")
        for key, high in [("primitive", 31), ("baseImage", 255), ("noiseImage", 255)]:
            need(type(q[key]) is int and 0 <= q[key] <= high, "invalid " + key)
        primitive = q["node"], q["primitive"]
        need(
            primitive not in used and q["baseImage"] != q["noiseImage"],
            "repeat primitive or same PNG",
        )
        used.add(primitive)
        for key in ("baseSha", "noiseSha"):
            need(
                isinstance(q[key], str) and re.fullmatch(r"[a-f0-9]{64}", q[key]),
                "missing exact PNG SHA",
            )
        for key, (lo, hi) in bounds.items():
            need(
                type(q[key]) in (float, int) and math.isfinite(q[key]) and lo <= q[key] <= hi,
                "invalid " + key,
            )
    if path is None:
        return
    fetched = {}
    with path.open("rb") as f:
        magic, v, whole, js, mark = struct.unpack("<4sIIII", f.read(20))
        need(
            magic == b"glTF" and v == 2 and whole == path.stat().st_size and mark == 0x4E4F534A,
            "unsupported GLB",
        )
        need(0 < js <= 8 * 1024 * 1024, "header bound")
        if doc is None:
            import json

            doc = json.loads(f.read(js))
        else:
            f.seek(js, 1)
        bn, fmt = struct.unpack("<II", f.read(8))
        start = f.tell()
        need(fmt == 0x004E4942 and start + bn == whole, "invalid GLB buffer")
        for q in cards:
            nn = [n for n in doc["nodes"] if n.get("name") == q["node"] and "mesh" in n]
            need(len(nn) == 1, "ambiguous primitive binding")
            prims = doc["meshes"][nn[0]["mesh"]]["primitives"]
            need(q["primitive"] < len(prims), "invalid primitive binding")
            prim = prims[q["primitive"]]
            mat = doc["materials"][prim["material"]]["pbrMetallicRoughness"]["baseColorTexture"]
            need(
                "TEXCOORD_0" in prim["attributes"]
                and mat.get("texCoord", 0) == 0
                and not mat.get("extensions"),
                "must keep original UV0",
            )
            need(
                doc["textures"][mat["index"]]["source"] == q["baseImage"],
                "does not reference original base texture",
            )
            for usage in ("base", "noise"):
                ix = q[usage + "Image"]
                expected = q[usage + "Sha"]
                if ix in fetched:
                    need(fetched[ix][0] == expected, "reused image hash mismatch")
                    continue
                need(ix < len(doc["images"]), "image index out of range")
                img = doc["images"][ix]
                need(
                    "uri" not in img and img.get("mimeType") == "image/png", "non-embedded texture"
                )
                view = doc["bufferViews"][img["bufferView"]]
                o = view.get("byteOffset", 0)
                n = view["byteLength"]
                need(
                    view.get("buffer") == 0
                    and o >= 0
                    and 32 <= n <= 4 * 1024 * 1024
                    and o + n <= bn,
                    "texture byte budget",
                )
                f.seek(start + o)
                data = f.read(n)
                need(
                    data[:8] == b"\x89PNG\r\n\x1a\n"
                    and data[12:16] == b"IHDR"
                    and hashlib.sha256(data).hexdigest() == expected,
                    "PNG authenticity mismatch",
                )
                w, h = struct.unpack(">II", data[16:24])
                need(2 <= w <= 1024 and 2 <= h <= 1024, "image dimensions")
                fetched[ix] = (expected, w * h)
                need(sum(n[1] for n in fetched.values()) <= 2_097_152, "total decode budget")

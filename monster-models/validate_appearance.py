"""Offline real source material/UV check for appearance; no inferred colour bindings."""

import json, re, struct


def expect(value, msg):
    if not value:
        raise ValueError(msg)


def png_dims(path):
    with path.open("rb") as f:
        b = f.read(29)
    expect(
        len(b) == 29 and b[:8] == b"\x89PNG\r\n\x1a\n" and b[12:16] == b"IHDR",
        f"invalid appearance PNG {path.name}",
    )
    w, h = struct.unpack(">II", b[16:24])
    expect(
        2 <= w <= 2048 and 2 <= h <= 2048 and b[24] == 8 and b[25] == 6,
        f"appearance PNG must be 8-bit lossless RGBA within 2048: {path.name}",
    )
    return w, h


def document(p):
    with p.open("rb") as f:
        magic, version, total, size, typ = struct.unpack("<5I", f.read(20))
        expect(
            magic == 0x46546C67
            and version == 2
            and 0 < size <= 64 * 1024 * 1024
            and typ == 0x4E4F534A,
            "appearance GLB header",
        )
        return json.loads(f.read(size))


def validate_appearance(r, root=None, asset=None):
    q = r.get("appearance")
    if q is None:
        return
    expect(
        isinstance(q, dict) and q.get("schema") == 1 and q.get("baseSha") == r["sha"],
        "appearance schema or baseSha",
    )
    expect(
        "releaseTag" not in q
        or (
            isinstance(q["releaseTag"], str)
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", q["releaseTag"])
        ),
        "invalid appearance release tag",
    )

    def ident(x):
        return isinstance(x, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", x)

    def colour(x):
        return isinstance(x, str) and re.fullmatch(r"#[A-Fa-f0-9]{6}", x)

    def seq(k, limit):
        x = q.get(k, [])
        expect(isinstance(x, list) and len(x) <= limit, f"appearance {k} limit")
        return x

    def label(x, key):
        expect(
            isinstance(x, dict)
            and ident(x.get(key))
            and all(
                isinstance(x.get(n), str)
                and 1 <= len(x[n].strip()) <= max
                and all(ord(c) >= 32 and ord(c) != 127 for c in x[n])
                for n, max in [("title", 70), ("titleEn", 100)]
            ),
            "appearance name/id",
        )

    def material(t):
        mode = t.get("mode", "")
        node = t.get("node")
        prim = t.get("primitive", 0)
        expect(
            isinstance(node, str) and 0 < len(node) < 120 and type(prim) is int and 0 <= prim < 32,
            "appearance binding target",
        )
        mod = modes.get(mode)
        if mode:
            expect(
                mod and mod["kind"] == "mesh" and node in mod["showNodes"],
                "appearance child target not shown by mode",
            )
        identity = (mode, node, prim)
        expect(identity not in targets, "duplicate appearance binding")
        targets.add(identity)
        if root is None:
            return None, None
        if mode not in docs:
            docs[mode] = document(asset(root, mod or r))
        d = docs[mode]
        nodes = [n for n in d.get("nodes", []) if n.get("name") == node and "mesh" in n]
        expect(len(nodes) == 1, "unavailable or ambiguous appearance render node: " + node)
        ps = d["meshes"][nodes[0]["mesh"]]["primitives"]
        expect(0 <= prim < len(ps) and "material" in ps[prim], "missing real appearance material")
        return ps[prim], d["materials"][ps[prim]["material"]]

    colours = set()
    limits = {}
    used = set()
    targets = set()
    docs = {}
    equipment = set()
    slots = set()
    seen_modes = set()
    modes = {x["id"]: x for x in r.get("mods", [])}
    for s in seq("equipment", 8):
        label(s, "id")
        expect(s["id"] not in equipment, "duplicate appearance section")
        equipment.add(s["id"])
        choices = s.get("choices")
        expect(isinstance(choices, list) and 2 <= len(choices) <= 64, "appearance choices")
        originals = 0
        ids = set()
        group = set()
        for c in choices:
            label(c, "id")
            expect(c["id"] not in ids, "duplicate equipment choice id")
            ids.add(c["id"])
            if "mode" not in c:
                expect(c["id"] == "original", "invalid original equipment")
                originals += 1
                continue
            m = modes.get(c["mode"])
            expect(
                m
                and m.get("kind") == "mesh"
                and m.get("exclusiveGroup")
                and not m.get("defaultEnabled")
                and c["mode"] not in seen_modes,
                "unverified equipment choice",
            )
            expect(
                not m.get("inheritEmissiveFrom")
                and not m.get("inheritSurfaceNodes")
                and all(
                    c["mode"]
                    not in (other.get("inheritEmissiveFrom"), other.get("surfaceStateFrom"))
                    for other in modes.values()
                ),
                "outfit mode cannot borrow or lend live material",
            )
            seen_modes.add(c["mode"])
            group.add(m["exclusiveGroup"])
        expect(
            originals == 1 and len(group) == 1 and not group & slots,
            "invalid equipment baseline or slot",
        )
        slots.update(group)
    for c in seq("colours", 20):
        label(c, "id")
        expect(c["id"] not in colours and colour(c.get("original")), "invalid original colour")
        colours.add(c["id"])
        allowed = c.get("allowed", [])
        expect(
            isinstance(allowed, list)
            and len(allowed) <= 32
            and all(colour(x) for x in allowed)
            and len(set(x.upper() for x in allowed)) == len(allowed),
            "invalid swatches",
        )
        limits[c["id"]] = {x.upper() for x in allowed}
        expect(
            not allowed or c["original"].upper() in limits[c["id"]],
            "original colour missing from allowed swatches",
        )
    for qmap in seq("textureLayers", 12):
        ps, mat = material(qmap)
        channels = qmap.get("rgba")
        uv = qmap.get("uv")
        expect(
            uv in ("TEXCOORD_0", "TEXCOORD_1")
            and isinstance(channels, list)
            and len(channels) == 4
            and any(channels)
            and all(x is None or x in colours for x in channels),
            "bad appearance sRGB map",
        )
        used.update(x for x in channels if x)
        expect(
            type(qmap.get("strength", 1)) in (float, int) and 0 <= qmap.get("strength", 1) <= 1,
            "bad appearance strength",
        )
        if ps is not None:
            tex = mat.get("pbrMetallicRoughness", {}).get("baseColorTexture")
            expect(
                tex
                and uv in ps["attributes"]
                and tex.get("texCoord", 0) == int(uv[-1])
                and "KHR_texture_transform" not in tex.get("extensions", {}),
                "base/mask normalized UV does not correspond to GLB baseColor texture",
            )
        sizes = []
        for field in ("base", "mask"):
            f = qmap.get(field, {})
            expect(
                isinstance(f, dict)
                and re.fullmatch(r"[A-Za-z0-9_-]{1,100}\.png", f.get("file", ""))
                and type(f.get("size")) is int
                and 32 <= f["size"] <= 6 * 1024 * 1024
                and re.fullmatch(r"[a-f0-9]{64}", f.get("sha", "")),
                "appearance PNG metadata",
            )
            if root is not None:
                sizes.append(png_dims(asset(root, f, max_bytes=6 * 1024 * 1024)))
        if sizes:
            expect(
                sizes[0][0] * sizes[1][1] == sizes[0][1] * sizes[1][0],
                "appearance mask aspect doesn't match the baked base",
            )
    for eye in seq("eyes", 4):
        _, mat = material(eye)
        c = eye.get("colour")
        expect(
            c in colours
            and type(eye.get("alpha", 1)) in (int, float)
            and 0 <= eye.get("alpha", 1) <= 1,
            "invalid eye colour",
        )
        used.add(c)
        if mat is not None:
            expect("pbrMetallicRoughness" in mat, "eye binding has no verified PBR material")
    expect(colours == used, "unbound appearance colours")
    palettes = set()
    for p in seq("palettePresets", 64):
        label(p, "id")
        expect(p["id"] not in palettes, "duplicate palette preset")
        palettes.add(p["id"])
        got = p.get("values")
        expect(
            isinstance(got, dict)
            and bool(got)
            and got.keys() <= colours
            and all(
                colour(v) and (not limits[k] or v.upper() in limits[k]) for k, v in got.items()
            ),
            "unbound or disallowed original palette colour",
        )

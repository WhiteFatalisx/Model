"""Validate the SHA-bound prepared near-static rope shape against three genuine bones."""

import math


def need(ok, message):
    if not ok:
        raise ValueError(message)


def vector(value, n, limit):
    return (
        isinstance(value, list)
        and len(value) == n
        and all(type(v) in (int, float) and math.isfinite(v) and abs(v) < limit for v in value)
    )


def product(a, b):
    return [
        sum(a[row + 4 * k] * b[k + 4 * c] for k in range(4)) for c in range(4) for row in range(4)
    ]


def gltf_world(doc):
    nodes = doc["nodes"]
    parent = {kid: i for i, node in enumerate(nodes) for kid in node.get("children", [])}
    cache = {}

    def this(i):
        if i in cache:
            return cache[i]
        n = nodes[i]
        if "matrix" in n:
            m = n["matrix"]
        else:
            x, y, z, w = n.get("rotation", [0, 0, 0, 1])
            sx, sy, sz = n.get("scale", [1, 1, 1])
            tx, ty, tz = n.get("translation", [0, 0, 0])
            m = [
                (1 - 2 * (y * y + z * z)) * sx,
                (2 * (x * y + w * z)) * sx,
                (2 * (x * z - w * y)) * sx,
                0,
                (2 * (x * y - w * z)) * sy,
                (1 - 2 * (x * x + z * z)) * sy,
                (2 * (y * z + w * x)) * sy,
                0,
                (2 * (x * z + w * y)) * sz,
                (2 * (y * z - w * x)) * sz,
                (1 - 2 * (x * x + y * y)) * sz,
                0,
                tx,
                ty,
                tz,
                1,
            ]
        if i in parent:
            m = product(this(parent[i]), m)
        cache[i] = m
        return m

    return this


def validate_rein(part, base=None, child=None):
    c = part.get("chain")
    if part["role"] != "rein":
        need(c is None, "chain may only describe genuine rein")
        return
    need(
        isinstance(c, dict)
        and part["parent"] == "@asset-root"
        and not part.get("links")
        and not part.get("clips"),
        "rein requires verified pin shape and no conflicting animation",
    )
    identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    need(
        part.get("matrix") == identity,
        "rein static reference must use original model coordinate space",
    )
    names = c.get("joints", [])
    pins = c.get("pins", [])
    lengths = c.get("lengths", [])
    r = c.get("restPreviewPositions", [])
    need(
        isinstance(names, list)
        and 3 <= len(names) <= 64
        and all(isinstance(x, str) and bool(x.strip()) for x in names)
        and len(set(names)) == len(names),
        "rein real chain joints",
    )
    need(
        vector(lengths, len(names) - 1, 100.01)
        and all(x > 0.0001 for x in lengths)
        and 3 <= len(pins) <= 8
        and len(r) == len(names)
        and all(vector(p, 3, 1000) for p in r),
        "bad rein lengths / true pin/reference vectors",
    )
    need(
        all(
            isinstance(p, dict)
            and type(p.get("index")) is int
            and 0 <= p["index"] < len(names)
            and isinstance(p.get("from"), str)
            and p["from"].strip()
            and vector(p.get("offset"), 3, 1000)
            for p in pins
        ),
        "invalid original rein anchors",
    )
    order = [p["index"] for p in pins]
    need(
        order[0] == 0 and order[-1] == len(names) - 1 and sorted(set(order)) == order,
        "rein endpoints / ordered pins",
    )
    for i, l in enumerate(lengths):
        need(
            abs(math.dist(r[i], r[i + 1]) - l) <= max(0.003, l * 0.035),
            "reference rope changes original segment lengths",
        )
    if base is None:
        return
    wbase = gltf_world(base)
    wchild = gltf_world(child)
    for pin in pins:
        h = [i for i, n in enumerate(base["nodes"]) if n.get("name") == pin["from"]]
        need(len(h) == 1, "rein source pin missing in original base GLB")
        m = wbase(h[0])
        off = pin["offset"]
        want = [
            m[row] * off[0] + m[4 + row] * off[1] + m[8 + row] * off[2] + m[12 + row]
            for row in range(3)
        ]
        need(
            math.dist(want, r[pin["index"]]) < 0.003,
            "rein reference anchor disagrees with actual source pin",
        )
    coords = []
    bones = {i for skin in child["skins"] for i in skin["joints"]}
    for name in names:
        h = [i for i, n in enumerate(child["nodes"]) if n.get("name") == name and i in bones]
        need(len(h) == 1, "rein original joint missing or ambiguous: " + name)
        coords.append(wchild(h[0])[12:15])
    for i, l in enumerate(lengths):
        need(
            abs(math.dist(coords[i], coords[i + 1]) - l) <= max(0.0005, l * 0.015),
            "rein declared segment length is not native rest geometry",
        )

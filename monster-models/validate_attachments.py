"""Validate pure data for independently skinned, source-confirmed equipment."""

import json, re, struct, math
from validate_rein import validate_rein


def need(v, m):
    if not v:
        raise ValueError(m)


def vec(m):
    need(
        isinstance(m, list)
        and len(m) == 16
        and all(type(x) in (int, float) and math.isfinite(x) and abs(x) <= 10000 for x in m),
        "invalid attachment matrix",
    )
    det = (
        m[0] * (m[5] * m[10] - m[6] * m[9])
        - m[4] * (m[1] * m[10] - m[2] * m[9])
        + m[8] * (m[1] * m[6] - m[2] * m[5])
    )
    need(
        all(abs(m[i]) < 1e-6 for i in (3, 7, 11)) and abs(m[15] - 1) < 1e-6 and abs(det) > 1e-12,
        "nonaffine or singular attachment matrix",
    )


def doc(path, json_limit=64 * 1024 * 1024):
    with path.open("rb") as data:
        read = data.read(20)
        magic, ver, n, s, typ = struct.unpack("<5I", read)
        need(
            magic == 0x46546C67
            and ver == 2
            and n == path.stat().st_size
            and 0 < s <= json_limit
            and s % 4 == 0
            and typ == 0x4E4F534A,
            "invalid attachment GLB",
        )
        return json.loads(data.read(s))


def validate_attachments(row, root=None, asset=None, glb=None):
    if "attachedSkins" not in row:
        return
    q = row["attachedSkins"]
    need(
        isinstance(q, dict) and q.get("schema") == 1 and q.get("baseSha") == row.get("sha"),
        "attachment schema/baseSha",
    )

    def ident(x):
        return isinstance(x, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", x)

    def once_name(x):
        return (
            isinstance(x, str)
            and 0 < len(x.strip()) <= 120
            and all(ord(c) >= 32 and ord(c) != 127 for c in x)
        )

    def names(x, cap=128):
        return (
            isinstance(x, list)
            and len(x) <= cap
            and all(once_name(y) for y in x)
            and len(set(x)) == len(x)
        )

    assets = q.get("assets")
    sets = q.get("sets")
    need(
        isinstance(assets, list)
        and 1 <= len(assets) <= 96
        and isinstance(sets, list)
        and 1 <= len(sets) <= 64,
        "attachment asset/set limit",
    )
    owned = set(row.get("hiddenNodes", []))
    for mod in row.get("mods", []):
        owned.update(mod.get("showNodes", []))
        owned.update(mod.get("hideNodes", []))
    base = None
    if root is not None:
        base = doc(asset(root, row))

    def unique(d, name):
        hits = [i for i, n in enumerate(d.get("nodes", [])) if n.get("name") == name]
        need(len(hits) == 1, "missing or ambiguous attachment transform " + name)
        return hits[0]

    ids = {}
    used = set()
    files = {}
    out = set()
    for a in assets:
        need(isinstance(a, dict) and ident(a.get("id")) and a["id"] not in ids, "bad attachment id")
        need(
            a.get("role") in {"saddle", "rein", "weaponBag", "body", "decoration"},
            "unknown source equipment role",
        )
        name = a.get("file", "")
        need(
            re.fullmatch(r"[A-Za-z0-9_-]{1,100}\.glb", name)
            and type(a.get("size")) is int
            and 28 <= a["size"] <= 96 * 1024 * 1024
            and re.fullmatch(r"[a-f0-9]{64}", a.get("sha", "")),
            "bad attachment GLB declaration",
        )
        need(
            re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", a.get("releaseTag", row.get("releaseTag", ""))
            ),
            "bad attachment release",
        )
        signature = (a.get("releaseTag", row.get("releaseTag")), a["size"], a["sha"])
        need(name not in files or files[name] == signature, "conflicting attachment aliases")
        files[name] = signature
        ids[a["id"]] = a["size"]
        parent = a.get("parent")
        need(
            once_name(parent) and (parent == "@asset-root" or not parent.startswith("@")),
            "invalid attachment parent",
        )
        if base is not None and parent != "@asset-root":
            unique(base, parent)
        vec(a["matrix"])
        chosen = a.get("nodes")
        need(names(chosen) and bool(chosen), "attachment needs actual render nodes")
        links = a.get("links", [])
        clips = a.get("clips", {})
        need(
            isinstance(links, list)
            and len(links) <= 128
            and isinstance(clips, dict)
            and len(clips) <= 512,
            "invalid attachment motion declaration",
        )
        need(
            all(
                isinstance(x, str) and 0 < len(x.strip()) <= 160
                for item in clips.items()
                for x in item
            ),
            "empty/oversize attachment motion name",
        )
        child = None
        if root is not None:
            path = asset(root, a, max_bytes=96 * 1024 * 1024)
            child = doc(path, 8 * 1024 * 1024)
            joints, _, meshes, child_clips = glb(path, allow_palettes=True)
            need(set(chosen) <= meshes.keys(), "attachment binding has missing skinned geometry")
            base_clips = [x.get("name") for x in base.get("animations", [])]
            for orig, att in clips.items():
                need(
                    base_clips.count(orig) == 1 and child_clips.count(att) == 1,
                    "attachment motion absent from genuine authored rigs",
                )
        validate_rein(a, base, child)
        targets = set()
        for v in links:
            need(
                isinstance(v, dict)
                and once_name(v.get("from"))
                and once_name(v.get("to"))
                and v["to"] not in targets
                and v["to"] != "@asset-root",
                "invalid attachment joint link",
            )
            targets.add(v["to"])
            vec(v["bind"])
            if child is not None:
                if v["from"] != "@asset-root":
                    unique(base, v["from"])
                unique(child, v["to"])
                need(v["to"] in joints, "attachment driver is not an original retained skin joint")
    for selection in sets:
        need(
            isinstance(selection, dict)
            and ident(selection.get("id"))
            and selection["id"] not in {"original", "none"}
            and selection["id"] not in out,
            "invalid attachment set id",
        )
        out.add(selection["id"])
        for k, m in (("title", 70), ("titleEn", 100)):
            s = selection.get(k)
            need(
                isinstance(s, str) and 0 < len(s.strip()) <= m,
                "attachment labels require actual Chinese/English name",
            )
        children = selection.get("assets")
        hide = selection.get("hideNodes", [])
        need(
            names(children, 8)
            and bool(children)
            and set(children) <= set(ids)
            and sum(ids[x] for x in children) <= 128 * 1024 * 1024,
            "invalid attachment set or size budget",
        )
        need(
            names(hide) and not set(hide) & owned,
            "attachment hides model's occupied mesh or invalid node",
        )
        if base is not None:
            for h in hide:
                need(
                    "mesh" in base["nodes"][unique(base, h)],
                    "attachment hide target isn't real original geometry",
                )
        used.update(children)
    need(used == set(ids), "unreferenced independent attachment")
    need(not q.get("defaultSet") or q["defaultSet"] in out, "attachment defaultSet not found")

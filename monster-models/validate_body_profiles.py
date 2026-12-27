"""Independent body profile authoring checks; no I/O unless local candidate assets are supplied."""

import re, struct, mmap, math, json, hashlib
from validate_attachments import doc, validate_attachments
from validate_flame_cards import validate_flame_cards


def need(ok, message):
    if not ok:
        raise ValueError(message)


def indexed(graph):
    byname = {}
    for i, n in enumerate(graph["nodes"]):
        if "name" in n:
            byname.setdefault(n["name"], []).append(i)
    parents = {child: i for i, n in enumerate(graph["nodes"]) for child in n.get("children", [])}
    return byname, parents


IDENTITY = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]


def mul(a, b):
    return [sum(a[4 * i + r] * b[4 * c + i] for i in range(4)) for c in range(4) for r in range(4)]


def difference(a, b):
    return max(abs(u - v) for u, v in zip(a, b))


def local(n):
    if "matrix" in n:
        return n["matrix"]
    x, y, z, w = n.get("rotation", [0, 0, 0, 1])
    s = n.get("scale", [1, 1, 1])
    t = n.get("translation", [0, 0, 0])
    return [
        (1 - 2 * (y * y + z * z)) * s[0],
        2 * (x * y + z * w) * s[0],
        2 * (x * z - y * w) * s[0],
        0.0,
        2 * (x * y - z * w) * s[1],
        (1 - 2 * (x * x + z * z)) * s[1],
        2 * (y * z + x * w) * s[1],
        0.0,
        2 * (x * z + y * w) * s[2],
        2 * (y * z - x * w) * s[2],
        (1 - 2 * (x * x + y * y)) * s[2],
        0.0,
        *t,
        1.0,
    ]


def worlds(graph, parents):
    out = {}

    def at(i, depth=0):
        need(depth <= 512, "body transform cycle/limit")
        if i not in out:
            out[i] = (
                mul(at(parents[i], depth + 1), local(graph["nodes"][i]))
                if i in parents
                else local(graph["nodes"][i])
            )
        return out[i]

    return at


def inverseBinds(path, d):
    out = {}
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as b:
        st = 28 + struct.unpack_from("<I", b, 12)[0]
        for skin in d["skins"]:
            a = d["accessors"][skin["inverseBindMatrices"]]
            v = d["bufferViews"][a["bufferView"]]
            off = st + v.get("byteOffset", 0) + a.get("byteOffset", 0)
            need(
                a["componentType"] == 5126
                and a["type"] == "MAT4"
                and a["count"] == len(skin["joints"])
                and v.get("byteStride", 64) == 64,
                "attachment inverse bind matrix metadata",
            )
            for j, i in enumerate(skin["joints"]):
                name = d["nodes"][i]["name"]
                m = struct.unpack_from("<16f", b, off + j * 64)
                need(all(math.isfinite(x) for x in m), "nonfinite body IBM")
                if name in out:
                    need(difference(m, out[name]) <= 1e-5, "conflicting body inverse binds")
                out[name] = m
    return out


def weighted(path, d, names):
    """Read nonzero influences in both supported joint/weight sets."""
    names = set(names)
    weighted = set()
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as b:
        start = 28 + struct.unpack_from("<I", b, 12)[0]
        for n in d["nodes"]:
            if n.get("name") not in names or "mesh" not in n:
                continue
            palette = d["skins"][n["skin"]]["joints"]
            for p in d["meshes"][n["mesh"]]["primitives"]:

                def accessor(which, codes):
                    ac = d["accessors"][p["attributes"][which]]
                    view = d["bufferViews"][ac["bufferView"]]
                    fmt = "<4" + codes[ac["componentType"]]
                    need(
                        ac["type"] == "VEC4" and not ac.get("sparse"), "invalid body skin accessor"
                    )
                    offset = start + view.get("byteOffset", 0) + ac.get("byteOffset", 0)
                    stride = view.get("byteStride", struct.calcsize(fmt))
                    need(
                        offset >= start
                        and offset + max(0, ac["count"] - 1) * stride + struct.calcsize(fmt)
                        <= len(b),
                        "body accessor outside BIN",
                    )
                    return ac["count"], lambda frame: struct.unpack_from(
                        fmt, b, offset + stride * frame
                    )

                attrs = p["attributes"]
                need(("JOINTS_1" in attrs) == ("WEIGHTS_1" in attrs), "incomplete second body influence set")
                sets = [0, 1] if "JOINTS_1" in attrs else [0]
                need(not any(re.fullmatch(r"(?:JOINTS|WEIGHTS)_[0-9]+", key)
                             and key not in {"JOINTS_0","WEIGHTS_0","JOINTS_1","WEIGHTS_1"} for key in attrs),
                     "unsupported body influence set")
                for idx in sets:
                    nn, ix = accessor(f"JOINTS_{idx}", {5121: "B", 5123: "H"})
                    wn, wx = accessor(f"WEIGHTS_{idx}", {5121: "B", 5123: "H", 5126: "f"})
                    need(nn == wn and nn == d["accessors"][attrs["POSITION"]]["count"], "mismatched body skin accessor")
                    for k in range(nn):
                        for j, w in zip(ix(k), wx(k)):
                            need(0 <= j < len(palette) and math.isfinite(w) and w >= 0, "invalid body influence")
                            if w > 0:
                                weighted.add(d["nodes"][palette[j]]["name"])
    return weighted


def validate_no_shadow(item, nodes=None):
    names = item.get("noShadowNodes", [])
    need(
        isinstance(names, list)
        and len(names) <= 32
        and all(
            isinstance(n, str)
            and 0 < len(n.strip()) <= 120
            and all(ord(c) >= 32 and ord(c) != 127 for c in n)
            for n in names
        )
        and len(set(names)) == len(names),
        "invalid noShadowNodes",
    )
    need(
        not set(names).intersection(item.get("hiddenNodes", [])),
        "noShadowNodes must remain visible",
    )
    if nodes is not None:
        need(set(names) <= set(nodes), "noShadowNodes must resolve to real renderable primitives")


def constant_authored(path, graph, targets):
    """Exact static rotation/scale verification, including terminal nodes."""
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as b:
        start = 28 + struct.unpack_from("<I", b, 12)[0]
        cache = {}
        def values(index, width, time=False):
            key = (index,width,time)
            if key in cache:
                return cache[key]
            ac=graph["accessors"][index]; view=graph["bufferViews"][ac["bufferView"]]
            need(ac["componentType"]==5126 and ac["type"]==("SCALAR" if width==1 else "VEC"+str(width))
                 and not ac.get("sparse") and not ac.get("extensions") and not ac.get("normalized")
                 and view["buffer"]==0 and not view.get("extensions"), "unsupported authored accessor")
            ao=ac.get("byteOffset",0); vo=view.get("byteOffset",0)
            size=view["byteLength"]; stride=view.get("byteStride",4*width); n=ac["count"]
            need(type(n) is int and 1<=n<=1000000 and 0<=ao and 0<=vo and 4*width<=stride<=252 and stride%4==0
                 and ao+(n-1)*stride+4*width<=size and start+vo+size<=len(b),"authored bounds")
            first=None; last=-1
            for i in range(n):
                v=struct.unpack_from("<"+"f"*width,b,start+vo+ao+i*stride)
                need(all(math.isfinite(k) for k in v),"nonfinite authored")
                if time:
                    need(v[0]>=0 and (i==0 or v[0]>last),"invalid animation time")
                    last=v[0]
                elif first is None:
                    first=v
                else:
                    need(v==first,"changing authored chain channel")
            cache[key]=n
            return n
        for clip in graph.get("animations",[]):
            for ch in clip.get("channels",[]):
                t=ch["target"]
                if t.get("node") not in targets:
                    continue
                width={"rotation":4,"scale":3}.get(t["path"])
                need(width is not None,"unsupported authored chain channel")
                sam=clip["samplers"][ch["sampler"]]
                need(sam.get("interpolation","LINEAR") in ("LINEAR","STEP"),"unsupported authored interpolation")
                need(values(sam["output"],width)==values(sam["input"],1,True),"authored key count")


def validate_native_physics(item, sha, body, root=None, graph=None, allowed_rest=None, independent_path=None):
    if "physics" not in item:
        return
    r = item["physics"]
    need(
        isinstance(r, dict)
        and set(r) == {"schema", "assetSha", "releaseTag", "file", "size", "sha", "defaultEnabled"}
        and type(r["schema"]) is int
        and r["schema"] == 1
        and r["assetSha"] == sha,
        "native physics asset identity",
    )
    need(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", r["releaseTag"])
        and re.fullmatch(r"[A-Za-z0-9_-]{1,100}\.json", r["file"])
        and re.fullmatch(r"[a-f0-9]{64}", r["sha"])
        and type(r["size"]) is int
        and 2 <= r["size"] <= 65536
        and type(r["defaultEnabled"]) is bool,
        "native physics descriptor",
    )
    if root is None:
        return
    with (root / r["file"]).open("rb") as f:
        raw = f.read(65537)
    need(
        len(raw) == r["size"] and hashlib.sha256(raw).hexdigest() == r["sha"],
        "native physics config SHA/size",
    )
    x = json.loads(raw)
    need(
        type(x.get("schema")) is int
        and x["schema"] == 1
        and x.get("mode") == "source-parameter-reconstruction-v1"
        and x.get("assetSha") == sha
        and x.get("bodyId") == body
        and x.get("colliders") == [],
        "native physics config bound to exact supported source",
    )
    opt=x.get("allowConstantAuthored",False)
    need(type(opt) is bool and (not opt or independent_path is not None),"static authored independent profile only")
    groups = x.get("chains", [])
    need(isinstance(groups, list) and 1 <= len(groups) <= 32, "native physics groups")
    names, parents = indexed(graph)
    seen = set()
    animated = {
        ch["target"]["node"]
        for clip in graph.get("animations", [])
        for ch in clip.get("channels", [])
        if "node" in ch.get("target", {})
    }

    def number(v, lo, hi):
        return type(v) in (int, float) and math.isfinite(v) and lo <= v <= hi

    def vector(v, count, lo, hi):
        return isinstance(v, list) and len(v) == count and all(number(a, lo, hi) for a in v)

    for g in groups:
        joints = g.get("joints", [])
        n = len(joints)
        need(
            isinstance(joints, list)
            and 2 <= n <= 16
            and all(isinstance(j, str) and j and len(names.get(j, [])) == 1 for j in joints)
            and len(set(joints)) == n
            and not seen.intersection(joints),
            "native physics joint names",
        )
        seen.update(joints)
        ids = [names[j][0] for j in joints]
        anchor = g.get("anchorParent")
        need(
            isinstance(anchor, str)
            and len(names.get(anchor, [])) == 1
            and parents.get(ids[0]) == names[anchor][0]
            and all(parents.get(ids[i]) == ids[i - 1] for i in range(1, n)),
            "native physics actual parent hierarchy",
        )
        driven = set(joints[:-1])
        need(
            (opt or not animated.intersection(ids[:-1]))
            and (allowed_rest is None or driven <= set(allowed_rest)),
            "native physics overrides authored channel or unmatched rest",
        )
        need(
            type(g.get("pinIndex")) is int
            and g["pinIndex"] == 0
            and vector(g.get("lengths"), n - 1, 0.0001, 100)
            and all(v > 0.0001 for v in g["lengths"])
            and vector(g.get("gravity"), 3, -100, 100)
            and vector(g.get("gravityFactors"), n, -10, 10)
            and vector(g.get("radius"), n, 0, 20)
            and vector(g.get("angleLimits"), n - 1, 0, 2 * math.pi)
            and number(g.get("damping"), 0, 1)
            and all(abs(a * b) <= 100 for a in g["gravity"] for b in g["gravityFactors"]),
            "native physics bounded parameters",
        )
        if opt:
            constant_authored(independent_path,graph,set(ids))
        w = worlds(graph, parents)
        pts = [w(i)[12:15] for i in ids]
        for i, l in enumerate(g["lengths"]):
            actual = math.dist(pts[i], pts[i + 1])
            need(abs(actual - l) <= max(0.0005, l * 0.015), "native physics measured rest length")


def validate_body_profiles(row, root=None, asset=None, glb=None, validate_appearance=None):
    if "bodyConfiguration" in row:
        ref = row["bodyConfiguration"]
        need(
            set(ref) == {"schema", "baseSha", "releaseTag", "file", "size", "sha"}
            and ref["schema"] == 1
            and row["sha"] == ref["baseSha"],
            "body catalogue pointer schema/base SHA",
        )
        need(
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", ref["releaseTag"])
            and re.fullmatch(r"[A-Za-z0-9_-]{1,100}\.json", ref["file"])
            and re.fullmatch(r"[a-f0-9]{64}", ref["sha"])
            and type(ref["size"]) is int
            and 2 <= ref["size"] <= 768 * 1024,
            "invalid body catalogue pointer",
        )
        if root is not None:
            with (root / ref["file"]).open("rb") as f:
                body_bytes = f.read(768 * 1024 + 1)
            need(
                len(body_bytes) == ref["size"]
                and hashlib.sha256(body_bytes).hexdigest() == ref["sha"],
                "body catalogue file SHA/size does not match",
            )
            content = json.loads(body_bytes)
            need(
                set(content) == {"schema", "baseSha", "bodyProfiles", "bodyAttachments"}
                and content["schema"] == 1
                and content["baseSha"] == row["sha"],
                "body catalogue payload schema/base SHA",
            )
            merged = dict(row)
            merged.pop("bodyConfiguration")
            merged.update(
                bodyProfiles=content["bodyProfiles"], bodyAttachments=content["bodyAttachments"]
            )
            validate_body_profiles(merged, root, asset, glb, validate_appearance)
    if "bodyProfiles" not in row:
        need("bodyAttachments" not in row, "body attachments require body profiles")
        return
    profiles = row["bodyProfiles"]
    schema = profiles.get("schema")
    need(
        type(schema) is int and schema in (1, 2, 3) and row["sha"] == profiles["baseSha"],
        "body profiles schema/base SHA",
    )
    validate_native_physics(profiles, row["sha"], "body_0000")

    def names(out, max_count):
        return (
            isinstance(out, list)
            and 0 < len(out) <= max_count
            and all(isinstance(n, str) and 0 < len(n.strip()) <= 120 for n in out)
            and len(set(out)) == len(out)
        )

    originals = profiles.get("originalNodes", [])
    protected = set(row.get("hiddenNodes", []))
    for m in row.get("mods", []):
        protected.update(m.get("showNodes", []))
        protected.update(m.get("hideNodes", []))
    need(
        names(originals, 128) and not (set(originals) & protected),
        "body original nodes must be independently owned",
    )
    wardrobe = row["bodyAttachments"]
    validate_attachments(dict(row, attachedSkins=wardrobe))
    sets = {v["id"]: v for v in wardrobe["sets"]}
    parts = {v["id"]: v for v in wardrobe["assets"]}
    baseline = {s["id"] for s in row.get("attachedSkins", {}).get("sets", [])}
    need(not baseline.intersection(sets), "body-only sets must not appear in the legacy wardrobe")
    variants = profiles.get("variants", [])
    need(isinstance(variants, list) and 0 < len(variants) <= 24, "body style limit")
    if root is not None:
        base = doc(asset(root, row))
        bn, bp = indexed(base)
        baseWorld = worlds(base, bp)
        validate_native_physics(profiles, row["sha"], "body_0000", root, base)
        need(
            all(len(bn.get(n, [])) == 1 and "mesh" in base["nodes"][bn[n][0]] for n in originals),
            "missing visible original body",
        )
    used = set()
    ids = set()
    for v in variants:
        k = v.get("id", "")
        need(
            re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", k) and k not in ids and k != "original",
            "unrecognized body style id",
        )
        ids.add(k)
        need(
            all(
                isinstance(v.get(s), str) and 0 < len(v[s].strip()) <= n
                for s, n in [("title", 70), ("titleEn", 100)]
            ),
            "missing body names",
        )
        need(
            type(v.get("size")) is int
            and 28 <= v["size"] <= 96 * 1024 * 1024
            and re.fullmatch(r"[A-Za-z0-9_-]{1,100}\.glb", v.get("file", ""))
            and re.fullmatch(r"[a-f0-9]{64}", v.get("sha", ""))
            and v["sha"] != row["sha"],
            "body GLB declaration",
        )
        need(
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", v.get("releaseTag", "")),
            "body release tag",
        )
        need(
            names(v.get("nodes"), 128) and names(v.get("joints"), 512),
            "body visibility/weighted joint contract",
        )
        validate_no_shadow(v, v["nodes"])
        validate_flame_cards(v)
        validate_native_physics(v, v["sha"], v["id"])
        usable = v.get("compatibleSets")
        need(
            names(usable, 64) and set(usable) <= sets.keys() and v.get("defaultSet") in usable,
            "body wardrobe links",
        )
        used.update(usable)
        saddle_mode = v.get("saddleMode", "separate")
        need(
            saddle_mode in {"separate", "integrated", "none"}
            and (saddle_mode == "separate" or schema == 3),
            "unsupported independent saddle mode",
        )
        for s in usable:
            spec = sets[s]
            gear = [parts[i] for i in spec["assets"]]
            need(
                not spec.get("hideNodes")
                and (any(x["role"] == "saddle" for x in gear) == (saddle_mode == "separate"))
                and not any(x["role"] == "body" for x in gear),
                "body costume selected saddle mode must match real source roles; no base hide/proxy body role",
            )
            need(
                v["size"] + sum(x["size"] for x in gear) <= 128 * 1024 * 1024,
                "body kit exceeds combined memory budget",
            )
        required = v.get("requiredNodes", {})
        need(isinstance(required, dict) and len(required) <= 16, "structural nodes map")
        for a, ns in required.items():
            need(
                a in parts
                and parts[a]["role"] == "saddle"
                and names(ns, 128)
                and set(ns) < set(parts[a]["nodes"])
                and any(a in sets[s]["assets"] for s in usable),
                "body structural nodes must be actual subset of a matching saddle",
            )
        mode = v.get("motionMode", "exact")
        need(mode in {"exact", "local-rest-v1"}, "unsupported body retarget mode")
        on_body = "attachmentCalibrationSha" in v
        need(
            not on_body or schema >= 2 and v["attachmentCalibrationSha"] == v["sha"],
            "mount calibration must pin actual replacement SHA",
        )
        if mode == "local-rest-v1":
            need(
                schema >= 2
                and on_body
                and v.get("rootJoint") in v.get("translationJoints", [])
                and names(v.get("translationJoints"), 2),
                "local rest retarget and primary root",
            )
        else:
            need(
                "rootJoint" not in v and "translationJoints" not in v,
                "unexpected root transfer for exact mode",
            )
        aux = v.get("nativeAux", {})
        au = set()
        rs = set()
        if "nativeAux" in v:
            need(
                schema == 3
                and mode == "local-rest-v1"
                and on_body
                and isinstance(aux, dict)
                and set(aux) <= {"animatedNodes", "restNodes"},
                "unexpected body auxiliary options",
            )
            for option in ("animatedNodes", "restNodes"):
                if option in aux:
                    need(
                        aux[option] == [] or names(aux[option], 64),
                        "missing/invalid named auxiliary transform list",
                    )
            au = set(aux.get("animatedNodes", []))
            rs = set(aux.get("restNodes", []))
            need(
                (au or rs)
                and not au & rs
                and not (au | rs)
                & (set(v["joints"]) | {v["rootJoint"]} | set(v["translationJoints"])),
                "auxiliary bones overlap matched driver/translation bones",
            )
        appearance = v.get("appearance")
        if appearance is not None:
            need(
                not appearance.get("equipment"),
                "body appearance must not embed configured base MODs",
            )
            validate_appearance(v, root, asset)
        if root is None:
            continue
        path = asset(root, v, max_bytes=96 * 1024 * 1024)
        target = doc(path, 8 * 1024 * 1024)
        validate_flame_cards(v, path, target)
        validate_native_physics(v, v["sha"], v["id"], root, target, rs)
        tn, tp = indexed(target)
        targetWorld = worlds(target, tp)
        ibm = inverseBinds(path, target)
        palettes = {target["nodes"][i]["name"] for skin in target["skins"] for i in skin["joints"]}
        need(
            set(v["joints"]) <= palettes
            and weighted(path, target, v["nodes"]) <= set(v["joints"]) | au | rs,
            "weighted target joints missing or outside palette",
        )
        if au or rs:
            need(
                all(len(tn.get(n, [])) == 1 for n in au | rs),
                "missing or ambiguous target-only auxiliary bones",
            )
            targetNames = target["nodes"]
            originalClips = {c["name"] for c in base.get("animations", [])}
            seenClips = set()
            authoredNodes = set()
            for clip in target.get("animations", []):
                original = clip["name"]
                need(
                    original in originalClips and original not in seenClips,
                    "unbound auxiliary animation",
                )
                seenClips.add(original)
                channels = set()
                for ch in clip["channels"]:
                    targetIndex = ch["target"]["node"]
                    kind = ch["target"]["path"]
                    joint = targetNames[targetIndex]["name"]
                    need(
                        joint in au
                        and kind in {"translation", "rotation", "scale"}
                        and (joint, kind) not in channels,
                        "auxiliary clips must drive original target-only transforms",
                    )
                    channels.add((joint, kind))
                    authoredNodes.add(joint)
            need(authoredNodes == au, "declared auxiliary bones have no genuine animation channels")
            for n in au | rs:
                index = tn[n][0]
                seen = set()
                while index != tn[v["rootJoint"]][0]:
                    need(
                        index not in seen and index in tp,
                        "extra body transform is outside verified target hierarchy",
                    )
                    seen.add(index)
                    index = tp[index]
            glb(path, allow_palettes=True)
        need(
            all(
                len(tn.get(n, [])) == 1 and "mesh" in target["nodes"][tn[n][0]] for n in v["nodes"]
            ),
            "missing selected body renderable",
        )
        nodes = set(v["joints"])
        if on_body:
            for name in {i for s in usable for i in sets[s]["assets"]}:
                part = parts[name]
                nodes.update(x["from"] for x in part.get("links", []))
                nodes.update(p["from"] for p in part.get("chain", {}).get("pins", []))
                if part["parent"] != "@asset-root":
                    nodes.add(part["parent"])
        for n in nodes - (au | rs):
            need(
                len(bn.get(n, [])) == len(tn.get(n, [])) == 1,
                "real source/body transform missing or ambiguous: " + n,
            )
            if mode == "exact":
                sw, tw = baseWorld(bn[n][0]), targetWorld(tn[n][0])
                need(
                    difference(sw, tw) < 1e-5,
                    "non-exact rest pose requires calibrated retarget, not exact: " + n,
                )
                if n in ibm:
                    need(
                        difference(mul(sw, ibm[n]), IDENTITY) < 1e-5,
                        "source matrix incompatible with target bind: " + n,
                    )
            if mode == "local-rest-v1":
                if n in v["translationJoints"]:
                    need(
                        difference(local(base["nodes"][bn[n][0]]), local(target["nodes"][tn[n][0]]))
                        < 1e-4,
                        "incompatible authored translation axis",
                    )
                seen = set()
                here = n
                while here != v["rootJoint"]:
                    need(here not in seen and len(tn.get(here, [])) == 1, "root closure incomplete")
                    seen.add(here)
                    ti = tp.get(tn[here][0])
                    need(ti is not None, "target ancestor of calibrated root missing")
                    # Authenticated sparse-native/rest nodes belong to the target's own
                    # hierarchy, not the ordinary base (e.g. real Jaw_HJ and Tongue0).
                    # A source-driven neighbor still needs the exact immediate parent.
                    if here not in au | rs:
                        need(len(bn.get(here, [])) == 1, "missing source-compatible ancestor")
                        si = bp.get(bn[here][0])
                        need(
                            si is not None
                            and base["nodes"][si]["name"] == target["nodes"][ti]["name"],
                            "same-parent retarget verification failed: " + here,
                        )
                    here = target["nodes"][ti]["name"]
        piece_ids = {i for s in usable for i in sets[s]["assets"]}
        driver = dict(v if on_body else row)
        driver["attachedSkins"] = dict(
            schema=1,
            baseSha=driver["sha"],
            assets=[parts[i] for i in sorted(piece_ids)],
            sets=[sets[s] for s in usable],
        )
        validate_attachments(driver, root, asset, glb)
        if on_body:
            for part in driver["attachedSkins"]["assets"]:
                parent = (
                    IDENTITY
                    if part["parent"] == "@asset-root"
                    else targetWorld(tn[part["parent"]][0])
                )
                mount = mul(parent, part["matrix"])
                child = doc(asset(root, part, max_bytes=96 * 1024 * 1024), 8 * 1024 * 1024)
                cn, cp = indexed(child)
                cw = worlds(child, cp)
                for link in part.get("links", []):
                    source = targetWorld(tn[link["from"]][0])
                    original = mul(mount, cw(cn[link["to"]][0]))
                    need(
                        difference(mul(source, link["bind"]), original) < 1e-4,
                        "body-linked attachment bind was not calibrated against selected replacement",
                    )
                chain = part.get("chain")
                if chain:
                    for pin in chain["pins"]:
                        source = targetWorld(tn[pin["from"]][0])
                        pt = pin["offset"]
                        actual = [
                            sum(source[k * 4 + r] * pt[k] for k in range(3)) + source[12 + r]
                            for r in range(3)
                        ]
                        should = chain["restPreviewPositions"][pin["index"]]
                        need(
                            difference(actual, should) < 1e-4,
                            "rein pin rest does not align with actual replacement body",
                        )
    need(used == sets.keys(), "unreferenced body outfit sets")

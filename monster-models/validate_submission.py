#!/usr/bin/env python3
"""Offline preflight for the public Valstrax catalog; no network or credentials."""
import argparse, hashlib, json, mmap, struct, re, math, zlib
from pathlib import Path
from validate_appearance import validate_appearance
from validate_attachments import validate_attachments
from validate_body_profiles import validate_body_profiles, validate_no_shadow, validate_native_physics
from validate_attachments import doc as physics_doc
from validate_eye_visibility import validate_eye_visibility
from validate_fur_coverage import validate_fur_coverage
from validate_godot_skin8 import validate_godot_skin8


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def asset(root, obj, file_key="file", size_key="size", sha_key="sha", max_bytes=384 * 1024 * 1024):
    name = obj[file_key]
    size = obj[size_key]
    sha = obj[sha_key]
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,100}\.(glb|png|vfm)", name), f"invalid filename {name}")
    require(type(size) is int and 0 < size <= max_bytes, f"size limit {name}")
    require(re.fullmatch(r"[0-9a-f]{64}", sha), f"invalid SHA {name}")
    p = root / name
    require(p.is_file() and p.stat().st_size == size, f"size or missing file {name}")
    with p.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == sha, f"SHA mismatch {name}")
    return p


def validate_icon_png(path):
    data = path.read_bytes()
    require(45 <= len(data) <= 256 * 1024 and data[:8] == b"\x89PNG\r\n\x1a\n", "icon must be a PNG within 256 KiB")
    offset, first, image_data, ended = 8, True, False, False
    while offset < len(data):
        require(offset + 12 <= len(data), "truncated icon PNG")
        size, kind = struct.unpack_from(">I4s", data, offset)
        end = offset + 12 + size
        require(end <= len(data), "truncated icon PNG chunk")
        chunk = data[offset+8:end-4]
        require(zlib.crc32(kind + chunk) == struct.unpack_from(">I", data, end-4)[0], "icon PNG CRC")
        if first:
            require(kind == b"IHDR" and size == 13, "icon PNG IHDR")
            width, height, depth, colour, compression, filtering, interlace = struct.unpack(">IIBBBBB", chunk)
            require(1 <= width <= 512 and 1 <= height <= 512, "icon width and height must both be at most 512 pixels")
            supported = {0: (1,2,4,8,16), 2: (8,16), 3: (1,2,4,8), 4: (8,16), 6: (8,16)}
            require(depth in supported.get(colour, ()) and compression == 0 and filtering == 0 and interlace in (0,1), "invalid PNG format")
            first = False
        else:
            require(kind != b"IHDR", "duplicate icon PNG IHDR")
        image_data |= kind == b"IDAT" and size > 0
        if kind == b"IEND":
            require(size == 0 and image_data and end == len(data), "invalid icon PNG ending")
            ended = True
            break
        offset = end
    require(ended, "missing PNG image data or ending")


def glb(path, allow_palettes=False, overlay=False, camera_targets=()):
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as b:
        magic, version, total, n, t = struct.unpack_from("<IIIII", b)
        require((magic, version, total, t) == (0x46546C67, 2, len(b), 0x4E4F534A), "GLB header")
        require(
            n % 4 == 0 and n <= (8 if overlay else 192 if allow_palettes else 64) * 1024 * 1024,
            "JSON chunk limit",
        )
        j = json.loads(b[20 : 20 + n])
        nn, tt = struct.unpack_from("<II", b, 20 + n)
        start = 28 + n
        require(tt == 0x004E4942 and nn == len(b) - start, "BIN chunk")
        require(len(j["buffers"]) == 1 and not j["buffers"][0].get("uri"), "embedded buffer")
        require(all("uri" not in i for i in j.get("images", [])), "external images")
        skins = j["skins"]
        nodes = j["nodes"]
        camera_desc = {}
        for name in camera_targets:
            found = [i for i, node in enumerate(nodes) if node.get("name") == name]
            require(len(found) == 1, "camera follow node must be a unique transform: " + name)
            q = found[:]
            desc = set()
            while q:
                i = q.pop()
                if i in desc:
                    continue
                require(0 <= i < len(nodes), "camera follow child outside source asset")
                desc.add(i)
                q.extend(nodes[i].get("children", []))
            camera_desc[name] = desc
        camera_weighted = set()
        require(
            n <= (8 if overlay else 64 if len(skins) == 1 else 192) * 1024 * 1024,
            "JSON chunk limit for single-skin assets",
        )
        require(
            1 <= len(skins) <= 64 and (len(skins) == 1 or allow_palettes),
            "one skin required for replacement models; base-only assets may use up to 64 palettes",
        )
        joints = []
        mats = []
        joint_binds = {}
        palette_sizes = []
        for skin in skins:
            palette = [nodes[i]["name"] for i in skin["joints"]]
            require(
                1 <= len(palette) <= 256 and len(set(palette)) == len(palette) and all(palette),
                "bone palette limit or names",
            )
            palette_sizes.append(len(palette))
            a = j["accessors"][skin["inverseBindMatrices"]]
            v = j["bufferViews"][a["bufferView"]]
            require(
                a["componentType"] == 5126
                and a["type"] == "MAT4"
                and a["count"] == len(palette)
                and v.get("byteStride", 64) == 64,
                "inverse bind accessor",
            )
            off = start + v.get("byteOffset", 0) + a.get("byteOffset", 0)
            require(off >= start and off + 64 * len(palette) <= len(b), "inverse bind bounds")
            bind = struct.unpack_from("<" + "f" * (16 * len(palette)), b, off)
            require(all(math.isfinite(x) for x in bind), "non-finite bind matrices")
            for k, name in enumerate(palette):
                matrix = bind[16 * k : 16 * (k + 1)]
                if name in joint_binds:
                    require(
                        all(abs(x - y) <= 1e-5 for x, y in zip(matrix, joint_binds[name])),
                        "palette joint bind mismatch: " + name,
                    )
                else:
                    joint_binds[name] = matrix
                    joints.append(name)
                    mats.extend(matrix)
        renderables = {}
        for node in nodes:
            if "mesh" not in node:
                continue
            name = node["name"]
            require(name not in renderables, "duplicate render node " + name)
            skin = node.get("skin")
            require(type(skin) is int and 0 <= skin < len(skins), "unskinned render node " + name)
            renderables[name] = node["mesh"]
            for prim in j["meshes"][node["mesh"]]["primitives"]:
                attrs = prim["attributes"]
                require(
                    {"POSITION", "JOINTS_0", "WEIGHTS_0"} <= attrs.keys(), "skinning attributes"
                )
                require(
                    not ({"COLOR_1", "JOINTS_1", "WEIGHTS_1"} & attrs.keys()),
                    "unavailable mobile attribute",
                )
                a = j["accessors"][attrs["JOINTS_0"]]
                v = j["bufferViews"][a["bufferView"]]
                require(
                    a["type"] == "VEC4" and a["componentType"] in (5121, 5123),
                    "joint indices accessor",
                )
                size = 1 if a["componentType"] == 5121 else 2
                fmt = "<4B" if size == 1 else "<4H"
                step = v.get("byteStride", 4 * size)
                off = start + v.get("byteOffset", 0) + a.get("byteOffset", 0)
                require(
                    off >= start and off + max(0, a["count"] - 1) * step + 4 * size <= len(b),
                    "joint index bounds",
                )
                require(
                    all(
                        max(struct.unpack_from(fmt, b, off + k * step)) < palette_sizes[skin]
                        for k in range(a["count"])
                    ),
                    "joint index outside assigned palette",
                )
                if camera_desc and not all(x & camera_weighted for x in camera_desc.values()):
                    w = j["accessors"][attrs["WEIGHTS_0"]]
                    wv = j["bufferViews"][w["bufferView"]]
                    code = {5121: "B", 5123: "H", 5126: "f"}.get(w["componentType"])
                    require(
                        code and w["type"] == "VEC4" and w["count"] == a["count"],
                        "camera weight accessor",
                    )
                    wf = "<4" + code
                    wsize = struct.calcsize(wf)
                    ws = wv.get("byteStride", wsize)
                    wo = start + wv.get("byteOffset", 0) + w.get("byteOffset", 0)
                    require(
                        wo >= start and wo + max(0, w["count"] - 1) * ws + wsize <= len(b),
                        "camera weight bounds",
                    )
                    palette = skins[skin]["joints"]
                    for k in range(a["count"]):
                        ji = struct.unpack_from(fmt, b, off + k * step)
                        ww = struct.unpack_from(wf, b, wo + k * ws)
                        camera_weighted.update(
                            palette[g]
                            for g, weight in zip(ji, ww)
                            if weight > 0 and math.isfinite(weight)
                        )
        for target, desc in camera_desc.items():
            require(
                desc & camera_weighted,
                "camera follow joint/descendants do not drive base skin geometry: " + target,
            )
        names = [a.get("name", "") for a in j.get("animations", [])]
        require(all(names) and len(set(names)) == len(names), "animation names missing/duplicated")
        checked = set()
        for clip in j.get("animations", []):
            for sampler in clip["samplers"]:
                i = sampler["input"]
                if i in checked:
                    continue
                checked.add(i)
                a = j["accessors"][i]
                v = j["bufferViews"][a["bufferView"]]
                require(
                    a["type"] == "SCALAR" and a["componentType"] == 5126 and a["count"] >= 2,
                    f"single-key animation sampler in {clip['name']}; repeat fixed value at 0 and end",
                )
                step = v.get("byteStride", 4)
                offset = start + v.get("byteOffset", 0) + a.get("byteOffset", 0)
                times = [
                    struct.unpack_from("<f", b, offset + k * step)[0] for k in range(a["count"])
                ]
                require(
                    all(math.isfinite(t) for t in times)
                    and all(y > x for x, y in zip(times, times[1:])),
                    f"invalid animation time values in {clip['name']}",
                )
        return joints, mats, renderables, names


def replacement_map(mode):
    priority = "meshPriority" in mode
    mapping = "meshReplacements" in mode
    require(priority == mapping, "meshPriority and meshReplacements must be paired")
    if not priority:
        return None
    require(
        mode["kind"] == "mesh"
        and type(mode["meshPriority"]) is int
        and 0 <= mode["meshPriority"] <= 100,
        "meshPriority",
    )
    pairs = mode["meshReplacements"]
    require(isinstance(pairs, list) and 1 <= len(pairs) <= 128, "meshReplacements length")
    bases = set()
    outputs = set()

    def name(x):
        return isinstance(x, str) and 1 <= len(x) <= 120

    for pair in pairs:
        require(isinstance(pair, dict) and set(pair) == {"base", "show"}, "meshReplacements entry")
        base = pair["base"]
        show = pair["show"]
        require(name(base) and base not in bases, "duplicate or invalid replacement base")
        require(
            isinstance(show, list) and 1 <= len(show) <= 128 and all(name(x) for x in show),
            "replacement show",
        )
        require(
            len(show) == len(set(show)) and not outputs & set(show), "duplicate replacement output"
        )
        bases.add(base)
        outputs.update(show)
    require(
        bases == set(mode.get("hideNodes", [])) and outputs == set(mode.get("showNodes", [])),
        "replacement groups must exactly cover hide/show",
    )
    require(not bases & outputs, "replacement base/output overlap")
    return bases, outputs


def validate_mode_pairs(modes):
    maps = {m["id"]: replacement_map(m) for m in modes}
    for i, a in enumerate(modes):
        for b in modes[i + 1 :]:
            if a.get("exclusiveGroup") and a.get("exclusiveGroup") == b.get("exclusiveGroup"):
                continue
            if a.get("kind") != "mesh" or b.get("kind") != "mesh":
                continue
            ah, as_ = set(a.get("hideNodes", [])), set(a.get("showNodes", []))
            bh, bs = set(b.get("hideNodes", [])), set(b.get("showNodes", []))
            require(not (as_ & bh or bs & ah or as_ & bs), "cross-mode node identity clash")
            if ah & bh:
                require(
                    maps[a["id"]] is not None and maps[b["id"]] is not None,
                    "shared base without explicit replacements",
                )
                require(
                    a["meshPriority"] != b["meshPriority"], "equal mesh priorities on shared base"
                )


def validate_emission_inheritance(modes):
    by_id = {m["id"]: m for m in modes}
    for receiver in modes:
        surfaces = receiver.get("inheritSurfaceNodes", [])
        if "inheritSurfaceNodes" in receiver:
            require(
                receiver.get("kind") == "mesh"
                and isinstance(surfaces, list)
                and 1 <= len(surfaces) <= 128
                and len(set(surfaces)) == len(surfaces)
                and set(surfaces) <= set(receiver.get("showNodes", [])),
                "invalid surface node selection",
            )
            rm = replacement_map(receiver)
            require(
                rm is not None
                and "inheritEmissiveFrom" not in receiver
                and not receiver.get("inheritSharedAtlas"),
                "surface inheritance requires explicit replacements and no emission inheritance",
            )
        if "surfaceStateFrom" in receiver:
            key = receiver["surfaceStateFrom"]
            require(
                bool(surfaces)
                and isinstance(key, str)
                and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", key),
                "invalid surface state",
            )
            state = by_id.get(key)
            require(
                state is not None
                and state.get("kind") == "mesh"
                and not state.get("inheritSurfaceNodes")
                and not state.get("disableEmissive")
                and "inheritEmissiveFrom" not in state,
                "invalid surface state donor",
            )
            dm = replacement_map(state)
            require(
                dm is not None
                and bool(rm[0] & dm[0])
                and state["meshPriority"] < receiver["meshPriority"]
                and (
                    not receiver.get("exclusiveGroup")
                    or receiver.get("exclusiveGroup") != state.get("exclusiveGroup")
                ),
                "surface state requires overlapping ordered compatible replacement maps",
            )
        if "inheritSharedAtlas" in receiver:
            require(
                receiver.get("kind") == "mesh" and type(receiver["inheritSharedAtlas"]) is bool,
                "inheritSharedAtlas must be a boolean on mesh modes",
            )
            if receiver["inheritSharedAtlas"]:
                require("inheritEmissiveFrom" in receiver, "shared atlas requires emission donor")
        if "inheritEmissiveFrom" not in receiver:
            continue
        key = receiver["inheritEmissiveFrom"]
        require(
            isinstance(key, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", key),
            "invalid emission donor id",
        )
        donor = by_id.get(key)
        require(
            donor is not None and receiver.get("kind") == "mesh" and donor.get("kind") == "mesh",
            "unknown or non-mesh emission donor",
        )
        require(
            not receiver.get("disableEmissive")
            and not donor.get("disableEmissive")
            and "inheritEmissiveFrom" not in donor,
            "emission inheritance conflict or chain",
        )
        rm = replacement_map(receiver)
        dm = replacement_map(donor)
        require(
            rm is not None
            and dm is not None
            and bool(rm[0] & dm[0])
            and donor["meshPriority"] < receiver["meshPriority"],
            "emission inheritance requires overlapping ordered replacement maps",
        )
        require(
            not receiver.get("exclusiveGroup")
            or receiver.get("exclusiveGroup") != donor.get("exclusiveGroup"),
            "emission donor and receiver must be simultaneously selectable",
        )



FATALIS_ORIGINAL = "b194ac8d6d2b4572dd7ef3508211549a925594d6884e0e0b8348b84c300a2989"
FATALIS_COMPLETE = "8e42831b0174b4140ef182228d8045e392b9d0e699620011376f065325dd05d6"


def validate_inline_displacement(r, model_path=None):
    if "inlineDisplacement" not in r:
        return
    x = r["inlineDisplacement"]
    require(isinstance(x, dict) and set(x) == {"baseSha", "nodes"} and x["baseSha"] == r["sha"] and "rootMotion" not in r, "inline displacement identity")
    ns = x["nodes"]
    require(isinstance(ns, list) and 1 <= len(ns) <= 4 and all(isinstance(n,str) and 1 <= len(n) <= 120 for n in ns) and len(set(ns)) == len(ns), "inline displacement nodes")
    if model_path is not None:
        with model_path.open("rb") as f:
            f.seek(12)
            length, _ = struct.unpack("<II", f.read(8))
            doc = json.loads(f.read(length))
        nodes = doc["nodes"]
        parents = {}
        for i, node in enumerate(nodes):
            for child in node.get("children", []):
                require(type(child) is int and 0 <= child < len(nodes) and child != i and child not in parents, "invalid displacement ancestry")
                parents[child] = i
        ancestors = set()
        for skin in doc["skins"]:
            for joint in skin["joints"]:
                require(type(joint) is int and 0 <= joint < len(nodes), "invalid displacement joint")
                seen = {joint}
                while joint in parents:
                    joint = parents[joint]
                    require(joint not in seen, "cyclic displacement ancestry")
                    seen.add(joint)
                    ancestors.add(joint)
        translated = {c["target"].get("node") for a in doc.get("animations", []) for c in a["channels"] if c["target"].get("path") == "translation"}
        for name in ns:
            found = [i for i, node in enumerate(nodes) if node.get("name") == name]
            require(len(found) == 1 and found[0] in ancestors and found[0] in translated, "inline motion must be a unique animated ancestor of a skin joint: " + name)


def motion_static(path):
    with path.open("rb") as f:
        f.seek(12)
        n, _ = struct.unpack("<II", f.read(8))
        d = json.loads(f.read(n))
        f.read(8)
        accessors = set()
        for mesh in d["meshes"]:
            for prim in mesh["primitives"]:
                accessors.update(prim["attributes"].values())
                if "indices" in prim:
                    accessors.add(prim["indices"])
                for target in prim.get("targets", []):
                    accessors.update(target.values())
        for skin in d["skins"]:
            accessors.add(skin["inverseBindMatrices"])
        views = {d["accessors"][i]["bufferView"] for i in accessors}
        views.update(i["bufferView"] for i in d["images"])
        require(accessors == set(range(max(accessors)+1)) and views == set(range(max(views)+1)), "static payload prefix")
        d.pop("animations")
        d["accessors"] = d["accessors"][:max(accessors)+1]
        d["bufferViews"] = d["bufferViews"][:max(views)+1]
        length = max(v.get("byteOffset", 0)+v["byteLength"] for v in d["bufferViews"])
        d["buffers"][0]["byteLength"] = length
        return d, hashlib.sha256(f.read(length)).hexdigest()


def validate_motion_upgrade(r, root=None, old_asset=None):
    if "motionUpgrade" not in r:
        return
    u = r["motionUpgrade"]
    require(isinstance(u, dict) and set(u) == {"baseSha","sha","size","file","releaseTag","nodes"}, "motionUpgrade shape")
    require(r["id"] == "em013_00" and r["sha"] == u["baseSha"] == FATALIS_ORIGINAL and u["sha"] == FATALIS_COMPLETE, "motionUpgrade verified revision")
    require(isinstance(u["file"],str) and re.fullmatch(r"[A-Za-z0-9_-]{1,100}\.glb",u["file"]) and u["file"] != r["file"] and type(u["size"]) is int and 28 <= u["size"] <= 384*1024*1024, "motionUpgrade asset")
    require(isinstance(u["releaseTag"],str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}",u["releaseTag"]), "motionUpgrade release")
    require(u["nodes"] == ["MHW_RootMotion","MhBone_000"], "motionUpgrade verified root joints")
    require(all(m["kind"] in ("legacyFatalisEye", "legacyFatalisMesh") and m["baseSha"] == r["sha"] for m in r.get("mods",[])), "motionUpgrade legacy rig")
    if root is not None:
        q=asset(root,u)
        joints,_,_,clips=glb(q,camera_targets=r.get("cameraFollowTargets",{}).values())
        require(len(clips)==649 and set(u["nodes"]) <= set(joints), "motionUpgrade complete native animation")
        require(motion_static(old_asset)==motion_static(q), "motionUpgrade must preserve exact static geometry/skin/materials")


def validate_preview_scale(r, bones=None, animations=None):
    if "previewScale" not in r:
        return
    x = r["previewScale"]
    require(
        isinstance(x, dict) and set(x) == {"baseSha", "root", "clips"} and x["baseSha"] == r["sha"],
        "previewScale identity",
    )
    require(isinstance(x["root"], str) and 1 <= len(x["root"]) <= 120, "previewScale root")
    clips = x["clips"]
    require(
        isinstance(clips, list)
        and 1 <= len(clips) <= 32
        and all(isinstance(c, str) and 1 <= len(c) <= 120 for c in clips)
        and len(set(clips)) == len(clips),
        "previewScale clips",
    )
    if bones is not None:
        require(x["root"] in bones, "unknown previewScale bone")
    if animations is not None:
        require(set(clips) <= set(animations), "unknown previewScale animation")


def validate_preview_layers(r, bones=None, animations=None):
    layers = r.get("previewLayers", [])
    require(isinstance(layers, list) and len(layers) <= 32, "invalid previewLayers")
    seen = set()
    bases = set()

    def names(values, required=False):
        require(
            isinstance(values, list)
            and (not required or values)
            and len(values) <= 128
            and all(isinstance(x, str) and 1 <= len(x) <= 120 for x in values)
            and len(set(values)) == len(values),
            "invalid preview names",
        )
        return set(values)

    for layer in layers:
        require(isinstance(layer, dict), "invalid preview layer")
        base = layer.get("baseAnimation")
        require(isinstance(base, str) and 1 <= len(base) <= 120, "invalid preview base")
        clips = names(layer.get("clips", []), True)
        replace = names(layer.get("replaceNodes", []))
        add = names(layer.get("additiveRotationNodes", []))
        require((replace or add) and not replace & add and not seen & clips, "invalid preview mask")
        seen.update(clips)
        bases.add(base)
        if bones is not None:
            require((replace | add) <= set(bones), "unknown preview bones")
        if animations is not None:
            require((clips | {base}) <= set(animations), "unknown preview animations")
    require(not seen & bases, "preview base must be full-body")


def validate_gaze(r, bones=None):
    if "gazeLookUpDegrees" in r:
        n = r["gazeLookUpDegrees"]
        require(
            type(n) is int and 0 <= n <= 30 and isinstance(r.get("gazeHead"), dict),
            "gaze lift requires head profile and integer degrees 0..30",
        )
    # New clients prefer gazeNeckChain, old clients use gazeNeck. Validate
    # both independently so a shared joint name across versions is permitted
    # without admitting duplicates, eye/head aliases or malformed profiles.
    _validate_gaze_chain(r, bones, "gazeNeck")
    if "gazeNeckChain" in r:
        _validate_gaze_chain(r, bones, "gazeNeckChain")


def _validate_gaze_chain(r, bones, key):
    eyes = r.get("gazeEyes", [])
    require(isinstance(eyes, list) and len(eyes) <= 4, "invalid gazeEyes")
    head = r.get("gazeHead")
    require("gazeHead" not in r or isinstance(head, dict), "invalid gazeHead")
    necks = r.get(key, [])
    require(isinstance(necks, list) and len(necks) <= 4, "invalid " + key)
    require(
        not necks or (head is not None and (key == "gazeNeckChain" or eyes)),
        key + " requires head" + (" and eye profiles" if key == "gazeNeck" else " profile"),
    )
    joints = eyes + ([head] if head is not None else []) + necks
    seen = set()
    for joint in joints:
        cervical = any(joint is n for n in necks)
        head_like = joint is head or cervical
        require(isinstance(joint, dict), "invalid gaze joint")
        node = joint.get("node")
        axis = joint.get("forward")
        require(
            isinstance(node, str) and 1 <= len(node) <= 120 and node not in seen,
            "invalid or duplicate gaze joint",
        )
        require(
            isinstance(axis, list)
            and len(axis) == 3
            and all(type(x) in (int, float) and -1 <= x <= 1 for x in axis)
            and 0.25 <= sum(x * x for x in axis) <= 1.21,
            "invalid gaze forward axis",
        )
        degrees = joint.get("maxDegrees", 35 if head_like else 30)
        require(
            type(degrees) in (int, float) and 1 <= degrees <= (179 if head_like else 35),
            "invalid gaze maxDegrees",
        )
        fields = {"neutralForward", "neutralUp", "yaw", "pitch"}
        if cervical:
            share = joint.get("share", 0.35)
            require(
                type(share) in (int, float) and 0.05 <= share <= 0.5 and fields <= joint.keys(),
                "invalid uncalibrated neck follow",
            )
        if fields & joint.keys():
            require(fields <= joint.keys(), "incomplete directional gaze profile")
            f, u = joint["neutralForward"], joint["neutralUp"]
            axis_valid = (
                lambda a: isinstance(a, list)
                and len(a) == 3
                and all(type(x) in (int, float) and -1 <= x <= 1 for x in a)
                and 0.81 <= sum(x * x for x in a) <= 1.21
            )
            require(axis_valid(f) and axis_valid(u), "invalid gaze neutral axes")
            require(
                abs(sum(a * b for a, b in zip(f, u)))
                / (sum(x * x for x in f) * sum(x * x for x in u)) ** 0.5
                <= 0.10,
                "gaze neutral axes must be orthogonal",
            )
            for key, limit in [
                ("yaw", 179 if head_like else 35),
                ("pitch", 89.9 if head_like else 35),
            ]:
                bounds = joint[key]
                require(
                    isinstance(bounds, list)
                    and len(bounds) == 2
                    and all(type(x) in (int, float) for x in bounds)
                    and -limit <= bounds[0] <= 0 <= bounds[1] <= limit,
                    "invalid gaze directional range",
                )
        if bones is not None:
            require(node in bones, "unknown gaze joint")
        seen.add(node)


def validate_camera_targets(r, bones=None):
    targets = r.get("cameraFollowTargets", {})
    keys = set(
        [
            "head",
            "neck",
            "body",
            "waist",
            "hip",
            "tail",
            "leftWing",
            "rightWing",
            "leftArm",
            "rightArm",
            "leftLeg",
            "rightLeg",
            "leftFoot",
            "rightFoot",
            "leftClaw",
            "rightClaw",
        ]
    )
    require(
        isinstance(targets, dict) and targets.keys() <= keys,
        "unknown or invalid cameraFollowTargets",
    )
    seen = set()
    for part, node in targets.items():
        require(
            isinstance(node, str)
            and re.fullmatch(r"[A-Za-z0-9_.:| /-]{1,120}", node)
            and node.strip(),
            "bad camera follow node: " + part,
        )
        require(node not in seen, "duplicate camera follow node: " + node)
        if bones is not None:
            require(node in bones, "unknown camera follow skin joint: " + node)
        seen.add(node)


EM_ID = r"em[0-9]{3,5}_[a-z0-9]{1,20}"
SOURCE_ID = r"ch[0-9]{2,5}(?:_[a-z0-9]{1,20}){0,2}"


def expanded_forms(models):
    flat = []
    ids = set()
    files = set()
    for anchor in models:
        require(
            isinstance(anchor, dict) and re.fullmatch(EM_ID, anchor.get("id", "")),
            "top-level catalog row must be EM",
        )
        flat.append(anchor)
        if "sourceForms" not in anchor and "sourceFormPrimary" not in anchor:
            continue
        require("variantOf" not in anchor, "sourceForms are rooted in a standalone legacy anchor")
        rows = anchor.get("sourceForms")
        require(isinstance(rows, list) and 1 <= len(rows) <= 8, "source form count")
        group = {anchor["id"]}
        for r in rows:
            require(
                isinstance(r, dict)
                and not {"sourceForms", "sourceFormPrimary", "variantOf"} & r.keys(),
                "nested source form",
            )
            ident = r.get("id", "")
            require(isinstance(ident, str) and ident not in group, "duplicate source form")
            if re.fullmatch(SOURCE_ID, ident):
                require(
                    r.get("sourceId") == ident and "em" not in r, "true non-EM sourceId required"
                )
            else:
                require(
                    re.fullmatch(EM_ID, ident)
                    and r.get("em") == ident.split("_", 1)[0]
                    and "sourceId" not in r,
                    "invalid source form id",
                )
            group.add(ident)
            flat.append(r)
        require(
            anchor.get("sourceFormPrimary") in group,
            "representative must be a source family member",
        )
    require(len(flat) <= 256, "too many model entries")
    for r in flat:
        require(
            r.get("id") not in ids and r.get("file") not in files,
            "duplicate model id or full-model filename",
        )
        ids.add(r.get("id"))
        files.add(r.get("file"))
    return flat


DLC_GAME_LABELS = {
    "Monster Hunter Rise: Sunbreak",
    "Monster Hunter World: Iceborne",
    "怪物猎人：世界 冰原",
    "怪物猎人：世界：冰原",
    "怪物猎人：崛起 曙光",
    "怪物猎人：崛起 破晓",
    "怪物猎人：崛起：曙光",
    "怪物猎人：崛起：破晓"
}


def validate_game_labels(row):
    values = []
    if "game" in row:
        values.append(row["game"])
    if "games" in row:
        require(isinstance(row["games"], list), "games must be a list")
        require(all(isinstance(x, str) for x in row["games"]), "games entries must be strings")
        require(len(row["games"]) == len(set(row["games"])), "duplicate visible game label")
        values.extend(row["games"])
    require(all(isinstance(x, str) and x not in DLC_GAME_LABELS for x in values),
            "visible games must use the base work title, not an expansion label")


def validate_forms(models, full_catalog=False):
    by_id = {}
    for r in models:
        validate_game_labels(r)
        validate_appearance(r)
        validate_attachments(r)
        validate_no_shadow(r)
        validate_native_physics(r,r["sha"],"body_0000")
        validate_eye_visibility(r)
        validate_visibility_modes(r)
        validate_body_profiles(r, validate_appearance=validate_appearance)
        validate_gaze(r)
        validate_camera_targets(r)
        validate_preview_layers(r)
        validate_preview_scale(r)
        validate_inline_displacement(r)
        validate_fur_coverage(r)
        validate_godot_skin8(r)
        validate_motion_upgrade(r)
        validate_emission_inheritance(r.get("mods", []))
        for mode in r.get("mods", []):
            if "emissiveTint" in mode:
                rgb = mode["emissiveTint"]
                require(
                    mode.get("kind") == "mesh"
                    and isinstance(rgb, list)
                    and len(rgb) == 3
                    and all(type(x) in (int, float) and 0 <= x <= 1 for x in rgb)
                    and max(rgb) > 0,
                    "invalid emissiveTint",
                )
                require(
                    not mode.get("disableEmissive")
                    and "inheritEmissiveFrom" not in mode
                    and not mode.get("inheritSurfaceNodes"),
                    "emissiveTint material control conflict",
                )
            if "disableEmissive" in mode:
                require(
                    mode.get("kind") == "mesh" and type(mode["disableEmissive"]) is bool,
                    "disableEmissive must be a boolean on mesh modes",
                )
        ident = r["id"]
        require(ident not in by_id, "duplicate model id: " + ident)
        by_id[ident] = r
        if "variantOf" not in r:
            continue
        parent = r["variantOf"]
        require(
            isinstance(parent, str) and re.fullmatch(r"em[0-9]{3,5}_[a-z0-9]{1,20}", parent),
            "invalid variantOf",
        )
        require(
            parent != ident and parent.split("_", 1)[0] == r["em"],
            "variant must point to another same-EM model",
        )
    for r in models:
        if "variantOf" not in r:
            continue
        parent = by_id.get(r["variantOf"])
        if parent is None:
            require(not full_catalog, "variant parent not found: " + r["variantOf"])
            continue
        require(
            parent["em"] == r["em"] and "variantOf" not in parent,
            "variant parent must be a same-EM main row",
        )
        require(parent["file"] != r["file"], "full variants need distinct GLB filenames")


def validate_visibility_modes(r, names=None):
    if "visibilityModes" not in r:
        return
    modes = r["visibilityModes"]
    require(isinstance(modes, list) and len(modes) + len(r.get("mods", [])) <= 16, "visibility mode count")
    require(not {"bodyProfiles", "bodyConfiguration", "attachments", "bodyAttachments", "attachedSkins", "appearance"} & r.keys(), "visibility mode requires fixed base body")
    ids = set()
    reserved = set(r.get("hiddenNodes", []))
    eyes = r.get("eyeVisibility", {})
    reserved.update(eyes.get("openNodes", []))
    reserved.update(eyes.get("closedNodes", []))
    for m in r.get("mods", []):
        require(m["kind"] == "mesh", "visibility mode conflicts with legacy ownership")
        ids.add(m["id"])
        reserved.update(m.get("hideNodes", []))
        reserved.update(m.get("showNodes", []))
    for m in modes:
        require(isinstance(m, dict) and set(m) <= {"id", "title", "baseSha", "hideNodes", "defaultEnabled"}, "visibility fields")
        require(re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", m["id"]) and m["id"] not in ids, "visibility identity")
        ids.add(m["id"])
        require(isinstance(m["title"], str) and 0 < len(m["title"]) <= 48 and m["title"].strip(), "visibility title")
        require(m["baseSha"] == r["sha"], "visibility base SHA")
        require(type(m.get("defaultEnabled", False)) is bool, "visibility default")
        hide = m["hideNodes"]
        require(isinstance(hide, list) and 0 < len(hide) <= 128 and all(isinstance(x, str) and 0 < len(x) <= 120 and x.strip() for x in hide), "visibility hideNodes")
        require(len(set(hide)) == len(hide) and not set(hide) & reserved, "visibility ownership")
        if names is not None:
            require(set(hide) <= names.keys(), "unknown visibility renderable")
            require(set(names.keys()) - set(hide), "cannot hide all base renderables")
            print("  verified", m["title"], len(hide), "base-only hide")

def row(root, r):
    validate_appearance(r, root, asset)
    validate_attachments(r, root, asset, glb)
    validate_body_profiles(r, root, asset, glb, validate_appearance)
    validate_camera_targets(r)
    p = asset(root, r)
    if "physics" in r:
        validate_native_physics(r,r["sha"],"body_0000",root,physics_doc(p),independent_path=p)
    j, m, names, clips = glb(
        p,
        allow_palettes=not r.get("mods"),
        camera_targets=r.get("cameraFollowTargets", {}).values(),
    )
    print(r["id"], "bones", len(j), "animations", len(clips), "meshes", len(names))
    validate_no_shadow(r, names)
    validate_visibility_modes(r, names)
    validate_eye_visibility(r, p, names)
    if "iconFile" in r:
        icon = asset(root, r, "iconFile", "iconSize", "iconSha", 256 * 1024)
        validate_icon_png(icon)
    hidden = set(r.get("hiddenNodes", []))
    require(hidden <= names.keys(), "unknown hidden node")
    anchor = r.get("cameraAnchor", "")
    require(not anchor or anchor in j, "unknown camera anchor")
    default = r.get("defaultAnimation", "")
    require(not default or default in clips, "unknown default animation")
    validate_gaze(r, j)
    validate_camera_targets(r, j)
    validate_preview_layers(r, j, clips)
    validate_preview_scale(r, j, clips)
    validate_inline_displacement(r, p)
    validate_fur_coverage(r, p)
    validate_motion_upgrade(r, root, p)
    modes = set()
    for mode in r.get("mods", []):
        key = mode["id"]
        require(re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", key) and key not in modes, "mode id")
        modes.add(key)
        require(mode["baseSha"] == r["sha"], "mode base SHA")
        if mode["kind"] in ("legacyFatalisEye", "legacyFatalisMesh"):
            require(
                r["sha"] == "b194ac8d6d2b4572dd7ef3508211549a925594d6884e0e0b8348b84c300a2989",
                "legacy mode scope",
            )
            continue
        require(mode["kind"] == "mesh" and mode["jointCount"] == len(j), "mode kind/joint count")
        q = asset(root, mode, max_bytes=128 * 1024 * 1024)
        jj, mm, nn, aa = glb(q, overlay=True)
        require(
            jj == j and all(abs(x - y) <= 1e-5 for x, y in zip(m, mm)), "mod joint or bind mismatch"
        )
        require(not aa, "mod must not contain separate animations")
        show = mode["showNodes"]
        hide = mode.get("hideNodes", [])
        require(
            0 < len(show) <= 128 and len(set(show)) == len(show) and set(show) <= nn.keys(),
            "showNodes",
        )
        require(
            len(hide) <= 128 and set(hide) <= names.keys() and not set(hide) & hidden, "hideNodes"
        )
        print("  verified", mode["title"], len(show), "show", len(hide), "hide")
    validate_mode_pairs(r.get("mods", []))
    validate_godot_skin8(r, root)
    if "rootMotion" in r:
        x = r["rootMotion"]
        q = asset(root, x, max_bytes=20 * 1024 * 1024)
        require(x["baseSha"] == r["sha"], "VFM base SHA")
        with q.open("rb") as f:
            require(f.read(4) == b"VFM1", "VFM magic")
            n = struct.unpack(">H", f.read(2))[0]
            require(f.read(n).decode() == r["sha"], "VFM header SHA")
    print("PASS", r["id"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("entry")
    p.add_argument("assets", nargs="?")
    p.add_argument("--catalog-only", action="store_true")
    a = p.parse_args()
    obj = json.loads(Path(a.entry).read_text(encoding="utf8"))
    models = obj.get("models", [obj])
    if "models" in obj or not re.fullmatch(SOURCE_ID, obj.get("id", "")):
        models = expanded_forms(models)
    else:
        require(
            obj.get("sourceId") == obj.get("id")
            and not {"em", "variantOf", "sourceForms", "sourceFormPrimary"} & obj.keys(),
            "standalone source validation requires real non-EM sourceId",
        )
        require(not a.catalog_only, "standalone non-EM validation needs actual asset bytes")
    validate_forms(models, full_catalog="models" in obj)
    if a.catalog_only:
        print("PASS catalog model relationships", len(models))
    else:
        require(a.assets is not None, "assets directory required without --catalog-only")
        for r in models:
            row(Path(a.assets), r)

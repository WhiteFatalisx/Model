#!/usr/bin/env python3
"""Offline preflight for the public Valstrax catalog; no network or credentials."""
import argparse, hashlib, json, mmap, struct, re, math, zlib, zipfile
from pathlib import Path
from validate_appearance import validate_appearance
from validate_attachments import validate_attachments
from validate_body_profiles import validate_body_profiles, validate_no_shadow, validate_native_physics
from validate_attachments import doc as physics_doc
from validate_eye_visibility import validate_eye_visibility
from validate_fur_coverage import validate_fur_coverage
from validate_godot_skin8 import validate_godot_skin8
from validate_source_effect import validate_source_effect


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
                    "COLOR_1" not in attrs
                    and ("JOINTS_1" in attrs) == ("WEIGHTS_1" in attrs)
                    and not any(re.fullmatch(r"(?:JOINTS|WEIGHTS)_[0-9]+",key) and key not in {"JOINTS_0","JOINTS_1","WEIGHTS_0","WEIGHTS_1"} for key in attrs),
                    "unavailable mobile attribute or incomplete skin influence set",
                )
                vertex_count = j["accessors"][attrs["POSITION"]]["count"]
                require(type(vertex_count) is int and vertex_count > 0, "position count")
                def read_skin_accessor(key, components):
                    a = j["accessors"][attrs[key]]
                    v = j["bufferViews"][a["bufferView"]]
                    code = components.get(a["componentType"])
                    require(code and a["type"] == "VEC4" and a["count"] == vertex_count
                            and not a.get("sparse") and v["buffer"] == 0, "skin accessor")
                    if key.startswith("JOINTS"):
                        require(not a.get("normalized",False), "normalized joint indices")
                    else:
                        require((code == "f" and not a.get("normalized", False))
                                or (code != "f" and a.get("normalized") is True), "weight normalization")
                    fmt = "<4" + code
                    size = struct.calcsize(fmt)
                    stride = v.get("byteStride", size)
                    within = a.get("byteOffset", 0)
                    offset = start + v.get("byteOffset", 0) + within
                    require(size <= stride <= 252 and within >= 0 and offset >= start
                            and within + (vertex_count-1)*stride + size <= v["byteLength"]
                            and offset + (vertex_count-1)*stride+size <= len(b), "skin accessor bounds")
                    divisor = {"B":255.0,"H":65535.0}.get(code,1.0) if key.startswith("WEIGHTS") else 1.0
                    def value(k):
                        raw = struct.unpack_from(fmt,b,offset+k*stride)
                        return tuple(x/divisor for x in raw) if divisor != 1.0 else raw
                    return value
                sets = [0,1] if "JOINTS_1" in attrs else [0]
                pairs = [(read_skin_accessor(f"JOINTS_{i}",{5121:"B",5123:"H"}),
                          read_skin_accessor(f"WEIGHTS_{i}",{5121:"B",5123:"H",5126:"f"})) for i in sets]
                palette = skins[skin]["joints"]
                for k in range(vertex_count):
                    mass = 0.0
                    for read_joints, read_weights in pairs:
                        ji, ww = read_joints(k), read_weights(k)
                        require(all(0 <= x < palette_sizes[skin] for x in ji), "joint index outside assigned palette")
                        require(all(math.isfinite(x) and 0 <= x <= 1 for x in ww), "invalid skin weights")
                        mass += sum(ww)
                        if camera_desc and not all(x & camera_weighted for x in camera_desc.values()):
                            camera_weighted.update(palette[g] for g,weight in zip(ji,ww) if weight > 0)
                    require(abs(mass-1.0) <= 0.02, "skin weights must normalize across both sets")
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
FATALIS_FACE_ORIGINAL = "7def6b6cafd17d87688c7917ac6180177129266b6f4c2987430af3a94c101981"
FATALIS_FACE_COMPLETE = "6445839fffbcf3ff6a6fb58e2001377f3e8cbbe5c5fe5aacd5bc2d3056bb0847"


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
    require(r["id"] == "em013_00" and r["sha"] == u["baseSha"] and (r["sha"],u["sha"]) in {(FATALIS_ORIGINAL,FATALIS_COMPLETE),(FATALIS_FACE_ORIGINAL,FATALIS_FACE_COMPLETE)}, "motionUpgrade verified revision")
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


def validate_card_introduction(row):
    """Validate public Chinese translations and English names, not technical delivery notes."""
    banned = re.compile(r"完整体|完整模型|原版(?:骨骼)?动作|动作(?:数|数量|列表|库)|[0-9]+\s*(?:个|段)\s*(?:原版)?(?:骨骼)?动作|骨骼数|未(?:复现|移植|还原)|校验|修复(?:版|状态)|自发光参数|SHA-?256|(?:intact|complete)\s+model|(?:original|native|source)\s+(?:skeletal\s+)?(?:motions?|actions?)|motion\s+clips?|not\s+(?:simulated|reproduced|implemented)|real-time\s+(?:CTC|IK|physics)", re.I)
    for key in ("detail", "detailEn"):
        if key in row:
            text=row[key]
            require(isinstance(text,str) and len(text)<=100 and not banned.search(text),
                    f"{key} must contain only a Chinese translated name or English name, not technical details: {row.get('id','')}")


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


def validate_split_physics(row, root=None):
    split = row.get("motionSplit")
    if split is None:
        return
    require(isinstance(split,dict), "split revision object")
    with_physics = "physics" in split
    version=split.get("version")
    keys={"version","baseSha","sha","file","size","releaseTag"}
    optional={"physics"} if version==1 else {"physics","sourcePhysics","eyeVisibility","visibilityModes"}
    require(keys<=set(split)<=keys|optional and type(version) is int and version in (1,2)
            and split["baseSha"] == row["sha"] and split["sha"] != row["sha"]
            and re.fullmatch(r"[a-f0-9]{64}",split["sha"])
            and re.fullmatch(r"[A-Za-z0-9_-]{1,80}\.glb",split["file"])
            and split["file"]!=row["file"]
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}",split["releaseTag"])
            and type(split["size"]) is int and 28 <= split["size"] < row["size"],
            "split revision pin")
    require(not row.get("mods"),"split model feature compatibility")
    for field in ("appearance","attachments","attachedSkins","bodyProfiles","bodyAttachments","bodyConfiguration","nativePhysics",
                  "sourceEffect","sourceEffectPack","godotSkin8","skin8","inlineDisplacement",
                  "previewScale","furCoverage","motionUpgrade"):
        require(field not in row,"split incompatible feature: "+field)
    for field in ("eyeVisibility","visibilityModes"):
        require((field in row)==(field in split) and (version==2 or field not in row),"split explicit feature pin: "+field)
        if field in row:
            original=row[field]
            remapped=([{**m,"baseSha":split["sha"]} for m in original] if field=="visibilityModes"
                      else {**original,"baseSha":split["sha"]})
            require(split[field]==remapped,"split changed source feature: "+field)
            require(all(m["baseSha"]==row["sha"] for m in (original if field=="visibilityModes" else [original])),
                    "source feature identity: "+field)
    if version==1:
        require(("physics" in row)==with_physics,"legacy physics pin")
    else:
        require(not ("physics" in row and not with_physics) and
                ("sourcePhysics" in split)==(with_physics and "physics" not in row),"split physics evidence")
    if with_physics:
        source_ref=row.get("physics",split.get("sourcePhysics"))
        validate_native_physics({"physics":source_ref},row["sha"],"body_0000")
        validate_native_physics(split,split["sha"],"body_0000")
        require(split["physics"]["defaultEnabled"] == source_ref["defaultEnabled"],"split physics default must match")
    if root is None:
        return
    base=asset(root,split)
    full=asset(root,row)
    graph=physics_doc(base)
    original=physics_doc(full)
    index=graph.get("extras",{}).get("valstraxMotionSplit",{})
    require(index.get("version")==1 and index.get("sourceSha")==row["sha"]
            and not graph.get("animations") and graph["nodes"]==original["nodes"],
            "split physics source identity / node hierarchy")
    require(graph.get("materials")==original.get("materials") and graph.get("textures")==original.get("textures"),
            "split changed material or texture references")
    def digest_view(path,doc,index,within=0,span=None):
        view=doc["bufferViews"][index]
        with path.open("rb") as f:
            header=f.read(20);start=28+struct.unpack_from("<I",header,12)[0]
            count=view["byteLength"]-within if span is None else span
            require(0<=within and 0<count<=view["byteLength"]-within,"split static buffer span")
            f.seek(start+view.get("byteOffset",0)+within)
            b=f.read(count)
        require(len(b)==count,"split static buffer length")
        return hashlib.sha256(b).hexdigest()
    def acc_signature(path,doc,index):
        a=doc["accessors"][index];v=doc["bufferViews"][a["bufferView"]]
        require(not a.get("sparse"),"split physics sparse accessor requires dedicated audit")
        c={5120:1,5121:1,5122:2,5123:2,5125:4,5126:4}[a["componentType"]]
        typ=a["type"]
        if typ.startswith("MAT"):
            dim=int(typ[-1]);elem=dim*((dim*c+3)//4*4)
        else:elem=c*{"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4}[typ]
        size=(a["count"]-1)*v.get("byteStride",elem)+elem
        return ({k:x for k,x in a.items() if k not in ("bufferView","byteOffset")},
                digest_view(path,doc,a["bufferView"],a.get("byteOffset",0),size))
    def static_equal(old_i,new_i):
        require(acc_signature(full,original,old_i)==acc_signature(base,graph,new_i),"split changed static accessor")
    require(len(graph["meshes"])==len(original["meshes"]) and len(graph["skins"])==len(original["skins"])
            and len(graph.get("images",[]))==len(original.get("images",[])),"split static counts")
    for old,new in zip(original["skins"],graph["skins"]):
        require({k:v for k,v in old.items() if k!="inverseBindMatrices"}==
                {k:v for k,v in new.items() if k!="inverseBindMatrices"},"split skin hierarchy")
        static_equal(old["inverseBindMatrices"],new["inverseBindMatrices"])
    for old,new in zip(original["meshes"],graph["meshes"]):
        require({k:v for k,v in old.items() if k!="primitives"}==
                {k:v for k,v in new.items() if k!="primitives"} and len(old["primitives"])==len(new["primitives"]),
                "split mesh identity")
        for a,b in zip(old["primitives"],new["primitives"]):
            require({k:v for k,v in a.items() if k not in ("attributes","indices","targets")}==
                    {k:v for k,v in b.items() if k not in ("attributes","indices","targets")}
                    and a["attributes"].keys()==b["attributes"].keys()
                    and ("indices" in a)==("indices" in b),"split primitive mapping")
            for key in a["attributes"]:static_equal(a["attributes"][key],b["attributes"][key])
            if "indices" in a:static_equal(a["indices"],b["indices"])
            require(len(a.get("targets",[]))==len(b.get("targets",[])),"split morph target count")
            for at,bt in zip(a.get("targets",[]),b.get("targets",[])):
                require(at.keys()==bt.keys(),"split morph target mapping")
                for key in at:static_equal(at[key],bt[key])
    for old,new in zip(original.get("images",[]),graph.get("images",[])):
        require({k:v for k,v in old.items() if k!="bufferView"}=={k:v for k,v in new.items() if k!="bufferView"}
                and digest_view(full,original,old["bufferView"])==digest_view(base,graph,new["bufferView"]),
                "split changed embedded image")
    clips=index.get("clips",[])
    require([c["name"] for c in clips]==[c["name"] for c in original.get("animations",[])],
            "split clip names/order")
    targets={ch["target"]["node"] for clip in original["animations"] for ch in clip["channels"]}
    require(isinstance(index.get("nodes"),list) and len(index["nodes"])==len(targets)
            and set(index["nodes"])==targets,"split target union differs from source")
    if with_physics:
        source_ref=row.get("physics",split.get("sourcePhysics"))
        def read_physics(ref):
            with (root/ref["file"]).open("rb") as f:raw=f.read(65537)
            require(len(raw)==ref["size"] and hashlib.sha256(raw).hexdigest()==ref["sha"],"physics evidence SHA/size")
            return json.loads(raw)
        original_config=read_physics(source_ref)
        split_config=read_physics(split["physics"])
        expected={**original_config,"assetSha":split["sha"]}
        if version==2:
            require("splitSourceSha" not in original_config and original_config["assetSha"]==row["sha"],"source physics identity")
            expected["splitSourceSha"]=row["sha"]
        require(expected==split_config,"split physics config is not an exact re-pin")
        # Static rig, hierarchy, rest lengths, gravity, damping and bounds checked
        # independently; VSM tracks are authenticated below and at playback.
        validate_native_physics(split,split["sha"],"body_0000",root,graph,independent_path=base)
        if version==1:
            require(not split_config.get("allowAnimatedSourceReference") and not split_config.get("allowConstantAuthored"),
                    "legacy split physics authored policy")
            target_names={graph["nodes"][i].get("name") for i in targets}
            driven={j for c in split_config["chains"] for j in c["joints"][:-1]}
            require(not driven & target_names,"split physics targets authored animation")
    def source_span(f,doc,accessor_index,components):
        a=doc["accessors"][accessor_index];v=doc["bufferViews"][a["bufferView"]]
        require(a["componentType"]==5126 and a["type"]=={1:"SCALAR",3:"VEC3",4:"VEC4"}[components] and
                not a.get("sparse") and not a.get("normalized"),"split source accessor type")
        count=a["count"];stride=v.get("byteStride",components*4);within=a.get("byteOffset",0)
        size=(count-1)*stride+components*4
        require(v["buffer"]==0 and 0<count<=200000 and components*4<=stride<=252 and
                0<=within and within+size<=v["byteLength"],"split source accessor span")
        f.seek(12);start=28+struct.unpack("<I",f.read(4))[0]
        f.seek(start+v.get("byteOffset",0)+within);payload=f.read(size)
        require(len(payload)==size,"short source motion span")
        return count,stride,size,payload
    cursor=0
    for group in index.get("groups",[]):
        name=group["file"];length=group["size"];count=group["count"]
        require(re.fullmatch(r"[A-Za-z0-9_-]{1,100}\.zip",name) and group["start"]==cursor
                and 0<count<=32 and cursor+count<=len(clips) and 0<length<=32*1024*1024,
                "split motion group range")
        p=root/name
        require(p.is_file() and p.stat().st_size==length,"split motion group length")
        with p.open("rb") as f:require(hashlib.file_digest(f,"sha256").hexdigest()==group["sha"],"split motion group SHA")
        with zipfile.ZipFile(p) as z:
            require(z.namelist()==[c["file"] for c in clips[cursor:cursor+count]],"split motion group contents")
            for ci,c in enumerate(clips[cursor:cursor+count],cursor):
                b=z.read(c["file"])
                require(len(b)==c["size"] and hashlib.sha256(b).hexdigest()==c["sha"],"split clip bytes")
                magic,rows=struct.unpack_from("<4sI",b)
                require(magic==b'VSM1' and rows==10*c["tracks"] and len(b)>=8+4*rows,"split clip header")
                descriptors=list(struct.iter_unpack("<10i",b[8:8+rows*4]))
                channels=original["animations"][ci]["channels"]
                require(len(channels)==len(descriptors),"split clip track count")
                digest=hashlib.sha256();seen=set();key_count=0;duration=0.0
                with full.open("rb") as source:
                    for item,channel in zip(descriptors,channels):
                        node,kind,step,ta,n,tstride,tspan,va,vstride,vspan=item
                        target=channel["target"];sampler=original["animations"][ci]["samplers"][channel["sampler"]]
                        expected_kind={"translation":1,"rotation":2,"scale":3}[target["path"]]
                        interp=sampler.get("interpolation","LINEAR")
                        require(node==target["node"] and kind==expected_kind and interp in ("LINEAR","STEP") and
                                step==int(interp=="STEP"),"split clip target/interpolation")
                        t=source_span(source,original,sampler["input"],1)
                        v=source_span(source,original,sampler["output"],4 if kind==2 else 3)
                        require((n,tstride,tspan)==t[:3] and (n,vstride,vspan)==v[:3] and
                                ta>=8+rows*4 and va>=8+rows*4 and ta+tspan<=len(b) and va+vspan<=len(b) and
                                b[ta:ta+tspan]==t[3] and b[va:va+vspan]==v[3],"split changed source motion bytes")
                        for off,span in ((ta,tspan),(va,vspan)):
                            if (off,span) not in seen:
                                digest.update(b[off:off+span]);seen.add((off,span))
                        key_count+=n;duration=max(duration,struct.unpack_from("<f",b,ta+(n-1)*tstride)[0])
                require(key_count==c["keys"] and abs(duration-c["length"])<=1e-6 and digest.hexdigest()==c["spanSha"],
                        "split clip key count/duration/source digest")
        cursor+=count
    require(cursor==len(clips),"split motion group coverage")


def validate_forms(models, full_catalog=False):
    by_id = {}
    for r in models:
        validate_game_labels(r)
        validate_card_introduction(r)
        validate_appearance(r)
        validate_attachments(r)
        validate_no_shadow(r)
        validate_native_physics(r,r["sha"],"body_0000")
        validate_split_physics(r)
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
        validate_source_effect(r)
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
    validate_split_physics(r,root)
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
    validate_source_effect(r, root)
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

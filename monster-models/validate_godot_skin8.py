"""Validate optional VSK8 revision references without enabling them."""
import hashlib
import json
import re
import struct
import zlib

MIB = 1024 * 1024
SHA = r"[0-9a-f]{64}"
TAG = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}"
FILE = r"[A-Za-z0-9_-]{1,100}\.vsk8"


def require(ok, msg):
    if not ok:
        raise ValueError("godotSkin8: " + msg)


def match(x, pattern):
    return isinstance(x, str) and re.fullmatch(pattern, x) is not None


def integer(x, lo, hi):
    return type(x) is int and lo <= x <= hi


def validate_godot_skin8(row, root=None):
    if "godotSkin8" not in row:
        return
    config = row["godotSkin8"]
    require(isinstance(config, dict) and set(config) == {"schema", "assets"}
            and type(config["schema"]) is int and config["schema"] == 1, "schema")
    assets = config["assets"]
    require(isinstance(assets, list) and 1 <= len(assets) <= 17, "asset count")
    sources = {(row["sha"], row["size"])}
    for mode in row.get("mods", []):
        if mode.get("kind") == "mesh" and mode.get("baseSha") == row["sha"]:
            if match(mode.get("sha"), SHA) and integer(mode.get("size"), 28, 128 * MIB):
                sources.add((mode["sha"], mode["size"]))
    seen, targets, files, side_shas = set(), set(), set(), set()
    for ref in assets:
        require(isinstance(ref, dict) and set(ref) == {
            "sourceSha", "sourceSize", "sidecar", "targetSha", "targetSize"
        }, "asset keys")
        src, size, dst, target_size = (ref[key] for key in
            ("sourceSha", "sourceSize", "targetSha", "targetSize"))
        require(match(src, SHA) and integer(size, 28, 384 * MIB)
                and (src, size) in sources and src not in seen, "unverified or duplicate source")
        require(match(dst, SHA) and dst != src and dst not in targets
                and dst not in {a for a, _ in sources}
                and integer(target_size, size + 1, 384 * MIB), "target identity or size")
        seen.add(src)
        targets.add(dst)
        side = ref["sidecar"]
        require(isinstance(side, dict) and set(side) == {"file", "size", "sha", "releaseTag"},
                "sidecar keys")
        require(match(side["file"], FILE) and match(side["releaseTag"], TAG)
                and match(side["sha"], SHA) and integer(side["size"], 12, 16 * MIB),
                "sidecar filename, metadata or size")
        file_key = (side["releaseTag"], side["file"])
        require(file_key not in files and side["sha"] not in side_shas, "duplicate sidecar")
        files.add(file_key)
        side_shas.add(side["sha"])
        if root is not None:
            check_sidecar(root, ref)


def unique_keys(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, "duplicate manifest key")
        out[key] = value
    return out


def check_sidecar(root, ref):
    side = ref["sidecar"]
    path = root / side["file"]
    require(path.is_file() and path.resolve().parent == root.resolve()
            and path.stat().st_size == side["size"], "missing sidecar or size mismatch")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == side["sha"], "sidecar SHA mismatch")
    magic, ml, zl = struct.unpack_from("<4sII", raw)
    require(magic == b"VSK8" and integer(ml, 1, MIB)
            and integer(zl, 1, 16 * MIB) and len(raw) == 12 + ml + zl, "sidecar header")
    m = json.loads(raw[12:12+ml].decode("utf8"), object_pairs_hook=unique_keys)
    require(isinstance(m, dict) and type(m.get("schema")) is int and m["schema"] == 1
            and type(m.get("joints")) is int and m["joints"] == 8
            and m.get("joints_type") == "uint8" and m.get("weights_type") == "float32le"
            and m.get("encoding") == "zlib", "manifest format")
    require(m.get("source_sha256") == ref["sourceSha"]
            and m.get("target_sha256") == ref["targetSha"], "manifest source/target pins")
    expected = m.get("raw_bytes")
    require(integer(expected, 1, 64 * MIB) and match(m.get("payload_sha256"), SHA),
            "payload limits")
    decoder = zlib.decompressobj()
    payload = decoder.decompress(raw[12+ml:], expected + 1)
    require(len(payload) == expected and decoder.eof and not decoder.unused_data
            and not decoder.unconsumed_tail
            and hashlib.sha256(payload).hexdigest() == m["payload_sha256"],
            "payload integrity")

import copy
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import zlib
import split_catalog as c
from validate_godot_skin8 import validate_godot_skin8

root = Path(sys.argv[1])
data = c.verify(root)
row = copy.deepcopy(data["models"][0])
asset = {"sourceSha":row["sha"],"sourceSize":row["size"],
         "sidecar":{"file":"fixture.vsk8","size":100,"sha":"1"*64,"releaseTag":"fixture"},
         "targetSha":"2"*64,"targetSize":row["size"]+4096}
row["godotSkin8"] = {"schema":1,"assets":[asset]}
validate_godot_skin8(row)
assert "godotSkin8" not in c.summary(row)
assert c.feature(row)["godotSkin8"] == row["godotSkin8"]
assert c.merge_row(c.summary(row), c.feature(row)) == row
with tempfile.TemporaryDirectory() as t:
    doc = copy.deepcopy(data)
    doc["models"][0] = row
    c.split(doc, Path(t))
    assert c.verify(Path(t)) == doc
def reject(label, mutate):
    changed = copy.deepcopy(row)
    mutate(changed,changed["godotSkin8"]["assets"][0])
    try:
        validate_godot_skin8(changed)
    except (ValueError, KeyError, TypeError):
        print(label,"PASS")
    else:
        raise AssertionError(label)

reject("unknown source",lambda r,a:a.update(sourceSha="3"*64))
reject("source size",lambda r,a:a.update(sourceSize=a["sourceSize"]+1))
reject("target not derived",lambda r,a:a.update(targetSha=a["sourceSha"]))
reject("target too small",lambda r,a:a.update(targetSize=a["sourceSize"]))
reject("target too large",lambda r,a:a.update(targetSize=384*1024*1024+1))
reject("sidecar traversal",lambda r,a:a["sidecar"].update(file="../a.vsk8"))
reject("sidecar wrong extension",lambda r,a:a["sidecar"].update(file="a.zip"))
reject("sidecar bad release",lambda r,a:a["sidecar"].update(releaseTag="../foo"))
reject("sidecar too large",lambda r,a:a["sidecar"].update(size=16*1024*1024+1))
reject("sidecar invalid digest",lambda r,a:a["sidecar"].update(sha="z"*64))
reject("duplicate source",lambda r,a:r["godotSkin8"]["assets"].append(copy.deepcopy(a)))
reject("bool size",lambda r,a:a["sidecar"].update(size=True))
reject("unknown schema key",lambda r,a:r["godotSkin8"].update(extra=True))
reject("unknown ref key",lambda r,a:a.update(url="https://example.invalid/x"))
mod = {"kind":"mesh","baseSha":row["sha"],"sha":"4"*64,"size":10000}
native = copy.deepcopy(row)
native["mods"] = [mod]
native["godotSkin8"]["assets"][0].update(sourceSha=mod["sha"],sourceSize=mod["size"],targetSize=mod["size"]+100)
validate_godot_skin8(native)
native["mods"][0]["kind"]="legacyFatalisMesh"
try: validate_godot_skin8(native)
except ValueError:print("legacy cannot source eight-weight cache PASS")
else:raise AssertionError("legacy source")
with tempfile.TemporaryDirectory() as t:
    t=Path(t)
    raw=b"fixture"
    meta={"schema":1,"joints":8,"joints_type":"uint8","weights_type":"float32le",
          "encoding":"zlib","source_sha256":asset["sourceSha"],"target_sha256":asset["targetSha"],
          "raw_bytes":len(raw),"payload_sha256":hashlib.sha256(raw).hexdigest()}
    def install():
        m=json.dumps(meta).encode();z=zlib.compress(raw)
        b=struct.pack("<4sII",b"VSK8",len(m),len(z))+m+z
        (t/asset["sidecar"]["file"]).write_bytes(b)
        asset["sidecar"].update(size=len(b),sha=hashlib.sha256(b).hexdigest())
    install()
    validate_godot_skin8(row,t)
    meta["source_sha256"]="5"*64; install()
    try: validate_godot_skin8(row,t)
    except ValueError:print("sidecar manifest pin mismatch PASS")
    else:raise AssertionError("manifest pin")
print("feature-only roundtrip, existing catalog, mesh source and sidecar integrity cases PASS")

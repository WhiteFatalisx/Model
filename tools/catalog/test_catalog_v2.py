import copy, json, pathlib, tempfile, shutil, sys
import split_catalog as c

P = pathlib.Path(sys.argv[1])
d = c.verify(P)


def reject(name, fn):
    try:
        fn()
    except (ValueError, KeyError, TypeError, OSError):
        print(name, "PASS")
    else:
        raise AssertionError(name)


i = json.loads((P / "catalog/info/em1164.json").read_text())["models"][0]
f = json.loads((P / "catalog/features/em1164.json").read_text())["models"][0]
assert c.merge_row(i, f) == next(r for r in d["models"] if r["id"] == "em1164_50")
for name, mutate in [
    ("identity", lambda x: x.update(id="em999_00")),
    ("asset SHA", lambda x: x.update(sha="0" * 64)),
    ("overlap", lambda x: x.update(title="invalid")),
    ("missing child", lambda x: x["sourceForms"].pop()),
    ("swap children", lambda x: x["sourceForms"].reverse()),
    ("child SHA", lambda x: x["sourceForms"][0].update(sha="0" * 64)),
    ("extra child", lambda x: x["sourceForms"].append(copy.deepcopy(x["sourceForms"][0]))),
]:
    q = copy.deepcopy(f)
    mutate(q)
    reject(name, lambda q=q: c.merge_row(i, q))
bad = copy.deepcopy(i)
bad["mods"] = []
reject("features in information", lambda: c.merge_row(bad, f))
reject("duplicate JSON keys", lambda: c.decode(b'{"id":"x","id":"y"}'))
with tempfile.TemporaryDirectory() as t:
    t = pathlib.Path(t)
    shutil.copytree(P, t / "a")
    a = t / "a"
    bad = a / "catalog/features/em1164.json"
    b = bad.read_bytes()
    bad.write_bytes(b + b"\n")
    reject("tampered partition bytes", lambda: c.verify(a))
    bad.write_bytes(b)
    (a / "catalog/info/em1164.json").unlink()
    reject("missing partition", lambda: c.assemble(a))
    shutil.rmtree(a)
    shutil.copytree(P, a)
    # New field retained without knowing the field's schema.
    fp = a / "catalog/features/em1164.json"
    doc = json.loads(fp.read_text())
    doc["models"][0]["futureFeature"] = {"custom": True}
    fp.write_text(json.dumps(doc))
    edited = c.assemble(a)
    assert next(r for r in edited["models"] if r["id"] == "em1164_50")["futureFeature"] == {
        "custom": True
    }
    c.split(edited, t / "b")
    assert c.verify(t / "b") == edited
    # New canonical EM pair is discovered; it never enters real release fixture.
    row = copy.deepcopy(d["models"][0])
    row.pop("variantOf", None)
    row["id"] = "em999_00"
    row["em"] = "em999"
    row["file"] = "Fixture_Only.glb"
    row.pop("sourceForms", None)
    row.pop("sourceFormPrimary", None)
    (a / "catalog/info/em999.json").write_bytes(c.group_bytes([row], "info"))
    (a / "catalog/features/em999.json").write_bytes(c.group_bytes([row], "features"))
    newer = c.assemble(a)
    assert any(r["id"] == "em999_00" for r in newer["models"])
    c.split(newer, t / "c")
    assert c.verify(t / "c") == newer
    # Removing both canonical files regenerates without stale derived group.
    (a / "catalog/info/em999.json").unlink()
    (a / "catalog/features/em999.json").unlink()
    c.split(c.assemble(a), t / "c")
    assert not (t / "c/catalog/groups/em999.json").exists()
    c.verify(t / "c")
print("all strict negative cases, unknown-field round trip, added/removed EM group PASS")

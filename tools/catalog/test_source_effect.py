"""Regression of current source-effect manifest and ZIP pins."""
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/"monster-models"))
from validate_source_effect import validate_source_effect
from validate_submission import validate_card_introduction, validate_split_physics


def sha(b):
    return hashlib.sha256(b).hexdigest()

def pin(p):
    b=p.read_bytes()
    return {"file":p.name,"size":len(b),"sha":sha(b),"releaseTag":"sample"}


class CurrentRulesTests(unittest.TestCase):
    def test_source_effect(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            b=b'{"schema":1}'
            member={"path":"source_state.json","size":len(b),"sha":sha(b)}
            pack=root/"pack.zip"
            with zipfile.ZipFile(pack,"w") as z:z.writestr(member["path"],b)
            idx=root/"index.json"
            data={"schema":1,"manifest":member,"packs":[{"asset":pin(pack),"entries":[member]}]}
            idx.write_text(json.dumps(data))
            row={"sha":"a"*64,"sourceEffect":{"schema":1,"baseSha":"a"*64,"index":pin(idx),"previewEnergyScale":.001}}
            validate_source_effect(row,root)
            data["packs"][0]["entries"][0]["path"]="../source_state.json"
            idx.write_text(json.dumps(data));row["sourceEffect"]["index"]=pin(idx)
            with self.assertRaises(ValueError):validate_source_effect(row,root)
    def test_intro_and_split(self):
        validate_card_introduction({"id":"em080_00","detail":"斩龙","detailEn":"Glavenus"})
        with self.assertRaises(ValueError):validate_card_introduction({"id":"em080_00","detail":"完整体 · 382 个原版动作"})
        row={"sha":"a"*64,"size":100,"file":"base.glb","mods":[],"motionSplit":{"version":1,"baseSha":"a"*64,"sha":"b"*64,"file":"split.glb","size":50,"releaseTag":"test"}}
        validate_split_physics(row)
        row["motionSplit"]["baseSha"]="c"*64
        with self.assertRaises(ValueError):validate_split_physics(row)


if __name__=="__main__":
    unittest.main()

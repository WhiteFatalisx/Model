"""Regression: an auxiliary bone weighted only in set 1 must be detected."""
import json
import pathlib
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "monster-models"))
from validate_body_profiles import weighted


class SkinInfluenceAuditTests(unittest.TestCase):
    def test_second_set_positive_weight(self):
        raw_views = [struct.pack("<3f", 0, 0, 0), bytes([0,0,0,0]), struct.pack("<4f", .75,0,0,0), bytes([1,0,0,0]), struct.pack("<4f", .25,0,0,0)]
        views = []
        raw = bytearray()
        for part in raw_views:
            views.append({"buffer":0,"byteOffset":len(raw),"byteLength":len(part)})
            raw.extend(part)
        types = [5126,5121,5126,5121,5126]
        accessors = [{"bufferView":i,"componentType":t,"type":"VEC3" if i==0 else "VEC4","count":1}
                     for i,t in enumerate(types)]
        attrs={"POSITION":0,"JOINTS_0":1,"WEIGHTS_0":2,"JOINTS_1":3,"WEIGHTS_1":4}
        doc={"nodes":[{"name":"base"},{"name":"aux"},{"name":"body","skin":0,"mesh":0}],
             "skins":[{"joints":[0,1]}],"meshes":[{"primitives":[{"attributes":attrs}]}],
             "bufferViews":views,"accessors":accessors}
        js=json.dumps(doc).encode();js+=b" "*((-len(js))%4)
        binary=struct.pack("<4sIIII",b"glTF",2,28+len(js)+len(raw),len(js),0x4e4f534a)+js+struct.pack("<II",len(raw),0x004e4942)+raw
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)/"shape.glb";p.write_bytes(binary)
            self.assertEqual(weighted(p,doc,["body"]),{"base","aux"})
            del attrs["WEIGHTS_1"]
            with self.assertRaises(ValueError):weighted(p,doc,["body"])


if __name__ == "__main__":
    unittest.main()

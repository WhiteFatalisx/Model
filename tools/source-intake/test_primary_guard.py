import unittest
from source_primary_guard import source_select,verify_doc
import tempfile,pathlib,struct
class GuardTests(unittest.TestCase):
    def test_source_main_vs_trace_and_tail(self):
        with tempfile.TemporaryDirectory()as tmp:
            base=pathlib.Path(tmp)
            real=base/'em026'/'00'/'mod';real.mkdir(parents=True)
            d=bytearray(256);d[:4]=b'MOD\0';struct.pack_into('<HHHH',d,4,237,181,1,1);struct.pack_into('<Q',d,64,128);d[128:128+len(b'Ch_EM026_Mt__3')]=b'Ch_EM026_Mt__3'
            (real/'em026_00.mod3').write_bytes(d)
            (real/'em026_00_tail.mod3').write_bytes(d)
            trace=base/'em026'/'00'/'trace'/'mod';trace.mkdir(parents=True);(trace/'em026_00_tr00.mod3').write_bytes(d)
            s=source_select(base,'em026/00/mod/em026_00.mod3','em026_00','world')
            self.assertEqual(s['sourceJointCount'],181)
            for p in ['em026/00/mod/em026_00_tail.mod3','em026/00/trace/mod/em026_00_tr00.mod3','../invalid.mod3']:
                with self.assertRaises(ValueError):source_select(base,p,'em026_00','world')
    def test_observed_wrong_trace_shape(self):
        source={"identity":"em026_00","game":"world","sourceJointCount":181,"sourceMaterials":["Ch_EM026_Mt__3","Ch_EM026_Mt__2"]}
        # Fixture reproduces actual observed exported Trace evidence: 0 joints, one trace material, motion bank names.
        observed={"skins":[{"joints":[]}],"nodes":[{"mesh":i,"skin":0}for i in range(11)],"materials":[{"name":"Ch_Trace_Mt__2"}],"meshes":[{"primitives":[{"attributes":{"POSITION":0,"JOINTS_0":1,"WEIGHTS_0":2}}]}for _ in range(11)],"animations":[{"name":"em026_00#0"}]}
        r=verify_doc(observed,source)
        self.assertEqual(r["status"],"REJECT");self.assertTrue(any("zero-joint" in f for f in r["failures"]))
    def test_valid_identity_shape_and_foreign_motion(self):
        source={"identity":"em026_00","game":"world","sourceJointCount":181,"sourceMaterials":["Ch_EM026_Mt__3"]}
        valid={"skins":[{"joints":list(range(181))}],"nodes":[{}for _ in range(181)]+[{"mesh":0,"skin":0}],"materials":[{"name":"Ch_EM026_Mt__3"}],"meshes":[{"primitives":[{"attributes":{"POSITION":0,"JOINTS_0":1,"WEIGHTS_0":2}}]}],"animations":[{"name":"em026_00#1"}]}
        self.assertEqual(verify_doc(valid,source)["status"],"PASS_PRIMARY_IDENTITY")
        valid["animations"].append({"name":"em027_00#1"})
        self.assertEqual(verify_doc(valid,source)["status"],"REJECT")
        valid["animations"].pop()
        valid["meshes"][0]["primitives"][0]["attributes"]["COLOR_1"]=3
        self.assertEqual(verify_doc(valid,source)["status"],"REJECT")
    def test_eight_weights_and_multi_palette(self):
        source={"identity":"em080_01","game":"world","sourceJointCount":4}
        attrs={"POSITION":0,"JOINTS_0":1,"WEIGHTS_0":2,"JOINTS_1":3,"WEIGHTS_1":4}
        graph={"skins":[{"joints":[0,1,2]},{"joints":[1,2,3]}],"nodes":[{} for _ in range(4)]+[{"mesh":0,"skin":0},{"mesh":0,"skin":1}],"meshes":[{"primitives":[{"attributes":attrs}]}]}
        self.assertEqual(verify_doc(graph,source)["status"],"PASS_PRIMARY_IDENTITY")
        del attrs["WEIGHTS_1"]
        self.assertEqual(verify_doc(graph,source)["status"],"REJECT")
        attrs["WEIGHTS_1"]=4;attrs["JOINTS_2"]=5;attrs["WEIGHTS_2"]=6
        self.assertEqual(verify_doc(graph,source)["status"],"REJECT")
if __name__=='__main__':unittest.main()

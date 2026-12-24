import unittest,tempfile,pathlib,zipfile,struct,json
from source_intake import scan,verify,SCHEMA,motlist,public_trace
class IntakeTests(unittest.TestCase):
 def test_exact_stage_and_verify(self):
  with tempfile.TemporaryDirectory()as tmp:
   p=pathlib.Path(tmp);z=p/'src.zip'
   with zipfile.ZipFile(z,'w')as f:
    f.writestr('em001/00/data/unknown.user.2',b'\x00\x12opaque')
    f.writestr('em002/00/ignored.tex',b'not selected')
   out=p/'staged';m=scan(z,['em001'],'rise','em001',out)
   self.assertEqual(m['fileCount'],1);self.assertEqual(verify(m,out),1)
   self.assertEqual((out/'em001/00/data/unknown.user.2').read_bytes(),b'\x00\x12opaque')
   with self.assertRaises(ValueError):scan(z,['em001'],'rise','em001',out)
   (out/'em001/00/data/unknown.user.2').write_bytes(b'\x00\x12changed')
   with self.assertRaises(ValueError):verify(m,out)
 def test_archive_path_and_case_collision(self):
  with tempfile.TemporaryDirectory()as tmp:
   p=pathlib.Path(tmp);z=p/'bad.zip'
   with zipfile.ZipFile(z,'w')as f:f.writestr('../escape.bin',b'bad')
   with self.assertRaises(ValueError):scan(z,[],'world','em001',p/'out')
   with zipfile.ZipFile(z,'w')as f:
    f.writestr('em001/a.bin',b'a');f.writestr('EM001/A.BIN',b'b')
   with self.assertRaises(ValueError):scan(z,[],'world','em001')
   self.assertFalse((p/'escape.bin').exists())
 def test_pointer_alias_and_opaque_mtree(self):
  d=bytearray(256);struct.pack_into('<I4s',d,0,528,b'mlst');struct.pack_into('<Q',d,16,80);struct.pack_into('<I',d,48,3)
  struct.pack_into('<3Q',d,80,112,112,240);struct.pack_into('<I4s',d,112,495,b'mot ');struct.pack_into('<f',d,208,12.0);struct.pack_into('<I',d,232,60);struct.pack_into('<I4s',d,240,14,b'mtre')
  m=motlist(d);self.assertEqual(m['slots'][1]['aliasOfSlot'],0);self.assertEqual(m['slots'][2]['recordTypeRaw'],'mtre');self.assertNotIn('frameCountRaw',m['slots'][2])
 def test_public_allowlist(self):
  source=dict(schema=SCHEMA,game='world',model='em001',fileCount=1,totalBytes=123,countsByCategory={'other-source':1},files=[{'path':'DO_NOT_PUBLISH/path','rawHex':'deadbeef'}])
  report=dict(schema='valstrax.private-glb-trace-audit/1',glbSha256='a'*64,glbBytes=123,nodeCount=1,meshCount=1,skinCount=1,animationCount=1,mappedAnimations=[{'private':'DO_NOT_PUBLISH'}],unmappedAnimations=[],unreferencedLmtSlots=[],sourceEyeOverlayCandidates=[])
  plan=dict(rootMotion='unknown',geometry='unknown',physics='unknown',units='unknown',sourceBasis='unresolved',privateSourceManifestSha256='b'*64)
  out=json.dumps(public_trace(source,report,plan))
  self.assertNotIn('DO_NOT_PUBLISH',out);self.assertNotIn('deadbeef',out)
if __name__=='__main__':unittest.main()

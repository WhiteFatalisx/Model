"""Synthetic fixture with exact eyes, hide-only form and two secondary-chain clips."""
import json, math, hashlib, sys, unittest, tempfile, shutil, zipfile
from pathlib import Path
from split_glb import write_glb, sha
from build_feature_split import convert
def fixture(directory):
    source=directory/"source.glb";row=directory/"row.json";physics=directory/"physics.json"
    data=bytearray();views=[];acc=[]
    import struct
    def a(values,fmt,typ,count,component=5126,**kw):
        data.extend(b"\0"*(-len(data)%4));off=len(data);data.extend(struct.pack("<"+fmt*len(values),*values))
        views.append(dict(buffer=0,byteOffset=off,byteLength=len(data)-off))
        acc.append(dict(bufferView=len(views)-1,componentType=component,count=count,type=typ,**kw));return len(acc)-1
    pos=a([0,0,0,1,0,0,0,0,1],"f","VEC3",3,min=[0,0,0],max=[1,0,1])
    joints=a([1,0,0,0]*3,"H","VEC4",3,5123);weights=a([1,0,0,0]*3,"f","VEC4",3)
    indices=a([0,1,2],"H","SCALAR",3,5123)
    identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]
    one=identity.copy();one[13]=-1
    two=identity.copy();two[13]=-2
    ibm=a(identity+one+two,"f","MAT4",3)
    n=720;ts=[i/(n-1) for i in range(n)]
    t=a(ts,"f","SCALAR",n,min=[0],max=[1])
    rotation=a([v for i in range(n) for v in (0,0,math.sin(i/n*.1),math.cos(i/n*.1))],"f","VEC4",n)
    trans=a([v for i in range(n) for v in (0,1+i/n,0)],"f","VEC3",n)
    nodes=[dict(name="Anchor",children=[1]),dict(name="Chain",translation=[0,1,0],children=[2]),dict(name="Tip",translation=[0,1,0])]
    meshes=[]
    for name in ("Body","EyeOpen","EyeClosed","Shell"):
        nodes.append(dict(name=name,mesh=len(meshes),skin=0))
        meshes.append(dict(primitives=[dict(attributes=dict(POSITION=pos,JOINTS_0=joints,WEIGHTS_0=weights),indices=indices)]))
    animations=[]
    for name,kind,output in (("Blink","rotation",rotation),("Conflict","translation",trans)):
        animations.append(dict(name=name,samplers=[dict(input=t,output=output,interpolation="LINEAR")],channels=[dict(sampler=0,target=dict(node=1,path=kind))]))
    doc=dict(asset=dict(version="2.0"),buffers=[dict(byteLength=len(data))],bufferViews=views,accessors=acc,nodes=nodes,meshes=meshes,skins=[dict(joints=[0,1,2],inverseBindMatrices=ibm,skeleton=0)],scenes=[dict(nodes=[0,3,4,5,6])],scene=0,animations=animations)
    write_glb(source,doc,data)
    digest=sha(source.read_bytes())
    info=dict(id="em001_00",title="Fixture",em="em001",file="source.glb",sha=digest,size=source.stat().st_size,releaseTag="fixture",hiddenNodes=["EyeClosed"],defaultAnimation="Blink",
        eyeVisibility=dict(baseSha=digest,openNodes=["EyeOpen"],closedNodes=["EyeClosed"],sourceFps=60,clips={"Blink":[[20,40]]}),
        visibilityModes=[dict(id="shed",title="脱壳",baseSha=digest,hideNodes=["Shell"],defaultEnabled=False)])
    row.write_text(json.dumps(info),encoding="utf-8")
    cfg=dict(schema=1,mode="source-parameter-reconstruction-v1",assetSha=digest,bodyId="body_0000",colliders=[],allowAnimatedSourceReference=True,chains=[dict(joints=["Chain","Tip"],anchorParent="Anchor",pinIndex=0,lengths=[1.0],gravity=[1,0,0],gravityFactors=[0,1],radius=[0,0],angleLimits=[0.2],damping=0.1)])
    physics.write_text(json.dumps(cfg),encoding="utf-8")
    return source,row,physics

class Tests(unittest.TestCase):
    def test_output(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);s,r,p=fixture(d);out=d/"out"
            split=convert(s,r,out,"fixture_Quick","fixture",p)
            self.assertEqual(split["version"],2)
            self.assertEqual(split["eyeVisibility"]["clips"],{"Blink":[[20,40]]})
            self.assertEqual(split["visibilityModes"][0]["hideNodes"],["Shell"])
            self.assertEqual(split["physics"]["assetSha"],split["sha"])
            self.assertEqual(split["sourcePhysics"]["assetSha"],split["baseSha"])
            report=json.loads((out/"physics-audit.json").read_text())
            self.assertEqual(report["chains"][0]["compatible"],1)
            self.assertEqual(report["chains"][0]["suspended"],1)
    def test_submission_validation(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"monster-models"))
        from validate_submission import validate_split_physics
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);s,r,p=fixture(d);out=d/"out"
            convert(s,r,out,"fixture_Quick","fixture",p)
            shutil.copyfile(s,out/"source.glb")
            row=json.loads((out/"entry.json").read_text())
            validate_split_physics(row,out)
            bad=json.loads(json.dumps(row));bad["motionSplit"]["eyeVisibility"]["clips"]["Blink"]=[[1,2]]
            with self.assertRaises(ValueError):validate_split_physics(bad,out)
            bad=json.loads(json.dumps(row));bad["motionSplit"]["visibilityModes"][0]["hideNodes"]=["Body"]
            with self.assertRaises(ValueError):validate_split_physics(bad,out)
            bad=json.loads(json.dumps(row));bad["motionSplit"]["sourcePhysics"]["sha"]="0"*64
            with self.assertRaises(ValueError):validate_split_physics(bad,out)
            # Reject corrupt motion group and source proof before enabling catalog.
            group=next(out.glob("*.zip"))
            payload=group.read_bytes();group.write_bytes(payload[:-1]+bytes([payload[-1]^1]))
            with self.assertRaises(ValueError):validate_split_physics(row,out)
    def test_eye_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);s,r,p=fixture(d)
            v=json.loads(r.read_text());v["visibilityModes"][0]["hideNodes"]=["EyeClosed"];r.write_text(json.dumps(v))
            with self.assertRaises(ValueError):convert(s,r,d/"out","fixture_Quick","fixture",p)
            self.assertFalse((d/"out").exists())
    def test_no_guessed_physics(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);s,r,p=fixture(d)
            c=json.loads(p.read_text());c["assetSha"]="0"*64;p.write_text(json.dumps(c))
            with self.assertRaises(ValueError):convert(s,r,d/"out","fixture_Quick","fixture",p)
    def test_missing_source_clip(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);s,r,p=fixture(d)
            c=json.loads(r.read_text());c["eyeVisibility"]["clips"]={"missing":[[20,30]]};r.write_text(json.dumps(c))
            with self.assertRaises(ValueError):convert(s,r,d/"out","fixture_Quick","fixture",p)

if __name__=="__main__":
    if len(sys.argv)==2 and sys.argv[1].startswith("/"):
        d=Path(sys.argv[1]);d.mkdir(parents=True,exist_ok=True);s,r,p=fixture(d);out=d/"out"
        split=convert(s,r,out,"fixture_Quick","fixture",p)
        for group in json.loads((out/"release.json").read_text())["groups"]:
            target=Path(str(out/split["file"])+".motions")/split["baseSha"]/group["sha"];target.mkdir(parents=True)
            with zipfile.ZipFile(out/group["file"]) as z:z.extractall(target)
    else:unittest.main()

"""Valstrax VMA v1 Blender action exporter and standalone validation helper."""

bl_info = {
    "name": "Valstrax 动作导出",
    "author": "Valstrax",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "File > Export > Valstrax Action (.vma)",
    "description": "Export bone-local animation or a static pose for a published Valstrax model",
    "category": "Import-Export",
}

import argparse
import hashlib
import json
import math
import os
import re
import struct
import tempfile
from pathlib import Path

MAGIC = b"VMA-RIG-1\0"
MAX_BYTES = 16 * 1024 * 1024
MAX_KEYS = 200_000
MAX_JOINTS = 1024
MAX_DURATION = 600.0
ID = re.compile(r"^em[0-9]{3,5}_[a-z0-9]{1,20}$")
REST_T = (0.0, 0.0, 0.0)
REST_R = (0.0, 0.0, 0.0, 1.0)
REST_S = (1.0, 1.0, 1.0)
CHANNELS = {"translation": 3, "rotation": 4, "scale": 3}


def read_glb(path):
    with Path(path).open("rb") as f:
        header = f.read(20)
        if len(header) != 20:
            raise ValueError("GLB header is incomplete")
        magic, version, n, jlen, kind = struct.unpack("<4s4I", header)
        if (magic, version, kind) != (b"glTF", 2, 0x4E4F534A):
            raise ValueError("Expected a GLB v2 file")
        if n != Path(path).stat().st_size or jlen > min(n - 20, 128 * 1024 * 1024):
            raise ValueError("Invalid or oversized GLB JSON chunk")
        raw = f.read(jlen)
        if len(raw) != jlen:
            raise ValueError("Truncated GLB")
        return json.loads(raw)


def rig_info(doc):
    nodes = doc.get("nodes", [])
    joints = set()
    for skin in doc.get("skins", []):
        for i in skin.get("joints", []):
            if not isinstance(i, int) or type(i) is bool or not 0 <= i < len(nodes):
                raise ValueError("Invalid skin joint")
            joints.add(i)
    if not joints or len(joints) > MAX_JOINTS:
        raise ValueError("No compatible skin joints, or too many joints")
    parents = {}
    counts = {}
    for i, node in enumerate(nodes):
        name = node.get("name", "")
        if not isinstance(name, str):
            raise ValueError("Invalid node name")
        counts[name] = counts.get(name, 0) + 1
        for k in node.get("children", []):
            if not isinstance(k, int) or type(k) is bool or not 0 <= k < len(nodes):
                raise ValueError("Invalid child")
            if k in parents:
                raise ValueError("Node has more than one parent")
            parents[k] = i
    for i in joints:
        name = nodes[i].get("name", "")
        if not name or counts[name] != 1:
            raise ValueError(f"Joint name must be unique: {name!r}")

    def path(i):
        seen = set()
        pieces = []
        while True:
            if i in seen:
                raise ValueError("Joint hierarchy contains a cycle")
            seen.add(i)
            pieces.append(i)
            if i not in parents:
                break
            i = parents[i]
        return pieces[::-1]

    ordered = sorted(joints, key=lambda i: nodes[i]["name"].encode("utf-8"))
    stream = hashlib.sha256(MAGIC)

    def ui(n):
        stream.update(struct.pack("<I", n))

    def f32s(values, count):
        if len(values) != count:
            raise ValueError("Incorrect transform dimension")
        for v in values:
            if type(v) not in (int, float) or not math.isfinite(v):
                raise ValueError("Nonfinite transform")
            stream.update(struct.pack("<f", 0.0 if v == 0 else v))

    ui(len(ordered))
    for i in ordered:
        chain = path(i)
        ui(len(chain))
        for k in chain:
            n = nodes[k]
            name = n.get("name", "").encode("utf-8")
            ui(len(name))
            stream.update(name)
            if "matrix" in n:
                stream.update(b"M")
                f32s(n["matrix"], 16)
            else:
                stream.update(b"T")
                f32s(n.get("translation", REST_T), 3)
                f32s(n.get("rotation", REST_R), 4)
                f32s(n.get("scale", REST_S), 3)
    return stream.hexdigest(), nodes, parents, ordered


def validate_pack(pack, doc=None):
    if not isinstance(pack, dict) or type(pack.get("schema")) is not int or pack["schema"] != 1:
        raise ValueError("Unsupported VMA schema")
    if not isinstance(pack.get("monsterId"), str) or not ID.fullmatch(pack["monsterId"]):
        raise ValueError("Invalid monster ID")
    if not isinstance(pack.get("rigSha256"), str) or not re.fullmatch(
        "[0-9a-f]{64}", pack["rigSha256"]
    ):
        raise ValueError("Invalid rig SHA256")
    title = pack.get("title", "")
    if (
        not isinstance(title, str)
        or not title.strip()
        or len(title) > 128
        or any(ord(x) < 32 for x in title)
    ):
        raise ValueError("Invalid action title")
    author = pack.get("author", "")
    if not isinstance(author, str) or len(author) > 128 or any(ord(x) < 32 for x in author):
        raise ValueError("Invalid author")
    d = pack.get("duration")
    if type(d) not in (int, float) or not math.isfinite(d) or not 0 <= d <= MAX_DURATION:
        raise ValueError("Invalid duration")
    if type(pack.get("loop")) is not bool:
        raise ValueError("loop must be Boolean")
    rig_names = None
    if doc is not None:
        sha, nodes, _, ids = rig_info(doc)
        if sha != pack["rigSha256"]:
            raise ValueError("Incompatible rig SHA")
        rig_names = {nodes[i]["name"] for i in ids}
    tr = pack.get("tracks")
    if not isinstance(tr, list) or not 1 <= len(tr) <= MAX_JOINTS:
        raise ValueError("Invalid bone track count")
    seen = set()
    key_count = 0
    for t in tr:
        if not isinstance(t, dict):
            raise ValueError("Invalid bone track")
        bone = t.get("bone")
        if not isinstance(bone, str) or not bone or len(bone.encode("utf-8")) > 512 or bone in seen:
            raise ValueError("Invalid or duplicate bone")
        if rig_names is not None and bone not in rig_names:
            raise ValueError(f"Unknown skin joint: {bone}")
        seen.add(bone)
        if set(t) - ({"bone"} | set(CHANNELS)):
            raise ValueError("Unsupported bone track field")
        if not any(c in t for c in CHANNELS):
            raise ValueError("Empty bone track")
        for name, components in CHANNELS.items():
            if name not in t:
                continue
            z = t[name]
            if not isinstance(z, dict) or set(z) != {"times", "values"}:
                raise ValueError("Invalid channel")
            times, vals = z["times"], z["values"]
            if (
                not isinstance(times, list)
                or not isinstance(vals, list)
                or not times
                or len(vals) != components * len(times)
            ):
                raise ValueError("Invalid channel dimensions")
            key_count += len(times)
            if key_count > MAX_KEYS:
                raise ValueError("VMA exceeds key budget")
            prev = -1.0
            for v in times:
                if (
                    type(v) not in (int, float)
                    or not math.isfinite(v)
                    or not 0 <= v <= d
                    or v <= prev
                ):
                    raise ValueError("Times must strictly increase within duration")
                prev = v
            if any(type(v) not in (int, float) or not math.isfinite(v) for v in vals):
                raise ValueError("Nonfinite channel value")
            if name == "rotation":
                for i in range(0, len(vals), 4):
                    norm = sum(v * v for v in vals[i : i + 4])
                    if not 0.98 <= norm <= 1.02:
                        raise ValueError("Rotation must be a unit xyzw quaternion")
            elif name == "translation":
                if any(abs(v) > 100000 for v in vals):
                    raise ValueError("Translation out of range")
            else:
                if any(abs(v) > 1000 or abs(v) < 1e-6 for v in vals):
                    raise ValueError("Scale out of range")
                if any(vals[i] * vals[i - 3] < 0 for i in range(3, len(vals))):
                    raise ValueError("Scale sign changes between keys")
    return key_count


def strict_object(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"Duplicate JSON member: {k}")
        out[k] = v
    return out


def read_pack(path, doc=None):
    p = Path(path)
    if p.stat().st_size > MAX_BYTES:
        raise ValueError("VMA exceeds 16 MiB")
    pck = json.loads(
        p.read_text(encoding="utf-8"),
        object_pairs_hook=strict_object,
        parse_constant=lambda c: (_ for _ in ()).throw(ValueError(f"Invalid number {c}")),
    )
    validate_pack(pck, doc)
    return pck


try:
    import bpy
    from bpy.props import StringProperty, BoolProperty, IntProperty
    from bpy_extras.io_utils import ExportHelper
    from mathutils import Matrix, Vector, Quaternion
except ImportError:
    bpy = None


if bpy is not None:

    def local_matrix(n):
        if "matrix" in n:
            v = n["matrix"]
            return Matrix([[v[c * 4 + r] for c in range(4)] for r in range(4)])
        x, y, z, w = n.get("rotation", REST_R)
        return (
            Matrix.Translation(Vector(n.get("translation", REST_T)))
            @ Quaternion((w, x, y, z)).to_matrix().to_4x4()
            @ Matrix.Diagonal((*n.get("scale", REST_S), 1))
        )

    def trs(m):
        t, r, s = m.decompose()
        r.normalize()
        reconstruction = Matrix.Translation(t) @ r.to_matrix().to_4x4() @ Matrix.Diagonal((*s, 1))
        err = max(abs(m[i][k] - reconstruction[i][k]) for i in range(4) for k in range(4))
        if err > 0.001 * max(1.0, max(abs(m[i][k]) for i in range(4) for k in range(4))):
            raise ValueError("Pose contains shear; bake or remove non-TRS constraints")
        return tuple(t), (r.x, r.y, r.z, r.w), tuple(s)

    C = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    CI = C.inverted()

    def source_bind_world(path, doc, rest_world, joints):
        # Blender builds rest bones from inverse bind matrices, which can differ from
        # the node's default posed transforms (e.g. a baked gravity-beard stance).
        # Use actual inverse binds for the coordinate correction when present.
        result = {}
        with Path(path).open("rb") as f:
            head = f.read(20)
            _, _, _, jsonlen, _ = struct.unpack("<4s4I", head)
            f.seek(20 + jsonlen)
            bh = f.read(8)
            if len(bh) != 8:
                raise ValueError("Missing GLB binary chunk")
            blen, kind = struct.unpack("<2I", bh)
            if kind != 0x004E4942:
                raise ValueError("Expected GLB binary chunk")
            data_start = f.tell()
            for sid, skin in enumerate(doc.get("skins", [])):
                if "inverseBindMatrices" not in skin:
                    continue
                ac = doc["accessors"][skin["inverseBindMatrices"]]
                if (
                    ac["type"] != "MAT4"
                    or ac["componentType"] != 5126
                    or ac["count"] != len(skin["joints"])
                    or "sparse" in ac
                ):
                    raise ValueError("Unsupported inverse bind accessor")
                view = doc["bufferViews"][ac["bufferView"]]
                if view.get("buffer") != 0:
                    raise ValueError("External buffers are unsupported")
                offset = view.get("byteOffset", 0) + ac.get("byteOffset", 0)
                stride = view.get("byteStride", 64)
                nodes = [
                    i for i, n in enumerate(doc["nodes"]) if n.get("skin") == sid and "mesh" in n
                ]
                mesh_world = rest_world(nodes[0]) if nodes else Matrix.Identity(4)
                # All meshes sharing this skin must have the same origin transform.
                if any(
                    max(
                        abs(mesh_world[r][c] - rest_world(i)[r][c])
                        for r in range(4)
                        for c in range(4)
                    )
                    > 1e-4
                    for i in nodes[1:]
                ):
                    raise ValueError("Shared skin has incompatible mesh origins")
                for k, joint in enumerate(skin["joints"]):
                    pos = offset + k * stride
                    if pos + 64 > blen:
                        raise ValueError("Invalid inverse bind buffer range")
                    f.seek(data_start + pos)
                    values = struct.unpack("<16f", f.read(64))
                    inv = Matrix([[values[c * 4 + r] for c in range(4)] for r in range(4)])
                    candidate = mesh_world @ inv.inverted()
                    if (
                        joint in result
                        and max(
                            abs(result[joint][r][c] - candidate[r][c])
                            for r in range(4)
                            for c in range(4)
                        )
                        > 1e-3
                    ):
                        raise ValueError("Shared joint has incompatible inverse binds")
                    result[joint] = candidate
        return {j: result.get(j, rest_world(j)) for j in joints}

    def selected_armatures(context):
        objs = set()
        for o in [*context.selected_objects, context.view_layer.objects.active]:
            if o is None:
                continue
            if o.type == "ARMATURE":
                objs.add(o)
            elif o.type == "MESH":
                for m in o.modifiers:
                    if m.type == "ARMATURE" and m.object is not None:
                        objs.add(m.object)
        if not objs:
            raise ValueError("Select the published model armature")
        return sorted(objs, key=lambda o: (o != context.view_layer.objects.active, o.name))

    def make_action(
        context, base_glb, monster_id, title, author, start, end, sample_fps, loop, static_pose
    ):
        doc = read_glb(base_glb)
        signature, nodes, parents, joints = rig_info(doc)
        if not ID.fullmatch(monster_id):
            raise ValueError("Use the exact monster/variant ID, e.g. em086_05")
        scene = context.scene
        scene_fps = scene.render.fps / scene.render.fps_base
        if static_pose:
            start = end = scene.frame_current + scene.frame_subframe
        if end < start:
            raise ValueError("End frame precedes start")
        duration = (end - start) / scene_fps
        if not 0 <= duration <= MAX_DURATION:
            raise ValueError("Duration exceeds 600 seconds")
        sample_count = math.floor(duration * sample_fps + 1e-9)
        if (sample_count + 2) * len(joints) * 3 > 2_000_000:
            raise ValueError("Too many samples; use a lower FPS or shorter action")
        sample_times = [i / sample_fps for i in range(sample_count + 1)]
        if duration - sample_times[-1] > 1e-7:
            sample_times.append(duration)
        else:
            sample_times[-1] = duration
        local = {i: local_matrix(n) for i, n in enumerate(nodes)}
        world_rest = {}

        def rest_world(i):
            if i not in world_rest:
                world_rest[i] = rest_world(parents[i]) @ local[i] if i in parents else local[i]
            return world_rest[i]

        arms = selected_armatures(context)
        bind_world = source_bind_world(base_glb, doc, rest_world, joints)
        binding = {}
        for j in joints:
            name = nodes[j]["name"]
            candidates = [(a, a.data.bones.get(name)) for a in arms if a.data.bones.get(name)]
            if not candidates:
                raise ValueError(f"Selected armature lacks {name}")
            a, bone = candidates[0]
            if len(candidates) > 1:
                # Multiple render skins may share a physical rig. Require the rest origins to coincide.
                origin = (a.matrix_world @ bone.matrix_local).translation
                if any(
                    ((ob.matrix_world @ b.matrix_local).translation - origin).length > 1e-4
                    for ob, b in candidates[1:]
                ):
                    raise ValueError(f"Ambiguous joint across selected armatures: {name}")
            # Correct Blender's bone axis convention back to the canonical source-glTF joint frame.
            B = a.matrix_world @ bone.matrix_local
            G = C @ bind_world[j] @ CI
            binding[j] = (a, name, B.inverted() @ G)
        rest = {j: trs(local[j]) for j in joints}
        samples = {j: [[], [], []] for j in joints}
        prev_frame, prev_sub = scene.frame_current, scene.frame_subframe
        try:
            for t in sample_times:
                fr = start + t * scene_fps
                f = math.floor(fr)
                scene.frame_set(f, subframe=fr - f)
                dg = context.evaluated_depsgraph_get()
                evaluated = {a: a.evaluated_get(dg) for a in arms}
                worlds = {}
                for j, (a, name, correction) in binding.items():
                    ev = evaluated[a]
                    bone = ev.pose.bones.get(name)
                    if bone is None:
                        raise ValueError(f"Missing evaluated joint: {name}")
                    worlds[j] = CI @ ev.matrix_world @ bone.matrix @ correction @ C

                def W(i):
                    if i not in worlds:
                        worlds[i] = W(parents[i]) @ local[i] if i in parents else local[i]
                    return worlds[i]

                for j in joints:
                    loc = W(parents[j]).inverted() @ W(j) if j in parents else W(j)
                    values = trs(loc)
                    for k, v in enumerate(values):
                        # Quaternions have antipodal representations; preserve continuous interpolation.
                        if (
                            k == 1
                            and samples[j][k]
                            and sum(a * b for a, b in zip(samples[j][k][-1], v)) < 0
                        ):
                            v = tuple(-x for x in v)
                        samples[j][k].append(v)
        finally:
            scene.frame_set(prev_frame, subframe=prev_sub)

        def near(a, b, quaternion=False):
            if quaternion and sum(x * y for x, y in zip(a, b)) < 0:
                b = tuple(-x for x in b)
            return all(abs(x - y) <= 2e-5 for x, y in zip(a, b))

        tracks = []
        times = [round(t, 7) for t in sample_times]
        dur = round(duration, 7)
        times[-1] = dur
        for j in joints:
            tr = {"bone": nodes[j]["name"]}
            for k, name in enumerate(("translation", "rotation", "scale")):
                seq = samples[j][k]
                q = k == 1
                if all(near(v, rest[j][k], q) for v in seq):
                    continue
                if all(near(v, seq[0], q) for v in seq):
                    vtime = [0.0]
                    seq = [seq[0]]
                else:
                    vtime = times
                tr[name] = {"times": vtime, "values": [round(x, 7) for v in seq for x in v]}
            if len(tr) > 1:
                tracks.append(tr)
        if not tracks:
            # A valid neutral/unchanged pose must remain importable.
            j = joints[0]
            tracks = [
                {"bone": nodes[j]["name"], "rotation": {"times": [0.0], "values": list(rest[j][1])}}
            ]
        pack = {
            "schema": 1,
            "monsterId": monster_id,
            "rigSha256": signature,
            "title": title.strip(),
            "author": author.strip(),
            "duration": dur,
            "loop": bool(loop),
            "tracks": tracks,
        }
        validate_pack(pack, doc)
        return pack

    class VALSTRAX_OT_export_action(bpy.types.Operator, ExportHelper):
        bl_idname = "export_scene.valstrax_action"
        bl_label = "导出 Valstrax 动作 / 姿势"
        filename_ext = ".vma"
        filter_glob: StringProperty(default="*.vma", options={"HIDDEN"})
        base_glb: StringProperty(name="仓库原始模型 GLB", subtype="FILE_PATH")
        monster_id: StringProperty(name="怪物完整编号", default="em086_05")
        title: StringProperty(name="动作名称", default="自定义动作")
        author: StringProperty(name="作者（可选）", default="")
        static_pose: BoolProperty(name="仅导出当前姿势", default=False)
        scene_range: BoolProperty(name="采用场景帧范围", default=True)
        start_frame: IntProperty(name="开始帧", default=1)
        end_frame: IntProperty(name="结束帧", default=60)
        sample_fps: IntProperty(name="采样帧率", min=1, max=60, default=30)
        loop: BoolProperty(name="默认循环播放", default=True)

        def draw(self, context):
            l = self.layout
            for x in ("base_glb", "monster_id", "title", "author", "static_pose"):
                l.prop(self, x)
            a = l.column()
            a.enabled = not self.static_pose
            a.prop(self, "scene_range")
            if not self.scene_range:
                a.prop(self, "start_frame")
                a.prop(self, "end_frame")
            a.prop(self, "sample_fps")
            a.prop(self, "loop")

        def invoke(self, context, event):
            self.start_frame = context.scene.frame_start
            self.end_frame = context.scene.frame_end
            if self.base_glb == "":
                self.base_glb = context.scene.get("valstrax_base_glb", "")
            return ExportHelper.invoke(self, context, event)

        def execute(self, context):
            try:
                sc = context.scene
                start = sc.frame_start if self.scene_range else self.start_frame
                end = sc.frame_end if self.scene_range else self.end_frame
                pack = make_action(
                    context,
                    bpy.path.abspath(self.base_glb),
                    self.monster_id,
                    self.title,
                    self.author,
                    start,
                    end,
                    self.sample_fps,
                    self.loop,
                    self.static_pose,
                )
                data = (json.dumps(pack, ensure_ascii=False, separators=(",", ":")) + "\n").encode(
                    "utf-8"
                )
                if len(data) > MAX_BYTES:
                    raise ValueError("VMA exceeds 16 MiB; lower sampling rate")
                p = Path(bpy.path.abspath(self.filepath))
                with tempfile.NamedTemporaryFile(
                    dir=p.parent, prefix=p.name + ".", delete=False
                ) as f:
                    tmp = Path(f.name)
                    f.write(data)
                try:
                    os.replace(tmp, p)
                finally:
                    if tmp.exists():
                        tmp.unlink()
                sc["valstrax_base_glb"] = bpy.path.abspath(self.base_glb)
                self.report({"INFO"}, f"已导出 {len(pack['tracks'])} 个骨骼 / {len(data)} bytes")
                return {"FINISHED"}
            except Exception as e:
                self.report({"ERROR"}, str(e))
                return {"CANCELLED"}

    def menu_export(self, context):
        self.layout.operator(VALSTRAX_OT_export_action.bl_idname, text="Valstrax 动作 (.vma)")

    def register():
        bpy.utils.register_class(VALSTRAX_OT_export_action)
        bpy.types.TOPBAR_MT_file_export.append(menu_export)

    def unregister():
        bpy.types.TOPBAR_MT_file_export.remove(menu_export)
        bpy.utils.unregister_class(VALSTRAX_OT_export_action)


def cli():
    p = argparse.ArgumentParser(
        description="Validate a Valstrax VMA or compute a model rig fingerprint"
    )
    p.add_argument("--base", required=True, help="Published base GLB")
    p.add_argument("--action", help="VMA file to validate")
    args = p.parse_args()
    doc = read_glb(args.base)
    sha, _, _, joints = rig_info(doc)
    print("rigSha256:", sha, "skin joints:", len(joints))
    if args.action:
        pack = read_pack(args.action, doc)
        print("PASS", pack["monsterId"], pack["title"], validate_pack(pack, doc), "keys")


if __name__ == "__main__":
    if bpy is None:
        cli()
    else:
        register()

"""Validate all catalog files locally (no network calls)."""

import json, hashlib, re, argparse
from pathlib import Path
from valstrax_action_export import MAX_BYTES, ID, strict_object, read_pack


def verify(root, manifest):
    c = json.loads(manifest.read_text(encoding="utf-8"), object_pairs_hook=strict_object)
    if c.get("schema") != 1 or not isinstance(c.get("actions"), list) or len(c["actions"]) > 4096:
        raise ValueError("Invalid catalog")
    seen = set()
    for e in c["actions"]:
        mid = e["monsterId"]
        id = e["id"]
        if not ID.fullmatch(mid) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", id):
            raise ValueError("Invalid model/action ID")
        if (mid, id) in seen:
            raise ValueError("Duplicate model/action ID")
        seen.add((mid, id))
        relative = f"{mid}/{id}.vma"
        if e["file"] != relative:
            raise ValueError("Invalid model/action path")
        path = (root / relative).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("Out-of-root path")
        n = path.stat().st_size
        if (
            n > MAX_BYTES
            or n != e["size"]
            or hashlib.sha256(path.read_bytes()).hexdigest() != e["sha256"]
        ):
            raise ValueError("Asset size or hash mismatch")
        p = read_pack(path)
        for key in ("monsterId", "title", "rigSha256"):
            if p[key] != e[key]:
                raise ValueError(f"Metadata mismatch: {relative}: {key}")
        if p.get("author", "") != e.get("author", ""):
            raise ValueError(f"Author mismatch: {relative}")
        print("PASS", relative, n)
    print(f"PASS catalog: {len(seen)} action(s)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    verify(args.root, args.root / "catalog.json")

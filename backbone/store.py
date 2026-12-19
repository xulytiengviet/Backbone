"""Verified, content-addressed storage. Never execute downloaded content."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import urllib.request

MANIFEST = Path(__file__).resolve().parent / "assets/coco-v1.1.0.json"
MODEL_ID = "vieneu-v3-turbo-coco-fp32-v1"

def default_root():
    if os.environ.get("BACKBONE_HOME"):
        return Path(os.environ["BACKBONE_HOME"]).expanduser()
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".cache"))
    return base / "CVNSS4.0" / "Backbone"

def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def read_manifest(path=MANIFEST):
    obj = json.loads(Path(path).read_text(encoding="utf8"))
    if not obj or not isinstance(obj, dict):
        raise ValueError("empty manifest")
    for name, spec in obj.items():
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name) or name in (".", ".."):
            raise ValueError("invalid file name")
        if not re.fullmatch(r"[a-f0-9]{64}", spec["sha"]) or type(spec["size"]) is not int or spec["size"] <= 0:
            raise ValueError("invalid digest or size")
        if not spec["url"].startswith("https://huggingface.co/") or not re.search(r"/resolve/[a-f0-9]{40}/", spec["url"]):
            raise ValueError("non-pinned source")
    return obj

def valid(path, spec):
    p = Path(path)
    return p.is_file() and p.stat().st_size == spec["size"] and digest(p) == spec["sha"]

def put_object(root, name, spec, imports=(), offline=False):
    objects = Path(root) / "objects"
    objects.mkdir(parents=True, exist_ok=True)
    dst = objects / spec["sha"]
    if valid(dst, spec):
        return dst
    with tempfile.NamedTemporaryFile(dir=objects, delete=False) as fd:
        tmp = Path(fd.name)
    try:
        local = next((Path(d)/name for d in imports if valid(Path(d)/name, spec)), None)
        if local:
            shutil.copyfile(local, tmp)
        elif offline:
            raise FileNotFoundError(f"missing verified local asset: {name}")
        else:
            req = urllib.request.Request(spec["url"], headers={"User-Agent":"Backbone/0.1"})
            with urllib.request.urlopen(req, timeout=120) as source, tmp.open("wb") as dest:
                count = 0
                while chunk := source.read(1024*1024):
                    count += len(chunk)
                    if count > spec["size"]:
                        raise ValueError(f"oversized download: {name}")
                    dest.write(chunk)
        if not valid(tmp, spec):
            raise ValueError(f"integrity mismatch: {name}")
        os.replace(tmp, dst)
        return dst
    finally:
        tmp.unlink(missing_ok=True)

def ensure(root=None, imports=(), offline=False, support_only=False):
    root = Path(root) if root else default_root()
    manifest = read_manifest()
    if support_only:
        manifest.pop("vieneu_backbone_shared.data")
    view = root / "models" / (MODEL_ID + "-support" if support_only else MODEL_ID)
    view.mkdir(parents=True, exist_ok=True)
    for name, spec in manifest.items():
        obj = put_object(root, name, spec, imports, offline)
        dst = view / name
        if valid(dst, spec):
            continue
        with tempfile.NamedTemporaryFile(dir=view, delete=False) as fd:
            tmp = Path(fd.name)
        try:
            tmp.unlink()
            try:
                os.link(obj, tmp)
            except OSError:
                shutil.copyfile(obj, tmp)
            os.replace(tmp, dst)
        finally:
            tmp.unlink(missing_ok=True)
    return view

def verify(directory, support_only=False):
    return all(valid(Path(directory)/name, spec) for name, spec in read_manifest().items()
               if not support_only or name != "vieneu_backbone_shared.data")

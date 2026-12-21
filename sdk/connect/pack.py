"""Windows CI: build a portable embeddable Python payload and offline kit."""
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import urllib.request
import zipfile

ROOT=Path(__file__).resolve().parents[2]
BUILD=ROOT/"build/connect"
PAYLOAD=BUILD/"payload"
DIST=ROOT/"dist/connect"
EMBED_URL="https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
EMBED_SHA="4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"
MODEL_URL="https://github.com/xulytiengviet/Backbone/releases/download/standalone-v0.2.0-2/Backbone-Hybrid.bbm"
MODEL_SHA="0f71eae8995a940f2ec7173d1ca94767d4a41c3dfda94b1e4a4b7fa3bef543fb"

def utf16_length(s):
    # Match System.String.Length (the path checks in .NET Framework).
    return len(s.encode("utf-16-le")) // 2

def path_budget(paths):
    names = [p.as_posix() for p in paths]
    return (max(utf16_length(n) for n in names),
            max(utf16_length(n.rpartition("/")[0]) for n in names))

def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def fetch(url,path,expected):
    if not path.is_file() or sha(path)!=expected:
        with urllib.request.urlopen(url,timeout=180) as r,path.open("wb") as f:shutil.copyfileobj(r,f)
    if sha(path)!=expected:raise ValueError("SHA-256 mismatch: "+path.name)
def icon(path):
    # 32x32 ICO, uncompressed BGRA, three white capsule bars on green.
    w=h=32; pixels=bytearray()
    for y in range(h-1,-1,-1):
        for x in range(w):
            inside=(3<=x<=28 and 3<=y<=28)
            white=inside and ((8<=x<=11 and 12<=y<=20)or(14<=x<=17 and 7<=y<=25)or(20<=x<=23 and 10<=y<=22))
            pixels.extend((255,255,255,255) if white else (92,103,23,255) if inside else (0,0,0,0))
    bmp=struct.pack("<IIIHHIIIIII",40,w,h*2,1,32,0,len(pixels),0,0,0,0)+pixels+bytes(128)
    path.write_bytes(struct.pack("<HHH",0,1,1)+struct.pack("<BBBBHHII",w,h,0,0,1,32,len(bmp),22)+bmp)
def bundle(tag):
    BUILD.mkdir(parents=True,exist_ok=True);DIST.mkdir(parents=True,exist_ok=True)
    if PAYLOAD.exists():shutil.rmtree(PAYLOAD)
    PAYLOAD.mkdir()
    runtime=PAYLOAD/"runtime";runtime.mkdir()
    embed=BUILD/"python.zip";fetch(EMBED_URL,embed,EMBED_SHA)
    with zipfile.ZipFile(embed) as z:z.extractall(runtime)
    target=runtime/"Lib/site-packages"
    subprocess.run([sys.executable,"-m","pip","install","--only-binary=:all:","--no-compile","--target",str(target),"-r",str(ROOT/"sdk/web/requirements.txt"),"msvc-runtime==14.51.36231"],check=True)
    # Ensure the privately deployed VC++ runtime is next to embedded Python.
    for dll in target.rglob("*.dll"):
        if dll.name.lower().startswith(("msvcp","vcruntime","concrt")):
            shutil.copy2(dll,runtime/dll.name)
    (runtime/"python312._pth").write_bytes(b"python312.zip\r\n.\r\n..\r\nLib\\site-packages\r\nimport site\r\n")
    for path in ("backbone","sdk/web","sdk/connect","site","docs"):
        shutil.copytree(ROOT/path,PAYLOAD/path,ignore=shutil.ignore_patterns("__pycache__","*.pyc","tests"))
    for path in ("index.html","LICENSE","README.md"):
        shutil.copy2(ROOT/path,PAYLOAD/path)
    # Remove repo-only build sources from installed core; preserve all runtime notices.
    for path in ("sdk/connect/Launcher.cs","sdk/connect/pack.py"):
        (PAYLOAD/path).unlink(missing_ok=True)
    files=sorted(p for p in PAYLOAD.rglob("*") if p.is_file())
    manifest=PAYLOAD/"FILES.sha256"
    manifest.write_text("".join(f"{sha(p)}  {p.relative_to(PAYLOAD).as_posix()}\n" for p in files),encoding="utf-8")
    max_path,max_dir=path_budget([p.relative_to(PAYLOAD) for p in files+[manifest]])
    # Keep enough space for the per-user runtime root, short staging directory,
    # and path separators under the legacy Win32/.NET Framework path budgets.
    # Require a realistic C:\Users\Admin\AppData\Local\BBR root (length 32).
    root_budget=min(250-18-2-max_path,240-18-2-max_dir)
    if root_budget < 32:
        raise ValueError(f"Runtime package has paths too deep for Windows: longest={max_path}, root budget={root_budget}")
    archive=DIST/"Backbone-Connect-Runtime.zip"
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in files+[manifest]:z.write(p,p.relative_to(PAYLOAD).as_posix())
    with zipfile.ZipFile(archive) as z:assert z.testzip() is None
    model=BUILD/"Backbone-Hybrid.bbm";fetch(MODEL_URL,model,MODEL_SHA)
    config=BUILD/"PayloadConfig.cs"
    config.write_text(
        'static class PayloadConfig {\n'
        f' public const string Version="{tag}";\n'
        f' public const string Url="https://github.com/xulytiengviet/Backbone/releases/download/{tag}/Backbone-Connect-Runtime.zip";\n'
        f' public const string Sha="{sha(archive)}";\n'
        f' public const string ManifestSha="{sha(manifest)}";\n'
        f' public const long Bytes={archive.stat().st_size}L;\n'
        f' public const int MaxRelativePath={max_path};\n'
        f' public const int MaxRelativeDirectory={max_dir};\n'
        '}\n',encoding="utf-8")
    icon(BUILD/"connect.ico")
    print(json.dumps({"runtime_bytes":archive.stat().st_size,"model_bytes":model.stat().st_size,"version":tag,"max_relative_path":max_path,"max_relative_directory":max_dir,"max_runtime_root":root_budget}))
def offline():
    archive=DIST/"Backbone-Connect-Offline-Windows-x64.zip"
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_STORED) as z:
        for p in [DIST/"Backbone-Connect.exe",DIST/"Backbone-Connect-Runtime.zip",BUILD/"Backbone-Hybrid.bbm"]:
            z.write(p,p.name)
        z.write(ROOT/"sdk/connect/README.md","README.md")
    with zipfile.ZipFile(archive) as z:assert z.testzip() is None
    files=[DIST/"Backbone-Connect.exe",DIST/"Backbone-Connect-Runtime.zip",archive]
    (DIST/"SHA256SUMS.txt").write_text("".join(f"{sha(p)}  {p.name}\n" for p in files))
    print(json.dumps({p.name:p.stat().st_size for p in files},indent=2))
if __name__=="__main__":
    if sys.argv[1]=="bundle":bundle(sys.argv[2])
    elif sys.argv[1]=="offline":offline()
    else:raise SystemExit("bundle TAG | offline")

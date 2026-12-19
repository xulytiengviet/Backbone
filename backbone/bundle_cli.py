"""BBMOD2 tooling. The C++ runtime does not require this Python converter."""
import argparse,json
from pathlib import Path
from . import bundle

def main():
    p=argparse.ArgumentParser(prog="backbone-bundle")
    sub=p.add_subparsers(dest="cmd",required=True)
    b=sub.add_parser("build");b.add_argument("directory",type=Path);b.add_argument("output",type=Path);b.add_argument("--mode",choices=("full-t5","backbone-t5","fp32"),default="full-t5");b.add_argument("--preset-catalog",type=Path)
    v=sub.add_parser("verify");v.add_argument("bundle",type=Path)
    e=sub.add_parser("export");e.add_argument("bundle",type=Path);e.add_argument("output",type=Path)
    i=sub.add_parser("inspect");i.add_argument("bundle",type=Path)
    a=p.parse_args()
    if a.cmd=="build":print(json.dumps(bundle.create(a.directory,a.output,a.mode,a.preset_catalog),indent=2))
    elif a.cmd=="verify":
        r=bundle.Reader(a.bundle);r.verify();print("PASS: BBMOD2 all entry SHA-256")
    elif a.cmd=="export":print(bundle.materialize(a.bundle,a.output))
    else:
        r=bundle.Reader(a.bundle);m=r.manifest()
        print(json.dumps({k:{f:v[f] for f in ("source_bytes","stored_bytes","t5_weights","type")} for k,v in m["files"].items()},indent=2))
if __name__=="__main__":main()

import argparse
import json
from pathlib import Path
from . import __version__
from . import store

def main():
    p=argparse.ArgumentParser(prog="backbone",description="Verified shared model store and experimental T5 core")
    p.add_argument("--version",action="version",version=__version__)
    sp=p.add_subparsers(dest="command",required=True)
    e=sp.add_parser("ensure",help="reuse local Coco/turbo or fetch pinned assets")
    e.add_argument("--home",type=Path)
    e.add_argument("--import-coco",type=Path,action="append",default=[],help="path to Coco/turbo (not Coco root)")
    e.add_argument("--offline",action="store_true")
    e.add_argument("--support-only",action="store_true",help="skip original 415 MB backbone; use an experimental T5 pack")
    v=sp.add_parser("verify")
    v.add_argument("directory",type=Path)
    v.add_argument("--support-only",action="store_true")
    b=sp.add_parser("quantize")
    b.add_argument("directory",type=Path)
    b.add_argument("output",type=Path)
    b.add_argument("--all-f32",action="store_true",help="also quantize vector/scalar FLOAT tensors (higher quality risk)")
    r=sp.add_parser("restore")
    r.add_argument("pack",type=Path)
    r.add_argument("output",type=Path)
    m=sp.add_parser("materialize")
    m.add_argument("pack",type=Path)
    m.add_argument("original",type=Path)
    m.add_argument("output",type=Path)
    i=sp.add_parser("inspect")
    i.add_argument("pack",type=Path)
    a=p.parse_args()
    if a.command=="ensure":
        print(store.ensure(a.home,a.import_coco,a.offline,a.support_only))
    elif a.command=="verify":
        if not store.verify(a.directory,a.support_only): p.exit(1,"FAIL: pinned asset integrity\n")
        print("PASS: pinned asset integrity")
    else:
        from . import model
        if a.command=="quantize":
            result=model.create(a.directory,a.output,a.all_f32)
        elif a.command=="restore":
            result=model.restore(a.pack,a.output)
        elif a.command=="materialize":
            print(model.materialize(a.pack,a.original,a.output));return
        else:
            result=model.validate(a.pack)
        print(json.dumps({k:v for k,v in result.items() if k!="segments"},indent=2))

if __name__=="__main__":
    main()

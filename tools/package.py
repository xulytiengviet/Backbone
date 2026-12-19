"""Deterministic experimental release ZIP, no original large FP32 asset."""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED

def main():
    p=argparse.ArgumentParser();p.add_argument("pack",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();a.output.parent.mkdir(parents=True,exist_ok=True)
    with ZipFile(a.output,"w",compression=ZIP_DEFLATED,compresslevel=6) as z:
        for name in ["manifest.json","payload.bin","LICENSE","NOTICE"]:
            info=ZipInfo(name,date_time=(2026,1,1,0,0,0));info.compress_type=ZIP_DEFLATED
            z.writestr(info,(a.pack/name).read_bytes())
    with ZipFile(a.output) as z:
        if z.testzip() is not None:raise ValueError("ZIP integrity failure")
    with a.output.open("rb") as f:sha=hashlib.file_digest(f,"sha256").hexdigest()
    print(a.output.name,a.output.stat().st_size,sha)
    a.output.with_name("SHA256SUMS.txt").write_text(f"{sha}  {a.output.name}\n",encoding="ascii")
if __name__=="__main__":main()

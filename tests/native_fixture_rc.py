"""Generate deterministic packed fixture and test verifier without real model."""
import hashlib
import struct
from pathlib import Path
import sys
import subprocess

def pack_trits(n):
    trits=([0,1,-1]*((n+2)//3))[:n]
    trits+= [0]*((-n)%100)
    payload=b""
    for i in range(0,len(trits),100):
        group=trits[i:i+100]
        payload+=struct.pack("<f",1.0)+bytes(sum((x+1)*3**(4-j) for j,x in enumerate(group[k:k+5])) for k in range(0,100,5))
    return payload

def make(path):
    entries=[("manifest.json",0,(),b"{}"),("test/matrix",1,(3,103),pack_trits(309)),("test/conv",1,(3,2,3),pack_trits(18))]
    cursor=24+224*len(entries);index=b"";payload=b""
    for name,kind,shape,raw in entries:
        import math
        logical=math.prod(shape)*4 if kind else len(raw)
        index+=struct.pack("<96sII8QQQQ32s",name.encode(),kind,len(shape),*(shape+(0,)*(8-len(shape))),
                           cursor,len(raw),logical,hashlib.sha256(raw).digest())
        cursor+=len(raw);payload+=raw
    Path(path).write_bytes(struct.pack("<8sIIQ",b"BBMOD2",len(entries),224,cursor)+index+payload)

if __name__=="__main__":
    out=Path(sys.argv[1]);make(out)
    if len(sys.argv)>2:
        cli=sys.argv[2]
        subprocess.run([cli,str(out)],check=True)
        damaged=out.with_suffix(".corrupt.bbm")
        data=bytearray(out.read_bytes());data[-1]^=1;damaged.write_bytes(data)
        assert subprocess.run([cli,str(damaged)]).returncode!=0
        print("Native fixture verification and corruption rejection: PASS")

"""Exercise C ABI (fixture or real standalone pack) against NumPy reference."""
import ctypes as C
import json
from pathlib import Path
import shutil
import sys
import tempfile
import numpy as np
from backbone.bundle import Reader
from bundle_fixture import create

VP=C.c_void_p; FP=C.POINTER(C.c_float); SZ=C.c_size_t; U=C.c_uint32
class Info(C.Structure):
    _fields_=[("kind",U),("rank",U),("dims",C.c_uint64*8),("stored_bytes",C.c_uint64),("logical_bytes",C.c_uint64),("name",C.c_char*96)]
lib=C.CDLL(str(Path(sys.argv[1]).resolve()))
def bind(name,args,result=C.c_int):
    fn=getattr(lib,name);fn.argtypes=args;fn.restype=result;return fn
version=bind("bb_abi_version",[],U);opening=bind("bb_model_open",[C.c_char_p,C.POINTER(VP)]);close=bind("bb_model_close",[VP],None)
verify=bind("bb_model_verify",[VP]);find=bind("bb_model_find",[VP,C.c_char_p,C.POINTER(U)])
load=bind("bb_tensor_load",[VP,U,C.POINTER(VP)]);unload=bind("bb_tensor_close",[VP],None)
info=bind("bb_tensor_info",[VP,C.POINTER(Info)]);matvec=bind("bb_tensor_matvec",[VP,C.c_int,FP,SZ,FP,SZ])
gather=bind("bb_tensor_gather_row",[VP,C.c_uint64,FP,SZ])
conv=bind("bb_tensor_conv1d",[VP,FP,SZ,SZ,SZ,SZ,SZ,FP,SZ])
assert version()==0x00020000
def ptr(a):return a.ctypes.data_as(FP)
def open_model(path):
    m=VP();assert opening(str(Path(path).resolve()).encode(),C.byref(m))==0;return m
def native_tensor(m,name):
    i=U();assert find(m,name.encode(),C.byref(i))==0;t=VP();assert load(m,i,C.byref(t))==0;return t
def check(m,r,name,kind):
    t=native_tensor(m,name)
    try:
        a=np.frombuffer(r.logical(name),dtype="<f4").reshape(r.rows[name]["shape"])
        i=Info();assert info(t,C.byref(i))==0 and tuple(i.dims[:i.rank])==a.shape
        rng=np.random.default_rng(123)
        if kind=="matvec":
            for transpose in (False,True):
                x=rng.normal(size=a.shape[0 if transpose else 1]).astype(np.float32)
                y=np.zeros(a.shape[1 if transpose else 0],dtype=np.float32)
                assert matvec(t,int(transpose),ptr(x),len(x),ptr(y),len(y))==0
                expected=(a.T if transpose else a).astype(np.float64)@x
                np.testing.assert_allclose(y,expected,rtol=3e-5,atol=3e-5)
                assert matvec(t,int(transpose),ptr(x),len(x)-1,ptr(y),len(y))!=0
        elif kind=="gather":
            x=a.reshape(-1,a.shape[-1]);row=min(7,len(x)-1);y=np.empty(x.shape[1],dtype=np.float32)
            assert gather(t,row,ptr(y),len(y))==0;np.testing.assert_array_equal(y,x[row])
            assert gather(t,len(x),ptr(y),len(y))!=0
        elif kind=="conv":
            o,c,k=a.shape;frames=k+4
            x=rng.normal(size=(c,frames)).astype(np.float32);y=np.empty((o,5),dtype=np.float32)
            assert conv(t,ptr(x),x.size,frames,1,1,0,ptr(y),y.size)==0
            expected=np.stack([np.sum(a.astype(np.float64)*x[:,i:i+k],axis=(1,2)) for i in range(5)],axis=1)
            np.testing.assert_allclose(y,expected,rtol=3e-5,atol=3e-5)
        return {"entry":name,"shape":list(a.shape),"operator":kind,"status":"PASS"}
    finally:unload(t)

with tempfile.TemporaryDirectory() as d:
    p=Path(d)/"fixture.bbm";create(p);r=Reader(p);m=open_model(p)
    assert verify(m)==0
    print(check(m,r,"test/matrix","matvec"));print(check(m,r,"test/rawmatrix","matvec"));print(check(m,r,"test/matrix","gather"));print(check(m,r,"test/conv","conv"))
    # Native integrity gate, using a separate file.
    close(m)
    with p.open("r+b") as f:f.seek(-1,2);b=f.read(1);f.seek(-1,2);f.write(bytes([b[0]^1]))
    m=open_model(p);assert verify(m)==-4;close(m)
if len(sys.argv)>2:
    r=Reader(sys.argv[2]);m=open_model(sys.argv[2]);assert verify(m)==0
    jobs=[]
    for prefix,kind in [("backbone/","matvec"),("acoustic/","matvec"),("codec/","conv")]:
        rank=3 if kind=="conv" else 2
        name=min((k for k,v in r.rows.items() if k.startswith(prefix) and v["kind"]==1 and len(v["shape"])==rank),key=lambda k:r.rows[k]["logical"])
        jobs.append(check(m,r,name,kind))
    acoustic=next(x for x in r.manifest()["files"]["vieneu_acoustic_cached.onnx"]["tensors"] if x["kind"]=="int8-code")
    jobs.append(check(m,r,acoustic["entry"],"matvec"))
    assert r.rows[acoustic["scale_entry"]]["kind"]==2
    jobs.append(check(m,r,"heads/text_emb","matvec"))
    jobs.append(check(m,r,"heads/audio_emb","gather"))
    close(m)
    print(json.dumps({"native_real_tensor_tests":jobs,"status":"PASS","scope":"individual native operators only; not full native TTS"},indent=2))

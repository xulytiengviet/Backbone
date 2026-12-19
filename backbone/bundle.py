"""Self-contained BBMOD2 library container. No source model files needed to open/export."""
from __future__ import annotations
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import tempfile
import zipfile

from . import store
from . import model
from . import trit
import numpy as np
import onnx
from onnx import numpy_helper

MAGIC=b"BBMOD2\0\0"
HEADER=struct.Struct("<8sIIQ")
ENTRY=struct.Struct("<96sII8Q3Q32s")
RAW,T5,F32=0,1,2
MAX_SIZE=2_000_000_000
MAX_ENTRIES=10000
BB=model.TARGET
MOSS="moss_audio_tokenizer_decode_shared.data"
HEADS="vieneu_v3_heads.npz"
AC="vieneu_acoustic_cached.onnx"
CODEC_GRAPHS=("moss_audio_tokenizer_decode_full.onnx","moss_audio_tokenizer_decode_step.onnx")
SOURCE_TOTAL=sum(x["size"] for x in store.read_manifest().values())
PRESETS_SHA="16c4fb501f6ce07a3a39f6a85cc745c76879c163f1470b7ef579ffac2cef8832"
PRESETS_SOURCE="https://github.com/xulytiengviet/coco/blob/7495899a31db08d5d8d94410de5a3ef47b5d75d3/studio/engine/turbo/voices.json"

def name_valid(name):
    return isinstance(name,str) and len(name.encode("ascii",errors="ignore"))==len(name) and 0<len(name)<96 and bool(re.fullmatch(r"[A-Za-z0-9_.\-/]+",name)) and all(p not in ("",".","..") for p in name.split("/"))

def shape_valid(shape):
    return 0<len(shape)<=8 and all(type(s) is int and s>0 for s in shape) and math.prod(shape)<=MAX_SIZE//4

class Writer:
    def __init__(self, file):
        self.file=Path(file);self.rows=[];self.names=set()
        self.file.parent.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryFile(dir=self.file.parent)
    def close(self): self.temp.close()
    def add(self,name,chunks,kind=RAW,shape=(),logical=None):
        if not name_valid(name) or name in self.names or len(self.rows)>=MAX_ENTRIES:
            raise ValueError("invalid or duplicate section name")
        if kind not in (RAW,T5,F32) or (kind==RAW and shape) or (kind!=RAW and not shape_valid(shape)):
            raise ValueError("invalid shape or kind")
        start=self.temp.tell(); h=hashlib.sha256()
        for data in chunks:
            h.update(data);self.temp.write(data)
        length=self.temp.tell()-start
        if logical is None:logical=length
        count=math.prod(shape)
        expected=logical if kind==RAW else count*4 if kind==F32 else ((count+99)//100)*24
        if length!=expected or (kind!=RAW and logical!=count*4):
            raise ValueError("section length mismatch")
        self.rows.append((name,kind,tuple(shape),start,length,logical,h.digest()));self.names.add(name)
        return name
    def raw(self,name,data):
        return self.add(name,[data])
    def raw_file(self,name,p,offset=0,length=None):
        def chunks():
            with Path(p).open("rb") as f:
                f.seek(offset);remaining=Path(p).stat().st_size-offset if length is None else length
                while remaining:
                    data=f.read(min(remaining,4*1024*1024))
                    if not data:raise ValueError("short file")
                    remaining-=len(data);yield data
        return self.add(name,chunks())
    def tensor(self,name,array,use_t5):
        a=np.asarray(array,dtype="<f4")
        if not shape_valid(tuple(a.shape)) or not np.all(np.isfinite(a)):
            raise ValueError("invalid float tensor")
        a=np.ascontiguousarray(a)
        def chunks():
            flat=a.ravel()
            for i in range(0,len(flat),model.BATCH):
                x=flat[i:i+model.BATCH]
                yield trit.quantize(x)[0] if use_t5 else x.tobytes()
        return self.add(name,chunks(),T5 if use_t5 else F32,tuple(a.shape),a.nbytes)
    def external_tensor(self,name,p,offset,shape,use_t5):
        count=math.prod(shape)
        def chunks():
            with Path(p).open("rb") as f:
                f.seek(offset)
                for i in range(0,count,model.BATCH):
                    n=min(model.BATCH,count-i);b=f.read(n*4)
                    if len(b)!=n*4:raise ValueError("truncated tensor")
                    x=np.frombuffer(b,dtype="<f4")
                    if not np.all(np.isfinite(x)):raise ValueError("nonfinite tensor")
                    yield trit.quantize(x)[0] if use_t5 else b
        return self.add(name,chunks(),T5 if use_t5 else F32,shape,count*4)
    def finish(self):
        if self.file.exists():raise FileExistsError(self.file)
        base=HEADER.size+ENTRY.size*len(self.rows)
        size=base+self.temp.tell()
        if size>MAX_SIZE:raise ValueError("bundle size limit")
        with tempfile.NamedTemporaryFile(dir=self.file.parent,delete=False) as fd:
            p=Path(fd.name)
            try:
                fd.write(HEADER.pack(MAGIC,len(self.rows),ENTRY.size,size))
                for name,kind,shape,start,length,logical,sha in self.rows:
                    fd.write(ENTRY.pack(name.encode(),kind,len(shape),*shape,*([0]*(8-len(shape))),base+start,length,logical,sha))
                self.temp.seek(0);shutil.copyfileobj(self.temp,fd)
                fd.flush();os.fsync(fd.fileno())
            except BaseException:
                fd.close();p.unlink(missing_ok=True);raise
        try:os.replace(p,self.file)
        finally:p.unlink(missing_ok=True)
        return size

class Reader:
    def __init__(self,path):
        self.path=Path(path);self.rows={}
        size=self.path.stat().st_size
        with self.path.open("rb") as f:
            magic,n,esize,total=HEADER.unpack(f.read(HEADER.size))
            if magic!=MAGIC or esize!=ENTRY.size or total!=size or not 0<n<=MAX_ENTRIES or size>MAX_SIZE:
                raise ValueError("invalid BBMOD2 header")
            pos=HEADER.size+n*ENTRY.size
            for _ in range(n):
                name,kind,rank,*fields=ENTRY.unpack(f.read(ENTRY.size))
                if b"\0" not in name or any(name[name.index(b"\0"):]):
                    raise ValueError("invalid section name padding")
                name=name.split(b"\0",1)[0].decode("ascii")
                dims=fields[:8];off,length,logical,sha=fields[8:]
                shape=tuple(dims[:rank])
                if not name_valid(name) or name in self.rows or rank>8 or any(dims[rank:]) or off!=pos or off+length>size:
                    raise ValueError("invalid section index")
                if kind==RAW:
                    if rank or length!=logical:raise ValueError("invalid raw span")
                elif kind in (T5,F32):
                    if not shape_valid(shape) or logical!=math.prod(shape)*4 or length!=(logical if kind==F32 else ((logical//4+99)//100)*24):
                        raise ValueError("invalid tensor span")
                else:raise ValueError("unknown section kind")
                self.rows[name]={"kind":kind,"shape":shape,"offset":off,"bytes":length,"logical":logical,"sha":sha}
                pos+=length
            if pos!=size:raise ValueError("trailing or truncated data")
    def read(self,name):
        r=self.rows[name]
        with self.path.open("rb") as f:
            f.seek(r["offset"]);b=f.read(r["bytes"])
        if len(b)!=r["bytes"] or hashlib.sha256(b).digest()!=r["sha"]:
            raise ValueError(f"section integrity: {name}")
        return b
    def logical(self,name):
        r=self.rows[name];b=self.read(name)
        if r["kind"]==T5:
            # Decode one bounded batch at a time, not one enormous broadcast.
            chunks=[];remaining=r["logical"]//4
            for p in range(0,len(b),model.BATCH//100*24):
                n=min(remaining,model.BATCH)
                chunks.append(trit.dequantize(b[p:p+((n+99)//100)*24],n).tobytes());remaining-=n
            return b"".join(chunks)
        return b
    def verify(self):
        for name in self.rows:self.read(name)
        return True
    def manifest(self):return json.loads(self.read("manifest.json"))

def create(directory,output,mode="full-t5",preset_catalog=None):
    directory=Path(directory);output=Path(output)
    if mode not in ("full-t5","backbone-t5","fp32"):raise ValueError("invalid mode")
    if not store.verify(directory):raise ValueError("source assets failed pinned verification")
    spec=store.read_manifest();w=Writer(output)
    meta={"schema":"backbone-standalone/2","mode":mode,"files":{},"source_manifest":spec,"quality":"experimental, no quality equivalence","runtime":"native tensor API; compatibility export still uses ONNX"}
    seq=0
    def ident(prefix):
        nonlocal seq
        seq+=1;return f"{prefix}/{seq:05d}"
    def external(name,graphs,t5_enabled):
        plan=model.ranges(directory,False,target=name,graph_names=graphs)
        for row in plan:
            section=ident("backbone" if name==BB else "codec");shape=tuple(row.get("shape",()))
            is_float=row.get("dtype")==onnx.TensorProto.FLOAT and shape_valid(shape) and math.prod(shape)*4==row["length"]
            if is_float:
                w.external_tensor(section,directory/name,row["offset"],shape,t5_enabled and row["kind"]=="t5")
            else:w.raw_file(section,directory/name,row["offset"],row["length"])
            row["entry"]=section;row["storage"]="t5" if w.rows[-1][1]==T5 else "raw"
        return {"type":"external","sections":plan}
    try:
        for name in spec:
            first=len(w.rows)
            if name==BB and mode!="fp32":
                info=external(name,model.GRAPH_NAMES,True)
            elif name==MOSS and mode=="full-t5":
                info=external(name,CODEC_GRAPHS,True)
            elif name==HEADS and mode=="full-t5":
                arrays=[]
                with np.load(directory/name,allow_pickle=False) as z:
                    for key in z.files:
                        a=np.asarray(z[key])
                        if a.dtype.kind not in "biuf" or a.dtype.hasobject:raise ValueError("unsupported NPZ dtype")
                        section="heads/"+key
                        if a.dtype.kind=="f" and a.dtype.itemsize in (2,4) and shape_valid(tuple(a.shape)):
                            w.tensor(section,a,a.ndim>=2)
                            arrays.append({"key":key,"shape":list(a.shape),"dtype":a.dtype.str,"entry":section,"float32":True})
                        else:
                            w.raw(section,a.tobytes(order="C"))
                            arrays.append({"key":key,"shape":list(a.shape),"dtype":a.dtype.str,"entry":section,"float32":False})
                info={"type":"npz","arrays":arrays}
            elif name==AC and mode=="full-t5":
                graph=onnx.load(str(directory/name),load_external_data=False)
                embedded=[]
                inits={t.name:t for t in graph.graph.initializer}
                for idx,t in enumerate(model.tensors(graph)):
                    if t.data_location==onnx.TensorProto.EXTERNAL or len(t.dims)<2 or not shape_valid(tuple(t.dims)):
                        continue
                    kind="float32"
                    if t.data_type==onnx.TensorProto.INT8 and t.name.endswith("_quantized"):
                        # The pinned acoustic graph uses symmetric per-channel INT8 weights.
                        # Keep the original zero-points and scales in the graph skeleton.
                        zp=inits.get(t.name.removesuffix("_quantized")+"_zero_point")
                        if zp is None or np.any(numpy_helper.to_array(zp)!=0):
                            raise ValueError("unsupported asymmetric INT8 acoustic tensor")
                        kind="int8-code"
                    elif t.data_type!=onnx.TensorProto.FLOAT:
                        continue
                    a=numpy_helper.to_array(t)
                    section=ident("acoustic");w.tensor(section,a,True)
                    item={"index":idx,"name":t.name,"shape":list(t.dims),"entry":section,"kind":kind}
                    if kind=="int8-code":
                        scale=inits.get(t.name.removesuffix("_quantized")+"_scale")
                        if scale is None:raise ValueError("missing acoustic scale")
                        scale_array=numpy_helper.to_array(scale)
                        if tuple(scale_array.shape)!=(t.dims[1],):raise ValueError("unsupported acoustic scale axis")
                        item["scale_entry"]=section+"-scale"
                        w.tensor(item["scale_entry"],scale_array,False)
                    embedded.append(item)
                    t.ClearField("raw_data");t.ClearField("float_data");t.ClearField("int32_data")
                if not embedded:raise ValueError("acoustic graph has no eligible embedded matrix tensors")
                skeleton="file/"+name;w.raw(skeleton,graph.SerializeToString())
                info={"type":"onnx","skeleton":skeleton,"tensors":embedded}
            else:
                section="file/"+name;w.raw_file(section,directory/name);info={"type":"raw","entry":section}
            rows=w.rows[first:]
            info.update({"source_bytes":spec[name]["size"],"source_sha256":spec[name]["sha"],
                "stored_bytes":sum(r[4] for r in rows),"t5_weights":sum(r[5]//4 for r in rows if r[1]==T5)})
            meta["files"][name]=info
        if preset_catalog is not None:
            if store.digest(preset_catalog)!=PRESETS_SHA:raise ValueError("preset catalog integrity")
            w.raw_file("presets/voices.json",preset_catalog)
            meta["preset_catalog"]={"entry":"presets/voices.json","sha256":PRESETS_SHA,"source":PRESETS_SOURCE}
        w.raw("manifest.json",json.dumps(meta,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf8"))
        size=w.finish()
    finally:w.close()
    reader=Reader(output);reader.verify()
    return {"schema":meta["schema"],"mode":mode,"source_bytes":SOURCE_TOTAL,"bundle_bytes":size,"bundle_sha256":store.digest(output),"sections":len(reader.rows),"files":{k:{f:v[f] for f in ("source_bytes","stored_bytes","t5_weights","type")} for k,v in meta["files"].items()},"status":"data integrity PASS; audio quality not certified"}

def materialize(bundle,output):
    """Offline export into a new layout; never fetch or overwrite source files."""
    r=Reader(bundle);meta=r.manifest();output=Path(output)
    spec=store.read_manifest()
    if meta.get("schema")!="backbone-standalone/2" or meta.get("source_manifest")!=spec or set(meta["files"])!=set(spec):
        raise ValueError("unsupported source identity")
    if output.exists():raise FileExistsError(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    temp=Path(tempfile.mkdtemp(prefix=".bbmod-",dir=output.parent))
    try:
        for name,info in meta["files"].items():
            dest=temp/name;typ=info["type"]
            if typ=="raw":
                dest.write_bytes(r.read(info["entry"]))
                if not store.valid(dest,spec[name]):raise ValueError("raw original checksum mismatch")
            elif typ=="external":
                pos=0
                with dest.open("wb") as f:
                    for row in info["sections"]:
                        data=r.logical(row["entry"])
                        if row["offset"]!=pos or len(data)!=row["length"]:raise ValueError("external layout mismatch")
                        f.write(data);pos+=len(data)
                if pos!=spec[name]["size"]:raise ValueError("external source size mismatch")
            elif typ=="npz":
                arrays={}
                for a in info["arrays"]:
                    if a["key"] in arrays:raise ValueError("duplicate NPZ entry")
                    dtype=np.dtype(a["dtype"])
                    if dtype.kind not in "biuf" or dtype.hasobject or any(type(n) is not int or n<0 for n in a["shape"]):
                        raise ValueError("invalid NPZ array")
                    b=r.logical(a["entry"]);src=np.dtype("<f4") if a["float32"] else dtype
                    if len(b)!=math.prod(a["shape"])*src.itemsize:raise ValueError("NPZ size mismatch")
                    arrays[a["key"]]=np.frombuffer(b,dtype=src).reshape(a["shape"]).astype(dtype,copy=False)
                np.savez(dest,**arrays)
            elif typ=="onnx":
                graph=onnx.load_model_from_string(r.read(info["skeleton"]))
                tensors=list(model.tensors(graph))
                seen=set()
                for entry in info["tensors"]:
                    idx=entry["index"]
                    if type(idx) is not int or not 0<=idx<len(tensors) or idx in seen:raise ValueError("invalid graph tensor index")
                    seen.add(idx);t=tensors[idx]
                    b=r.logical(entry["entry"])
                    kind=entry["kind"]
                    expected_dtype=onnx.TensorProto.INT8 if kind=="int8-code" else onnx.TensorProto.FLOAT
                    if kind not in ("int8-code","float32") or t.name!=entry["name"] or list(t.dims)!=entry["shape"] or t.data_type!=expected_dtype or len(b)!=math.prod(t.dims)*4:raise ValueError("graph tensor mismatch")
                    if kind=="int8-code":
                        t.raw_data=np.clip(np.rint(np.frombuffer(b,dtype="<f4")),-128,127).astype(np.int8).tobytes()
                    else:t.raw_data=b
                dest.write_bytes(graph.SerializeToString())
            else:raise ValueError("unknown file reconstruction")
        if "preset_catalog" in meta:
            p=meta["preset_catalog"]
            b=r.read(p["entry"])
            if p["sha256"]!=PRESETS_SHA or hashlib.sha256(b).hexdigest()!=PRESETS_SHA:
                raise ValueError("preset catalog mismatch")
            (temp/"voices_v3_turbo.json").write_bytes(b)
        (temp/"BACKBONE-EXPERIMENTAL.json").write_text(json.dumps({"schema":meta["schema"],"mode":meta["mode"],"bundle_sha256":store.digest(bundle),"status":"compatibility export; not original model"},indent=2)+"\n",encoding="utf8")
        temp.rename(output)
    finally:
        if temp.exists():shutil.rmtree(temp)
    return output

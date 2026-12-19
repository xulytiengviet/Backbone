"""Tensor-aware ONNX external-data packing; losslessly preserves other spans."""
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
import numpy as np
import onnx

from .store import digest, read_manifest, valid
from .trit import GROUP, RECORD_BYTES, quantize, dequantize

TARGET = "vieneu_backbone_shared.data"
GRAPH_NAMES = ("vieneu_prefill.onnx", "vieneu_decode_step.onnx", "vieneu_acoustic_cached.onnx")
SCHEMA = "backbone-t5/1"
BATCH = GROUP * 8192
MAX_SOURCE_BYTES = 2_000_000_000

def tensors(msg):
    if isinstance(msg, onnx.TensorProto):
        yield msg
        return
    for field,value in msg.ListFields():
        if field.type == field.TYPE_MESSAGE:
            if field.is_repeated:
                for child in value:
                    yield from tensors(child)
            else:
                yield from tensors(value)

def ranges(directory, all_f32=False, *, target=TARGET, graph_names=GRAPH_NAMES):
    directory = Path(directory)
    size = (directory/target).stat().st_size
    found = {}
    for graph in graph_names:
        model = onnx.load(str(directory/graph), load_external_data=False)
        for tensor in tensors(model):
            entries = list(tensor.external_data)
            attrs = {e.key:e.value for e in entries}
            if attrs.get("location") != target:
                if Path(attrs.get("location", "")).name == target:
                    raise ValueError("noncanonical external location")
                continue
            if len(attrs)!=len(entries):
                raise ValueError("duplicate external metadata")
            start = int(attrs.get("offset",0))
            length = int(attrs.get("length",size-start))
            if start<0 or length<=0 or start+length>size:
                raise ValueError("out-of-bound external tensor")
            dims = tuple(tensor.dims)
            typ = tensor.data_type
            if any(d < 0 for d in dims):
                raise ValueError("negative tensor dimension")
            eligible = typ==onnx.TensorProto.FLOAT and (all_f32 or len(dims)>=2)
            if typ == onnx.TensorProto.FLOAT and math.prod(dims)*4 != length:
                raise ValueError("FLOAT tensor metadata mismatch")
            key=(start,length)
            desc=found.setdefault(key, {"dtype":typ,"shape":list(dims),"eligible":eligible,"aliases":[]})
            if desc["dtype"]!=typ or math.prod(desc["shape"])!=math.prod(dims):
                raise ValueError("conflicting shared external tensor")
            desc["eligible"] = desc["eligible"] and eligible
            desc["aliases"].append({"graph":graph,"name":tensor.name,"shape":list(dims)})
    if not found:
        raise ValueError("no external tensors reference target")
    plan=[]
    pos=0
    for (start,length),desc in sorted(found.items()):
        if start<pos:
            raise ValueError("overlapping nonidentical tensor spans")
        if start>pos:
            plan.append({"offset":pos,"length":start-pos,"kind":"raw","reason":"unreferenced/padding"})
        plan.append({"offset":start,"length":length,"kind":"t5" if desc.pop("eligible") else "raw",**desc})
        pos=start+length
    if pos<size:
        plan.append({"offset":pos,"length":size-pos,"kind":"raw","reason":"trailing bytes"})
    return plan

def create(directory, output, all_f32=False, verify_source=True):
    directory,output=Path(directory),Path(output)
    source=directory/TARGET
    spec=read_manifest()
    if verify_source:
        for name in (TARGET,*GRAPH_NAMES):
            if not valid(directory/name,spec[name]):
                raise ValueError(f"source integrity failure: {name}")
    size=source.stat().st_size
    if not 0<size<=MAX_SOURCE_BYTES:
        raise ValueError("source size limit")
    plan=ranges(directory,all_f32)
    if not any(x["kind"]=="t5" for x in plan):
        raise ValueError("no eligible FLOAT tensor")
    output.parent.mkdir(parents=True,exist_ok=True)
    if output.exists():
        raise FileExistsError(output)
    stage=Path(tempfile.mkdtemp(prefix=".build-",dir=output.parent))
    sse=norm=0.0
    trits=0
    reconstructed=hashlib.sha256()
    try:
        with source.open("rb") as src,(stage/"payload.bin").open("wb") as out:
            for row in plan:
                src.seek(row["offset"])
                row["payload_offset"]=out.tell()
                remain=row["length"]
                while remain:
                    n=min(remain,BATCH*4 if row["kind"]=="t5" else 4*1024*1024)
                    raw=src.read(n)
                    if len(raw)!=n:
                        raise ValueError("truncated source")
                    if row["kind"]=="t5":
                        x=np.frombuffer(raw,dtype="<f4")
                        payload,y=quantize(x)
                        diff=x.astype(np.float64)-y
                        sse+=float(diff@diff)
                        xd=x.astype(np.float64)
                        norm+=float(xd@xd)
                        trits+=len(x)
                        out.write(payload)
                        reconstructed.update(y.astype("<f4",copy=False).tobytes())
                    else:
                        out.write(raw)
                        reconstructed.update(raw)
                    remain-=n
                row["payload_length"]=out.tell()-row["payload_offset"]
        packed=stage/"payload.bin"
        psize=packed.stat().st_size
        report={"schema":SCHEMA,"target":TARGET,"group":GROUP,"record_bytes":RECORD_BYTES,
            "source_bytes":size,"source_sha256":digest(source),
            "reconstructed_sha256":reconstructed.hexdigest(),"payload_sha256":digest(packed),
            "payload_bytes":psize,"ternary_weights":trits,"nonternary_source_bytes":size-trits*4,
            "relative_l2":math.sqrt(sse/norm) if norm else 0.0,"rmse":math.sqrt(sse/trits),
            "policy":"all-f32" if all_f32 else "fp32 rank>=2",
            "graphs":{g:digest(directory/g) for g in GRAPH_NAMES},"segments":plan,
            "status":"experimental; no quality equivalence claim"}
        (stage/"manifest.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")
        for name in ("LICENSE","NOTICE"):
            if (directory/name).is_file():
                if verify_source and not valid(directory/name,spec[name]):
                    raise ValueError(f"source notice integrity failure: {name}")
                shutil.copyfile(directory/name,stage/name)
        stage.rename(output)
        return report
    finally:
        if stage.exists(): shutil.rmtree(stage)

def validate(pack):
    pack=Path(pack)
    p=pack/"payload.bin"
    m=json.loads((pack/"manifest.json").read_text(encoding="utf8"))
    if (m.get("schema"),m.get("target"),m.get("group"),m.get("record_bytes"))!=(SCHEMA,TARGET,GROUP,RECORD_BYTES):
        raise ValueError("unsupported format")
    if type(m["source_bytes"]) is not int or not 0<m["source_bytes"]<=MAX_SOURCE_BYTES:
        raise ValueError("source bounds")
    if type(m["payload_bytes"]) is not int or not 0<m["payload_bytes"]<=MAX_SOURCE_BYTES or p.stat().st_size!=m["payload_bytes"] or digest(p)!=m["payload_sha256"]:
        raise ValueError("payload integrity failure")
    pos=pp=0
    for seg in m["segments"]:
        n=seg["length"]
        if type(n) is not int or n<=0 or seg["offset"]!=pos or seg["payload_offset"]!=pp:
            raise ValueError("non-contiguous segment")
        if seg["kind"]=="t5":
            if n%4: raise ValueError("invalid float range")
            needed=((n//4+GROUP-1)//GROUP)*RECORD_BYTES
        elif seg["kind"]=="raw":
            needed=n
        else:
            raise ValueError("unknown segment")
        if seg["payload_length"]!=needed:
            raise ValueError("segment size mismatch")
        pos+=n; pp+=needed
        if pos>m["source_bytes"] or pp>m["payload_bytes"]:
            raise ValueError("segment bounds")
    if pos!=m["source_bytes"] or pp!=m["payload_bytes"]:
        raise ValueError("incomplete coverage")
    return m

def restore(pack, output):
    pack,output=Path(pack),Path(output)
    if output.exists():
        raise FileExistsError(output)
    m=validate(pack)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent,delete=False) as f:
        tmp=Path(f.name)
    try:
        sha=hashlib.sha256()
        with (pack/"payload.bin").open("rb") as f,tmp.open("wb") as out:
            for seg in m["segments"]:
                remain=seg["length"]
                while remain:
                    if seg["kind"]=="t5":
                        n=min(remain,BATCH*4)
                        stored=((n//4+GROUP-1)//GROUP)*RECORD_BYTES
                        b=f.read(stored)
                        raw=dequantize(b,n//4).tobytes()
                    else:
                        n=min(remain,4*1024*1024)
                        raw=f.read(n)
                    if len(raw)!=n:
                        raise ValueError("truncated segment")
                    out.write(raw); sha.update(raw);remain-=n
        if sha.hexdigest()!=m["reconstructed_sha256"]:
            raise ValueError("reconstructed data mismatch")
        os.replace(tmp,output)
    finally:
        tmp.unlink(missing_ok=True)
    return m

def materialize(pack, original, output):
    """Build a separate lossy compatibility view; never mutate original cache."""
    original,output=Path(original),Path(output)
    m=validate(pack)
    if output.exists(): raise FileExistsError(output)
    official=read_manifest()
    for name,spec in official.items():
        if name!=TARGET and not valid(original/name,spec): raise ValueError(f"invalid asset {name}")
    if m["source_sha256"]!=official[TARGET]["sha"] or m["source_bytes"]!=official[TARGET]["size"] or m["graphs"]!={g:official[g]["sha"] for g in GRAPH_NAMES}:
        raise ValueError("pack not compatible with pinned official graphs")
    output.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".view-",dir=output.parent))
    try:
        for name in official:
            if name==TARGET: continue
            try: os.link(original/name,stage/name)
            except OSError: shutil.copyfile(original/name,stage/name)
        restore(pack,stage/TARGET)
        (stage/"BACKBONE-EXPERIMENTAL.json").write_text(json.dumps({"schema":SCHEMA,"source_sha256":m["source_sha256"],"reconstructed_sha256":m["reconstructed_sha256"],"status":"experimental FP32 reconstruction"},indent=2)+"\n")
        stage.rename(output)
    finally:
        if stage.exists(): shutil.rmtree(stage)
    return output

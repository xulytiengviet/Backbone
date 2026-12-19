import hashlib
import itertools
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto, helper, numpy_helper

from backbone import model, store, trit

class CoreTests(unittest.TestCase):
    def test_cdcabi_all_codes(self):
        for code,qs in enumerate(itertools.product((-1,0,1),repeat=5)):
            self.assertEqual(trit.pack(qs),bytes([code]))
            np.testing.assert_array_equal(trit.unpack(bytes([code]),5),qs)
        self.assertEqual(trit.pack([1,0,-1]),bytes([189]))
        for b in range(243,256):
            with self.assertRaises(ValueError): trit.unpack(bytes([b]),5)
        with self.assertRaises(ValueError): trit.unpack(bytes([1]),1)

    def test_roundtrip_and_projection(self):
        rng=np.random.default_rng(17)
        for n in [1,4,5,99,100,101,10003]:
            x=rng.standard_normal(n).astype(np.float32)
            b,y=trit.quantize(x)
            self.assertEqual(len(b),math.ceil(n/100)*24)
            np.testing.assert_array_equal(trit.dequantize(b,n),y)
            self.assertLessEqual(float(np.sum((x-y)**2)),float(np.sum(x*x))+1e-5)
        b,y=trit.quantize(np.zeros(101))
        np.testing.assert_array_equal(trit.dequantize(b,101),y)
        with self.assertRaises(ValueError): trit.quantize([float("nan")])
        bad=bytearray(b);bad[4]=255
        with self.assertRaises(ValueError): trit.dequantize(bad,101)

    def test_cache_offline_and_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); imp=d/"import";imp.mkdir();(imp/"foo").write_bytes(b"example")
            s={"foo":{"url":"https://huggingface.co/test/resolve/"+"1"*40+"/foo","sha":hashlib.sha256(b"example").hexdigest(),"size":7}}
            with patch.object(store,"read_manifest",return_value=s):
                view=store.ensure(d/"cache",[imp],True)
                self.assertTrue(store.verify(view))
                (view/"foo").unlink()
                self.assertEqual((store.ensure(d/"cache",offline=True)/"foo").read_bytes(),b"example")
                (view/"foo").write_bytes(b"corrupt")
                self.assertFalse(store.verify(view))
                with self.assertRaises(FileNotFoundError):store.ensure(d/"cache",offline=True)

    def test_tensor_aware_onnx(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); original=d/"orig";original.mkdir()
            rng=np.random.default_rng(77)
            w=rng.normal(size=(10,12)).astype("<f4")
            # Include a non-FLOAT tensor and gaps; shared range across all graphs.
            i=np.array([1,3],dtype="<i8")
            data=b"gap!"+w.tobytes()+i.tobytes()+b"tail"
            (original/model.TARGET).write_bytes(data)
            for name in model.GRAPH_NAMES:
                wt=numpy_helper.from_array(w,"W")
                onnx.external_data_helper.set_external_data(wt,model.TARGET,offset=4,length=w.nbytes)
                wt.ClearField("raw_data")
                ids=numpy_helper.from_array(i,"I")
                onnx.external_data_helper.set_external_data(ids,model.TARGET,offset=4+w.nbytes,length=i.nbytes)
                ids.ClearField("raw_data")
                graph=helper.make_graph([helper.make_node("MatMul",["X","W"],["Y"])],"fixture",
                    [helper.make_tensor_value_info("X",TensorProto.FLOAT,[1,10])],
                    [helper.make_tensor_value_info("Y",TensorProto.FLOAT,[1,12])],[wt,ids])
                m=helper.make_model(graph,opset_imports=[helper.make_opsetid("",17)],ir_version=10)
                (original/name).write_bytes(m.SerializeToString())
            report=model.create(original,d/"pack",verify_source=False)
            self.assertEqual(report["ternary_weights"],120)
            self.assertEqual(report["nonternary_source_bytes"],24)
            self.assertEqual(report["payload_bytes"],72)
            self.assertEqual(len([x for x in report["segments"] if x["kind"]=="t5"]),1)
            out=d/"restore";out.mkdir()
            model.restore(d/"pack",out/model.TARGET)
            restored=(out/model.TARGET).read_bytes()
            self.assertEqual(restored[:4],data[:4]); self.assertEqual(restored[-20:],data[-20:])
            for name in model.GRAPH_NAMES:(out/name).write_bytes((original/name).read_bytes())
            x=rng.normal(size=(1,10)).astype(np.float32)
            session=ort.InferenceSession(str(out/model.GRAPH_NAMES[0]),providers=["CPUExecutionProvider"])
            actual=session.run(None,{"X":x})[0]
            expected=x@np.frombuffer(restored[4:4+w.nbytes],dtype="<f4").reshape(w.shape)
            np.testing.assert_allclose(actual,expected,rtol=1e-5,atol=1e-5)
            payload=d/"pack/payload.bin";payload.write_bytes(payload.read_bytes()+b"x")
            with self.assertRaises(ValueError): model.validate(d/"pack")

if __name__=="__main__":unittest.main()

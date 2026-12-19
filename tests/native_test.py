"""Compare native packed-dot against NumPy dequantized reference."""
import ctypes
from pathlib import Path
import sys
import numpy as np
from backbone.trit import quantize

lib=ctypes.CDLL(str(Path(sys.argv[1]).resolve()))
dot=lib.bb_t5_dot_f32
dot.argtypes=[ctypes.POINTER(ctypes.c_float),ctypes.c_size_t,ctypes.c_void_p,ctypes.c_size_t,ctypes.POINTER(ctypes.c_float)]
dot.restype=ctypes.c_int
rng=np.random.default_rng(2026)
for n in [1,99,100,101,10007]:
    x=rng.standard_normal(n).astype(np.float32);w=rng.standard_normal(n).astype(np.float32)
    b,y=quantize(w);buf=ctypes.create_string_buffer(b); out=ctypes.c_float()
    assert dot(x.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),n,buf,len(b),ctypes.byref(out))==0
    np.testing.assert_allclose(out.value,x.astype(np.float64)@y,rtol=2e-6,atol=2e-6)
    assert dot(x.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),n,buf,len(b)-1,ctypes.byref(out))!=0
print("PASS: native scaled T5 dot")

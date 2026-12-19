"""CDCABI-compatible T5: 5 signed trits per byte, digit=t+1, MS trit first."""
import numpy as np

GROUP = 100
PACKED = GROUP // 5
RECORD_BYTES = PACKED + 4
POWERS = np.array([81, 27, 9, 3, 1], dtype=np.uint16)

def pack(trits):
    t = np.asarray(trits)
    if t.ndim != 1 or not np.all(np.isin(t, [-1, 0, 1])):
        raise ValueError("expected one-dimensional ternary elements")
    d = (t.astype(np.int8) + 1).astype(np.uint8)
    d = np.pad(d, (0, (-len(d)) % 5), constant_values=0)
    return (d.reshape(-1, 5) @ POWERS).astype(np.uint8).tobytes()

def unpack(data, count):
    b = np.frombuffer(data, dtype=np.uint8)
    if type(count) is not int or count < 0 or len(b) != (count+4)//5 or np.any(b > 242):
        raise ValueError("invalid T5 length or byte")
    if count % 5 and int(b[-1]) % 3**(5-count%5):
        raise ValueError("noncanonical T5 padding")
    return (((b[:, None] // POWERS) % 3).astype(np.int8)-1).ravel()[:count]

def quantize(x):
    """Exact least-squares ternary projection per block, ignoring padded zeros."""
    a = np.asarray(x, dtype=np.float32).ravel()
    if not np.all(np.isfinite(a)):
        raise ValueError("nonfinite weight")
    rows = np.pad(a, (0, (-len(a)) % GROUP)).reshape(-1, GROUP)
    absval = np.abs(rows).astype(np.float64)
    order = np.argsort(-absval, axis=1, kind="stable")
    sorted_abs = np.take_along_axis(absval, order, axis=1)
    cs = np.cumsum(sorted_abs, axis=1)
    k_values = np.arange(1, GROUP+1)
    k = np.argmax(cs**2 / k_values, axis=1)+1
    scale = (cs[np.arange(len(rows)), k-1]/k).astype("<f4")
    selected = np.zeros_like(rows, dtype=bool)
    np.put_along_axis(selected, order, np.arange(GROUP)[None,:]<k[:,None], axis=1)
    trits = np.where(selected, np.sign(rows), 0).astype(np.int8)
    digits = (trits+1).astype(np.uint8).reshape(-1, PACKED, 5)
    p = (digits @ POWERS).astype(np.uint8)
    rec = np.empty((len(rows), RECORD_BYTES), dtype=np.uint8)
    rec[:, :4] = scale.view(np.uint8).reshape(-1,4)
    rec[:, 4:] = p
    restored = (trits.astype(np.float32)*scale[:,None]).ravel()[:len(a)]
    return rec.tobytes(), restored

def dequantize(data, count):
    if type(count) is not int or count < 0 or len(data) != ((count+GROUP-1)//GROUP)*RECORD_BYTES:
        raise ValueError("invalid T5 record length")
    rec = np.frombuffer(data,dtype=np.uint8).reshape(-1,RECORD_BYTES)
    scale = rec[:,:4].copy().view("<f4").ravel()
    b = rec[:,4:]
    if not np.all(np.isfinite(scale)) or np.any(scale<0) or np.any(b>242):
        raise ValueError("invalid scale or trit code")
    q = (((b[:,:,None]//POWERS)%3).astype(np.int8)-1).reshape(-1,GROUP)
    if count%GROUP and np.any(q[-1,count%GROUP:] != 0):
        raise ValueError("invalid final block padding")
    return (q.astype(np.float32)*scale[:,None]).ravel()[:count].astype("<f4",copy=False)

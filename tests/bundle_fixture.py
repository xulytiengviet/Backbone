"""Produce a deterministic cross-language fixture without downloading any model."""
import sys
from pathlib import Path
import numpy as np
from backbone.bundle import Writer

def create(path):
    path=Path(path);path.unlink(missing_ok=True)
    w=Writer(path)
    rng=np.random.default_rng(41)
    try:
        w.tensor("test/matrix",rng.normal(size=(3,103)).astype(np.float32),True)
        w.tensor("test/conv",rng.normal(size=(3,2,3)).astype(np.float32),True)
        w.tensor("test/rawmatrix",rng.normal(size=(3,103)).astype(np.float32),False)
        w.raw("manifest.json",b"{}")
        w.finish()
    finally:w.close()
if __name__=="__main__":create(sys.argv[1])

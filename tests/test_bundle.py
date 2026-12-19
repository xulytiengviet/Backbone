import hashlib
import tempfile
import unittest
from pathlib import Path
import numpy as np
from backbone.bundle import Reader, Writer, HEADER, ENTRY
from bundle_fixture import create

class BundleTests(unittest.TestCase):
    def test_fixture_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fixture.bbm";create(p);r=Reader(p)
            self.assertTrue(r.verify());self.assertEqual(r.manifest(),{})
            self.assertEqual(r.rows["test/matrix"]["shape"],(3,103))
            b=r.logical("test/matrix")
            self.assertEqual(len(b),3*103*4)
            self.assertTrue(np.all(np.isfinite(np.frombuffer(b,dtype="<f4"))))
            with p.open("r+b") as f:
                f.seek(r.rows["test/matrix"]["offset"]);a=f.read(1);f.seek(-1,1);f.write(bytes([a[0]^1]))
            with self.assertRaises(ValueError):Reader(p).verify()
    def test_index_tamper_and_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fixture.bbm";create(p)
            data=bytearray(p.read_bytes());data[HEADER.size+168]^=1
            p.write_bytes(data)
            with self.assertRaises(ValueError):Reader(p)
            w=Writer(Path(d)/"new.bbm")
            try:
                w.raw("a",b"foo")
                with self.assertRaises(ValueError):w.raw("a",b"foo")
                with self.assertRaises(ValueError):w.raw("../bad",b"foo")
            finally:w.close()

if __name__=="__main__":unittest.main()

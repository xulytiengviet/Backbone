"""Path-length metadata used by the legacy Windows .NET launcher."""
import sys
import unittest
from pathlib import Path, PurePosixPath
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pack import path_budget, utf16_length

class BudgetTest(unittest.TestCase):
    def test_unicode(self):
        self.assertEqual(utf16_length("a\U0001f600"), 3)
    def test_file_and_directory(self):
        names = [PurePosixPath("FILES.sha256"), PurePosixPath("runtime/Lib/a/b/c.dll"),
                 PurePosixPath("runtime/\U0001f600/x")]
        self.assertEqual(path_budget(names), (len("runtime/Lib/a/b/c.dll"),len("runtime/Lib/a/b")))
    def test_legacy_staging_vs_short_path(self):
        # Simulate a deeply nested wheel entry: old per-release GUID staging
        # crossed 260 characters, while the short sibling has room.
        rel = "runtime/" + ("nested/" * 22) + "x.dll"
        old = r"C:\Users\Admin\AppData\Local\CVNSS4.0\Backbone\connect-app\connect-v1.0.0-rc.1-4.tmp." + "a"*32 + "\\" + rel
        new = r"C:\Users\Admin\AppData\Local\BBR\s-" + "a"*16 + "\\" + rel
        self.assertGreaterEqual(utf16_length(old),260)
        self.assertLessEqual(utf16_length(new),250)

if __name__=="__main__": unittest.main()

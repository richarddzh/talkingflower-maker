"""Offline tests for preserving existing TF contents (scratch files stay under scripts/local)."""

import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from check_recordings import ROOT, digest


spec = importlib.util.spec_from_file_location("card", ROOT / "scripts/prepare-voice-card.py")
card = importlib.util.module_from_spec(spec)
spec.loader.exec_module(card)


class SafeCopy(unittest.TestCase):
    def setUp(self):
        scratch = ROOT / "scripts/local"
        scratch.mkdir(exist_ok=True)
        directory = tempfile.TemporaryDirectory(dir=scratch, prefix="card-test-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.audio = {"VOICE/SYS/D1.WAV": b"one", "VOICE/SYS/D2.WAV": b"two"}
        self.hashes = {k: digest(v) for k, v in self.audio.items()}
        buf = io.BytesIO()
        with ZipFile(buf, "w") as z:
            for name, data in self.audio.items():
                z.writestr(name, data)
        self.z = ZipFile(buf)
        self.addCleanup(self.z.close)

    def test_conflict_stops_before_first_write(self):
        conflict = self.root / "VOICE/SYS/D2.WAV"
        conflict.parent.mkdir(parents=True)
        conflict.write_bytes(b"personal recording")
        with self.assertRaisesRegex(ValueError, "would overwrite"):
            card.copy_pack(self.z, self.root, self.hashes)
        self.assertFalse((self.root / "VOICE/SYS/D1.WAV").exists())
        self.assertEqual(conflict.read_bytes(), b"personal recording")

    def test_copy_and_resume_preserve_unmanaged_files(self):
        unrelated = [self.root / f for f in ("CFG/CLOUD.INI", "TMP/REC1.WAV", "VOICE/SYS/EXTRA.WAV")]
        for path in unrelated:
            path.parent.mkdir(parents=True)
            path.write_bytes(b"untouched")
        self.assertEqual(card.copy_pack(self.z, self.root, self.hashes), 2)
        self.assertEqual(card.copy_pack(self.z, self.root, self.hashes), 0)
        self.assertTrue(all(path.read_bytes() == b"untouched" for path in unrelated))


if __name__ == "__main__":
    unittest.main()

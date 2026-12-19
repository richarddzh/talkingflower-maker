"""Offline tests for preserving existing TF contents (scratch files stay under scripts/local)."""

import csv
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from check_recordings import ROOT, digest, load_catalog, sheet_bytes


spec = importlib.util.spec_from_file_location("card", ROOT / "scripts/prepare-voice-card.py")
card = importlib.util.module_from_spec(spec)
spec.loader.exec_module(card)


class ChatExpansion(unittest.TestCase):
    def test_merged_card_script_preserves_base_and_covers_all_topics(self):
        rows = list(csv.DictReader(io.StringIO(sheet_bytes(True).decode("utf-8-sig"))))
        base = load_catalog()
        self.assertEqual(rows[:len(base)], base)
        self.assertEqual(rows, load_catalog(expanded=True))
        extra = rows[len(base):]
        for topic in ("唐诗", "宋词", "中国", "外国", "物理", "天文", "地理", "化学"):
            self.assertEqual(sum(r["direction"].startswith(topic) for r in extra), 6, topic)
        for topic in ("老子", "庄子", "孟子", "论语", "左传", "史记", "资治通鉴", "唐宋散文", "骈文名句",
                      "诗经", "汉乐府民歌", "曹操", "古希腊哲学家", "近代哲学家", "简单佛理", "禅宗",
                      "冥想", "正念", "科技", "毛主席诗词"):
            self.assertTrue(any(r["direction"].startswith(topic) for r in extra), topic)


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

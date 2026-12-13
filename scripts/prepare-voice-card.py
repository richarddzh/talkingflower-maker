"""Verify the offline pack; write only with --copy-to and an explicit removable FAT root."""

import argparse
import ctypes
import hashlib
import os
from pathlib import Path
import re
import stat
import uuid
from zipfile import BadZipFile, ZipFile

from check_recordings import BOOK, INDEX, LINES, ROOT, SPEAKER, SUMS, check, load_catalog, verify_pack


# Exact prior factory files, including both platform line endings shipped by the v1 SUM writer.
STOCK_METADATA = {
    INDEX: {"20d25f345e54320cd580ddb68ff73aae8a919a899810b586da34016466e86cce",
            "19a82ab07513454d9a14f957e0a92bdd116e67c85e820bc2049c0e70e90ea59c"},
    SUMS: {"66bc4ecf24e38d2ab5702e587a033096339e5628d4bdf37a4522c4d1f00326e0",
           "ae473c2568b5b063dbdab94daee85a3533feac6c65417cc734ef8eb632355d69",
           "b90a1acb3aa327ad6ac68382482cf28203010e7f07da09099500da7ee2ea28bd"},
    LINES: {"90b2008f26feed55bb0cfcc20acccd435e64e10fb96e894673101132723c4fd1"},
    BOOK: {"b73345638dfd8dec8261c5b22992363698dfaf617870a67eea6428444a27e8e6"},
}


def removable_fat(value):
    check(os.name == "nt" and re.fullmatch(r"[A-Za-z]:\\", value),
          "--copy-to requires an explicit Windows drive root, for example E:\\")
    check(value[:2].upper() != os.environ.get("SystemDrive", "").upper(), "refusing system drive")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    check(kernel.GetDriveTypeW(value) == 2, "not a removable drive; nothing written")
    fs = ctypes.create_unicode_buffer(32)
    label = ctypes.create_unicode_buffer(261)
    if not kernel.GetVolumeInformationW(value, label, len(label), None, None, None, fs, len(fs)):
        raise ctypes.WinError(ctypes.get_last_error())
    check(fs.value in ("FAT", "FAT32"), "expected FAT/FAT32; will not format")
    print(f"Target: {value} ({fs.value}, label={label.value!r})")
    return Path(value)


def target(root, name):
    path = root
    parts = name.split("/")
    for i, part in enumerate(parts):
        path /= part
        try:
            s = path.lstat()
        except FileNotFoundError:
            continue
        check(not stat.S_ISLNK(s.st_mode) and not getattr(s, "st_file_attributes", 0) &
              stat.FILE_ATTRIBUTE_REPARSE_POINT, f"refusing linked path: {path}")
        if i < len(parts) - 1:
            check(stat.S_ISDIR(s.st_mode), f"not a card directory: {path}")
    return path


def file_hash(path):
    if not path.exists():
        return None
    check(path.is_file(), f"not a regular file: {path}")
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_pack(z, root, hashes):
    pending = {}
    for name in sorted(hashes, key=lambda n: (n == INDEX, n == SUMS, n)):
        path = target(root, name)
        old = file_hash(path)
        if old == hashes[name]:
            continue
        if old is not None:
            check(old in STOCK_METADATA.get(name, ()),
                  f"would overwrite a non-stock file: {path}; nothing copied")
        pending[name] = old
    # All collisions have been checked. Publish INDEX last; an incomplete copy can be resumed.
    for name, old in pending.items():
        path = target(root, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(uuid.uuid4().hex[:8] + ".TMP")
        f = tmp.open("xb")
        try:
            with f:
                f.write(z.read(name))
                f.flush()
                os.fsync(f.fileno())
            check(file_hash(tmp) == hashes[name], f"write verification failed: {path}")
            check(file_hash(target(root, name)) == old, f"target changed during copy: {path}")
            if old is None:
                tmp.rename(path)  # On Windows rename never overwrites an existing name.
            else:
                tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    for name, sha in hashes.items():
        check(file_hash(target(root, name)) == sha, f"card read-back failed: {name}")
    return len(pending)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, default=ROOT/"scripts/local"/SPEAKER/"flower-voice-pack.zip")
    parser.add_argument("--copy-to", metavar="DRIVE:\\", help="opt in to writing this removable FAT root")
    args = parser.parse_args()
    try:
        rows = load_catalog()
        with ZipFile(args.pack) as z:
            hashes = verify_pack(z, rows)
            print(f"v2 ZIP verified: {len(rows)} WAVs, {len(hashes)} files")
            if args.copy_to is None:
                print("Verification only; no target drive accessed.")
                return
            root = removable_fat(args.copy_to)
            check(not args.pack.resolve().is_relative_to(root) and not ROOT.is_relative_to(root),
                  "refusing to write onto the source drive")
            changed = copy_pack(z, root, hashes)
            print(f"Read-back OK: {changed} copied, {len(hashes)-changed} identical. Safe to eject.")
    except (OSError, ValueError, BadZipFile) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()

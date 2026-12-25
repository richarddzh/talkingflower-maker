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

from check_recordings import BASE_COUNT, BOOK, EXTRA_COUNT, INDEX, LINES, ROOT, SPEAKER, SUMS, check, load_catalog, verify_pack


# Only known factory files may be replaced during upgrades.
STOCK_FILES = {
    "VOICE/SYS/NOMUSIC.WAV": {"373505dc03752a36665137e07f9db20896e5f63b292e19606d7572851019b94f"},
    INDEX: {"7a83eb942bd8f8725eb569e5001a68cb32228bb3f956322994e0ca732709f4d9",
            "b29e73c064b3f77b4892739488b9d18442e79d8ec2567cc5a53cac72f1163e46",
            "28029e965bb1dffcdab44a3d7abcd03233ed6daca2d42a2837171166d7f6c901",
            "eda2050efa6cb13bbf4dfe75c59d7f84e4794a982000c20e89dc68ac475dc72b",
            "6589d9ef712f60b788702930f7ad1bdf4ea0baaf5beb82bafe917e600ead7a66",
            "84d39e08339e9be8eac5d7258ef0876b47a7cd8cf408b8cce2c239dc9af3e06e",
            "20d25f345e54320cd580ddb68ff73aae8a919a899810b586da34016466e86cce",
            "19a82ab07513454d9a14f957e0a92bdd116e67c85e820bc2049c0e70e90ea59c"},
    SUMS: {"9958ed4f8a401825c690e6e43741d5ccafbaabb88f1a07f2f15e2d36055a5b82",
           "0bf95d5c646cce8f5ece3ec5cb6b669c942c58997a3b6e2d77215f26c15ebf8f",
           "1d93b92c1e37fafd4c27cdf359efa72fedf2fb9e98b84add4f9c8b6c0f796532",
           "eefad56d356527570e86ac7de39a7a48982e077c26e69bcb25322d565a06a041",
           "5b5befd71cc57f792ec3f058c9b6552ad50810af1a80f1a07fc5431e766912c1",
           "0f0c04d2aa3dc0950f76cc9c669d0b1564c62a55f6372edfb85ed385a68c41b6",
           "92e7f7d35c8c3aeed1e2dfb51e49f0e30c7752b81737e0364de69e2584f5766c",
           "e1c2cbc5a3547a017da3b0321c8e5a07497e0a329cb07af67f952de7c4e78089",
           "3231a0c76da1c3bcb44c11545652e40a5b3ecdc791ab4e1a024799649106c59e",
           "66bc4ecf24e38d2ab5702e587a033096339e5628d4bdf37a4522c4d1f00326e0",
           "ae473c2568b5b063dbdab94daee85a3533feac6c65417cc734ef8eb632355d69",
           "b90a1acb3aa327ad6ac68382482cf28203010e7f07da09099500da7ee2ea28bd"},
    LINES: {"d8935f80bf0df441ab25cc358e4276280d00bcef62f4ca05d7b188e71b4bf601",
            "c8eca0158c5cfbed3a415925414c7a61a213819efff0c3ccb172fd00ccae6ab2",
            "314afd2c4d1c340071c8b120d7b8f7774d569aeffa8e9850a8846939f04628fc",
            "3dcf45fdfe84572489473345b29785c2e0a6ccb9a2adb0ca8c7d0c4454fcd340",
            "3909f222d9565470d82cdbb9635cecd99d03d04ba0d735b1ca31e181ffcfc787",
            "71aec3efcac0be627632e4f07bc1b8204491e74897c4dda70978b665719f1a1a",
            "a55282fcdfb8bd03771f233fcc05e40dba53a5258a939ad854812dfec5bd0e68",
            "67d922413c89123fc11e1e5e2efe8e509dbc771157f2aa9f61981c8530204a73",
            "66813b2e4786014495183aa3521543d5ae95a0c0077e43463767f8923dfb3162",
            "90b2008f26feed55bb0cfcc20acccd435e64e10fb96e894673101132723c4fd1"},
    BOOK: {"ab702e64363040a95e38b2694c06bcc8ac35451a258110cc574e1bc268fabc9d",
           "b6ba06ba8cd142ec72a45db13e7c944df647ceaa4995855da4514fb5b1505365",
           "9acc09fa9ab0b966f013a87d34db5f7795d1b6c3604539983dc8d9c6a4562ccb",
           "b73345638dfd8dec8261c5b22992363698dfaf617870a67eea6428444a27e8e6",
           "90a244bd70c21e3fe9c8194e3d10caef06bfa47c6bbbf2372d850b310018e5e5"},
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
            check(old in STOCK_FILES.get(name, ()),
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
        with ZipFile(args.pack) as z:
            rows = load_catalog(len(z.infolist()) == BASE_COUNT + EXTRA_COUNT + 4)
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

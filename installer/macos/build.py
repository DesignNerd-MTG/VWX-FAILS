#!/usr/bin/env python3
"""Build a deterministic offline macOS ZIP from the authoritative 2.0.2 VSMs."""
import argparse
import hashlib
from pathlib import Path
import zipfile
import setup

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
NAME = "VWX-FAILS-2.0.2-macOS-rc1"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--output", type=Path, default=ROOT / "dist" / (NAME + ".zip"))
args = parser.parse_args()
files = setup.payload(ROOT)  # Validate exact payload identity, hashes and order.
assert len(files) == 11
rows = setup.MANIFEST_RE.findall((ROOT / "PACKAGE_MANIFEST.txt").read_text(encoding="utf-8"))
entries = [(HERE / "setup.py", "setup.py", 0o644),
           (HERE / "Install-VWX-FAILS.command", "Install-VWX-FAILS.command", 0o755),
           (HERE / "README.md", "INSTALL.md", 0o644),
           (ROOT / "PACKAGE_MANIFEST.txt", "PACKAGE_MANIFEST.txt", 0o644)]
entries.extend((ROOT / relative, relative, 0o644) for relative, _ in rows)
args.output.parent.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(args.output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
    for path, relative, mode in entries:
        info = zipfile.ZipInfo(NAME + "/" + relative, (2026, 12, 15, 0, 0, 0))
        info.create_system = 3
        info.external_attr = (0o100000 | mode) << 16
        archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
with zipfile.ZipFile(args.output) as archive:
    assert archive.testzip() is None
    assert all(hashlib.sha256(archive.read(NAME + "/" + path)).hexdigest() == expected for path, expected in rows)
print(hashlib.sha256(args.output.read_bytes()).hexdigest(), args.output)

"""Compute the SHA-256 of a file (or every file inside a zip/.o2r).

Usage:
    python -m tools.hash_file path/to/BattleShip.o2r
    python -m tools.hash_file path/to/baserom.us.z64
    python -m tools.hash_file --inside path/to/some.zip   # also lists entries

Paste the resulting hash into config.yaml under o2r.canonical_sha256 or
rom.sha256_blocklist.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import zipfile


def sha256_path(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def sha256_inside(path: str) -> list[tuple[str, int, str]]:
    out = []
    with zipfile.ZipFile(path) as zf:
        for entry in zf.infolist():
            if entry.is_dir():
                continue
            h = hashlib.sha256()
            with zf.open(entry) as f:
                while True:
                    chunk = f.read(1024 * 1024)
                    if not chunk:
                        break
                    h.update(chunk)
            out.append((entry.filename, entry.file_size, h.hexdigest()))
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("path")
    p.add_argument("--inside", action="store_true",
                   help="Also list per-entry hashes if PATH is a zip/.o2r")
    args = p.parse_args()

    print(f"file: {args.path}")
    print(f"sha256: {sha256_path(args.path)}")
    if args.inside:
        try:
            entries = sha256_inside(args.path)
        except zipfile.BadZipFile:
            print("(not a zip / .o2r container)", file=sys.stderr)
            return 0
        print(f"entries: {len(entries)}")
        for name, size, sha in entries:
            print(f"  {sha}  {size:>12}  {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

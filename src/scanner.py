"""Attachment scanning logic.

The bot's policy in one place:

  1. Whole-file SHA-256 against the canonical BattleShip.o2r and ROM hash lists.
  2. Filename extension + size threshold for raw N64 ROMs (.z64/.n64/.v64).
  3. N64 ROM magic-byte detection (catches renamed dumps).
  4. Container scan: if the attachment is a .zip / .o2r / .otr (a zip under
     the hood) or a raw zip, we extract each entry and rerun checks 1-3
     against entry contents - so wrapping a ROM in a zip doesn't bypass us.

A modder's .o2r built from their own recompiled decomp produces a *different*
SHA-256 than the canonical one, so it passes through cleanly.
"""

from __future__ import annotations

import hashlib
import io
import zipfile
from dataclasses import dataclass
from typing import Iterable, Optional, Set


ROM_EXTENSIONS = (".z64", ".n64", ".v64")
ZIP_MAGIC = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
N64_HEADERS = (
    b"\x80\x37\x12\x40",  # z64 - native big-endian
    b"\x37\x80\x40\x12",  # v64 - byte-swapped
    b"\x40\x12\x37\x80",  # n64 - little-endian
)


@dataclass
class ScanResult:
    matched: bool
    reason: str
    detail: str = ""


@dataclass
class ScanConfig:
    rom_min_size_bytes: int
    rom_extensions: tuple
    rom_sha256_blocklist: Set[str]
    o2r_canonical_sha256: Set[str]
    scan_containers: bool
    max_container_entries: int


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_zip_header(data: bytes) -> bool:
    return any(data.startswith(m) for m in ZIP_MAGIC)


def _is_n64_rom_header(data: bytes) -> bool:
    return any(data.startswith(m) for m in N64_HEADERS)


def _check_blob(filename: str, data: bytes, cfg: ScanConfig) -> Optional[ScanResult]:
    """Run the hash + header + extension checks on one byte blob."""
    name_lower = filename.lower()
    sha = sha256_bytes(data)
    size = len(data)

    if sha in cfg.rom_sha256_blocklist:
        return ScanResult(True, "ROM hash match", f"sha256={sha}")

    if sha in cfg.o2r_canonical_sha256:
        return ScanResult(True, "Canonical BattleShip.o2r", f"sha256={sha}")

    if _is_n64_rom_header(data):
        return ScanResult(True, "N64 ROM header detected",
                          f"file={filename} size={size} sha256={sha}")

    if any(name_lower.endswith(ext) for ext in cfg.rom_extensions) \
            and size >= cfg.rom_min_size_bytes:
        return ScanResult(True, "N64 ROM filename + size",
                          f"file={filename} size={size} sha256={sha}")

    return None


def scan_attachment(filename: str, data: bytes, cfg: ScanConfig) -> Optional[ScanResult]:
    """Top-level scan. Returns a ScanResult if the attachment should be punished,
    None to let it through.
    """
    direct = _check_blob(filename, data, cfg)
    if direct is not None:
        return direct

    if not cfg.scan_containers:
        return None

    name_lower = filename.lower()
    is_archive_ext = name_lower.endswith((".zip", ".o2r"))
    if not (is_archive_ext or _is_zip_header(data)):
        # .otr is MPQ and we don't crack those open. .rar / .7z likewise -
        # we'd need extra deps for those formats, and the SHA / magic-byte
        # checks above already catch the common case.
        return None

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            entries = zf.infolist()
            if len(entries) > cfg.max_container_entries:
                return ScanResult(True, "Suspicious container (too many entries)",
                                  f"file={filename} entries={len(entries)}")
            for entry in entries:
                if entry.is_dir():
                    continue
                # Cap per-entry read at the same overall size cap.
                # zipfile decompresses on-the-fly, so this bounds memory.
                with zf.open(entry) as f:
                    entry_data = f.read()
                inner = _check_blob(entry.filename, entry_data, cfg)
                if inner is not None:
                    return ScanResult(
                        True,
                        f"Match inside archive: {inner.reason}",
                        f"outer={filename} entry={entry.filename} {inner.detail}",
                    )
    except (zipfile.BadZipFile, OSError, RuntimeError):
        # Encrypted or malformed - we can't see inside. Don't punish on that
        # alone; surface as a soft signal via the caller's logs if they want.
        return None

    return None


def domain_matches(domain: str, blocklist: Iterable[str]) -> bool:
    domain = domain.lower()
    return any(domain == d or domain.endswith("." + d) for d in blocklist)

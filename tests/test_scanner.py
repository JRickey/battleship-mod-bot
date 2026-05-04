"""Tests for the scanner. Run with `pytest` from the project root.

These tests build small synthetic fixtures rather than real ROMs / .o2r files
so they can run anywhere (CI, no baserom present).
"""

from __future__ import annotations

import io
import zipfile

from src.scanner import (
    ScanConfig,
    domain_matches,
    scan_attachment,
    sha256_bytes,
)


def cfg_with(*, canonical_o2r=(), rom_hashes=(), scan_containers=True):
    return ScanConfig(
        rom_min_size_bytes=4 * 1024 * 1024,
        rom_extensions=(".z64", ".n64", ".v64"),
        rom_sha256_blocklist=set(rom_hashes),
        o2r_canonical_sha256=set(canonical_o2r),
        scan_containers=scan_containers,
        max_container_entries=2000,
    )


def _zip_bytes(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


# --- Direct (non-container) checks ---------------------------------------

def test_n64_rom_header_caught_even_with_innocent_extension():
    fake_rom = b"\x80\x37\x12\x40" + b"\x00" * 1024
    res = scan_attachment("totally_safe.txt", fake_rom, cfg_with())
    assert res is not None and res.matched
    assert "ROM" in res.reason


def test_n64_rom_extension_under_size_threshold_passes():
    tiny = b"\x00" * 1024  # under 4 MiB
    res = scan_attachment("homebrew.z64", tiny, cfg_with())
    assert res is None


def test_n64_rom_extension_over_threshold_caught():
    # Pad to >4 MiB, no N64 magic - must still hit the extension+size rule.
    blob = b"\xff" * (4 * 1024 * 1024 + 1)
    res = scan_attachment("dump.z64", blob, cfg_with())
    assert res is not None and res.matched
    assert "filename" in res.reason or "ROM" in res.reason


def test_canonical_o2r_hash_caught():
    blob = _zip_bytes({"shaders/foo": b"x" * 32})
    sha = sha256_bytes(blob)
    res = scan_attachment("BattleShip.o2r", blob, cfg_with(canonical_o2r=[sha]))
    assert res is not None and res.matched
    assert "Canonical" in res.reason


def test_modder_o2r_passes_through():
    blob = _zip_bytes({"mods/myedit": b"hello world"})
    res = scan_attachment("MyMod.o2r", blob, cfg_with(canonical_o2r=["deadbeef" * 8]))
    assert res is None  # different SHA, no banned content inside


def test_specific_rom_sha_blocklist():
    blob = b"\x00" * 100
    sha = sha256_bytes(blob)
    res = scan_attachment("anything.bin", blob, cfg_with(rom_hashes=[sha]))
    assert res is not None and "ROM hash" in res.reason


# --- Container scanning ---------------------------------------------------

def test_rom_inside_zip_caught():
    fake_rom = b"\x80\x37\x12\x40" + b"\x00" * 8192
    blob = _zip_bytes({"folder/baserom.us.z64": fake_rom})
    res = scan_attachment("totally_innocent.zip", blob, cfg_with())
    assert res is not None and res.matched
    assert "inside archive" in res.reason


def test_canonical_o2r_inside_zip_caught():
    inner = _zip_bytes({"shaders/x": b"y" * 16})
    inner_sha = sha256_bytes(inner)
    outer = _zip_bytes({"BattleShip.o2r": inner})
    res = scan_attachment("release.zip", outer,
                          cfg_with(canonical_o2r=[inner_sha]))
    assert res is not None and res.matched
    assert "Canonical" in res.reason


def test_container_scan_disabled_lets_rom_in_zip_pass():
    fake_rom = b"\x80\x37\x12\x40" + b"\x00" * 8192
    blob = _zip_bytes({"baserom.us.z64": fake_rom})
    res = scan_attachment("inside.zip", blob, cfg_with(scan_containers=False))
    assert res is None


def test_malformed_zip_passes_silently():
    blob = b"PK\x03\x04 garbage that is not a real zip"
    res = scan_attachment("broken.zip", blob, cfg_with())
    assert res is None


# --- Domain matcher -------------------------------------------------------

def test_domain_match_exact():
    assert domain_matches("mediafire.com", ["mediafire.com"])
    assert domain_matches("MediaFire.com", ["mediafire.com"])  # case-insensitive
    assert domain_matches("www.mediafire.com", ["mediafire.com"])
    assert not domain_matches("mediafire.com.evil.tld", ["mediafire.com"])
    assert not domain_matches("notmediafire.com", ["mediafire.com"])


def test_domain_match_subdomain_only():
    assert domain_matches("dl.mega.nz", ["mega.nz"])
    assert not domain_matches("megaohm.com", ["mega.nz"])

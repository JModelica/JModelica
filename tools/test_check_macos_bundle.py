"""Tests for the reading of Mach-O files in tools/check_macos_bundle.py."""

from __future__ import annotations

import struct

import pytest

from check_macos_bundle import (
    CPU_TYPES,
    LC_BUILD_VERSION,
    LC_CODE_SIGNATURE,
    archive_members,
    problems_of,
)


def macho(arch: str = "aarch64", macos: tuple[int, int] = (11, 0), *, signed: bool = True) -> bytes:
    version = macos[0] << 16 | macos[1] << 8
    commands = [struct.pack("<6I", LC_BUILD_VERSION, 24, 1, version, version, 0)]
    if signed:
        commands.append(struct.pack("<4I", LC_CODE_SIGNATURE, 16, 0, 0))
    header = struct.pack("<8I", 0xFEEDFACF, CPU_TYPES[arch], 0, 1, len(commands), 0, 0, 0)
    return header + b"".join(commands)


def test_good():
    assert problems_of(macho(), "aarch64", signed=True) == []
    assert problems_of(macho(macos=(10, 15)), "aarch64") == []


@pytest.mark.parametrize(("data", "problem"), [
    (macho("x86_64"), "is not for aarch64"),
    (macho(macos=(14, 2)), "is for macOS 14.2 or later"),
    (macho(signed=False), "is not signed"),
    (b"\x7fELF" + bytes(60), "is not a 64-bit Mach-O file for one processor"),
])
def test_bad(data, problem):
    assert problems_of(data, "aarch64", signed=True) == [problem]


def test_archive_members():
    def member(name: str, content: bytes) -> bytes:
        padded = name.encode().ljust(12, b"\0")
        size = len(padded) + len(content)
        header = f"{'#1/12':16}{'0':12}{'0':6}{'0':6}{'644':8}{size:<10}`\n".encode()
        return header + padded + content + b"\n" * (size % 2)

    data = b"!<arch>\n" + member("__.SYMDEF", b"xy") + member("a.o", b"odd") + member("b.o", b"even")
    assert list(archive_members(data)) == [("a.o", b"odd"), ("b.o", b"even")]

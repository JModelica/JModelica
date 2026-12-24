#!/usr/bin/env python3
"""Check a macOS bundle on Linux, as far as that is possible.

It checks that every binary in the bundle is for the right processor and for macOS 11, and
that Java is signed. Then it compiles the models of tools/check_bundle.py to FMUs, with the
jars, makefile, headers and libraries of the bundle, but with the Java of this machine, and
with zig in the place of Apple's compiler. A symbol that is missing from the libraries, or
that macOS 11 does not have, is an error there.

What this cannot do is run any of it. For that, tools/check_bundle.py has to run on a Mac.

Usage
-----
    python tools/check_macos_bundle.py dist/staging/jmodelica-2.15-macos-aarch64

Java, make and zig have to be on the PATH.
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
import tempfile
import zipfile
from collections.abc import Iterator
from pathlib import Path

from check_bundle import CASES, Case, run_compiler

NEWEST_MACOS = (11, 0)
CPU_TYPES = {"x86_64": 0x01000007, "aarch64": 0x0100000C}

MACHO_64 = 0xFEEDFACF
LC_CODE_SIGNATURE = 0x1D
LC_VERSION_MIN_MACOSX = 0x24
LC_BUILD_VERSION = 0x32


def archive_members(data: bytes) -> Iterator[tuple[str, bytes]]:
    """The files in a static library, in the format that Apple's tools use."""
    position = 8
    while position < len(data):
        header = data[position:position + 60]
        name, size = header[:16].decode().rstrip(), int(header[48:58])
        content = data[position + 60:position + 60 + size]
        if name.startswith("#1/"):
            length = int(name[3:])
            name, content = content[:length].rstrip(b"\0").decode(), content[length:]
        if not name.startswith("__.SYMDEF"):
            yield name, content
        position += 60 + size + size % 2


def binaries(path: Path) -> Iterator[tuple[str, bytes]]:
    """The binaries that are in a file, with a name to report each under."""
    data = path.read_bytes()
    if data.startswith(b"!<arch>\n"):
        for name, content in archive_members(data):
            yield f"{path.name}({name})", content
    elif path.suffix == ".dylib" or data[:4] in (
            b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\x7fELF"):
        yield path.name, data


def load_commands(data: bytes) -> dict[int, bytes]:
    count = struct.unpack_from("<I", data, 16)[0]
    commands, position = {}, 32
    for _ in range(count):
        command, size = struct.unpack_from("<II", data, position)
        commands[command] = data[position:position + size]
        position += size
    return commands


def problems_of(data: bytes, arch: str, *, signed: bool = False) -> list[str]:
    """Why a binary would not work on a Mac with this processor and macOS 11."""
    if len(data) < 32 or struct.unpack_from("<I", data)[0] != MACHO_64:
        return ["is not a 64-bit Mach-O file for one processor"]
    problems = []
    if struct.unpack_from("<I", data, 4)[0] != CPU_TYPES[arch]:
        problems.append(f"is not for {arch}")
    commands = load_commands(data)
    if LC_BUILD_VERSION in commands:
        version = struct.unpack_from("<I", commands[LC_BUILD_VERSION], 12)[0]
    elif LC_VERSION_MIN_MACOSX in commands:
        version = struct.unpack_from("<I", commands[LC_VERSION_MIN_MACOSX], 8)[0]
    else:
        version = None
        problems.append("does not say which macOS it is for")
    if version is not None and (version >> 16, version >> 8 & 0xFF) > NEWEST_MACOS:
        problems.append(f"is for macOS {version >> 16}.{version >> 8 & 0xFF} or later")
    if signed and LC_CODE_SIGNATURE not in commands:
        problems.append("is not signed")
    return problems


def check_binaries(home: Path, arch: str) -> list[str]:
    problems, count = [], 0
    for path in sorted(home.rglob("*")):
        # The Modelica Standard Library comes with libraries for other platforms.
        if path.is_symlink() or not path.is_file() or (home / "ThirdParty/MSL") in path.parents:
            continue
        for name, data in binaries(path):
            count += 1
            signed = (home / "runtime") in path.parents
            problems += [f"{name} {p}" for p in problems_of(data, arch, signed=signed)]
    print(f"{count} binaries, {len(problems)} problems")
    return problems if count else ["there are no binaries"]


def check_link(home: Path, arch: str, case: Case, tmp: Path) -> list[str]:
    """Compile a model to an FMU for macOS."""
    commands = tmp / "commands"
    commands.mkdir()
    for name, language in (("gcc", "cc"), ("g++", "c++")):
        script = commands / name
        script.write_text(f'#!/bin/sh\nexec zig {language} '
                          f'-target {arch}-macos.{NEWEST_MACOS[0]}.{NEWEST_MACOS[1]} "$@"\n')
        script.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k != "SUNDIALS_HOME"}
    env["PATH"] = f"{commands}{os.pathsep}{env['PATH']}"
    env["JMODELICA_HOME"] = str(home)
    env["MODELICAPATH"] = str(home / "ThirdParty/MSL")
    compiler = ["java", "-Xss32m", "-cp", f"{home}/lib/*",
                "org.jmodelica.modelica.compiler.ModelicaCompiler",
                "-platform=darwin64",
                # The compiler would compile the function for macOS, and run it here.
                "-opt=external_constant_evaluation:0"]
    out = tmp / "out"
    out.mkdir()
    with zipfile.ZipFile(run_compiler(compiler, env, case, out)) as fmu:
        names = [n for n in fmu.namelist() if n.endswith(".dylib")]
        if len(names) != 1:
            return [f"the FMU has {len(names)} libraries"]
        return [f"the library {p}" for p in problems_of(fmu.read(names[0]), arch)]


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("home", type=Path, help="the bundle")
    args = parser.parse_args()
    home = args.home.resolve()
    arch = next((a for a in CPU_TYPES if home.name.endswith(f"-macos-{a}")), None)
    if arch is None:
        parser.error(f"{home.name} does not end in the name of a macOS platform")

    problems = check_binaries(home, arch)
    # Some models are in there more than once, to simulate them with other parameters.
    cases = {(case.model, case.target, case.fmi): case for case in CASES}
    for case in cases.values():
        with tempfile.TemporaryDirectory() as tmp:
            try:
                found = check_link(home, arch, case, Path(tmp))
            except RuntimeError as error:
                found = [str(error)]
        print(f"{'FAIL' if found else 'ok  '} {case.model} (FMI {case.fmi} {case.target})", flush=True)
        problems += found

    for problem in problems:
        print(f"     {problem}")
    if not problems:
        print("\nThis bundle did not run on a Mac here. Its FMUs link, and its binaries are for "
              f"{arch} and macOS {NEWEST_MACOS[0]}.{NEWEST_MACOS[1]}.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

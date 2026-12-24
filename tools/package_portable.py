#!/usr/bin/env python3
"""Assemble a self-contained, relocatable JModelica bundle.

The result is one archive per (operating system, architecture) that unpacks and
runs with no installation step, no system JDK, and no system Sundials or LAPACK:

    jmodelica-2.15-linux-x86_64/
      bin/jmodelica            launcher, resolves its own root at runtime
      runtime/                 minimal JRE built by jlink from the build JDK
      lib/                     compiler jars
      lib/RuntimeLibrary/      static libraries every FMU is linked with
      include/, Makefiles/     what the generated C is compiled with
      CodeGenTemplates/
      ThirdParty/              Sundials, cminpack, FMI headers and the Modelica
                               Standard Library
      ucrt64/                  C compiler (Windows only)

This tree is what JMODELICA_HOME points at, and is the CMake install tree plus
the Java parts.

Compiling a Modelica model to an FMU means compiling generated C, so a C
compiler and make are needed. Linux and macOS have a standard one to install;
Windows does not, so the Windows bundle carries its own.

Usage
-----
    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
    cmake --build build && cmake --install build
    (cd Compiler && ./gradlew assemble)
    python tools/package_portable.py --version 2.15

tools/check_bundle.py then checks that the result works.

The macOS bundles can be made on Linux, with a runtime library built with
cmake/macos-cross.cmake and a JDK for that Mac, which is unpacked but not run:

    python tools/package_portable.py --version 2.15 --home build-macos/install \
        --target-jdk jdk-21.0.13.1+2/Contents/Home

tools/check_macos_bundle.py checks as much of it as is possible without a Mac.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

# From `jdeps --print-module-deps` on Compiler.jar, plus the zip file system,
# which is loaded by name.
JLINK_MODULES = ["java.base", "java.desktop", "jdk.zipfs"]


def normalised_arch(machine: str) -> str:
    """Return a stable architecture name.

    ``platform.machine()`` reports the same architecture under several names
    depending on the OS and the Python build — ``AMD64`` on Windows, ``x86_64``
    on Linux, ``arm64`` on macOS and ``aarch64`` on Linux for the same chip.
    Release asset names must not inherit that inconsistency.
    """
    machine = machine.lower()
    return {
        "amd64": "x86_64",
        "x64": "x86_64",
        "x86-64": "x86_64",
        "arm64": "aarch64",
        "armv8": "aarch64",
        "armv8l": "aarch64",
    }.get(machine, machine)


def normalised_os(system: str) -> str:
    system = system.lower()
    return {"darwin": "macos"}.get(system, system)


def run(command: list[str]) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, check=True)


def jdk_platform(jdk: Path) -> tuple[str, str]:
    """The operating system and architecture that a JDK is for."""
    release = (jdk / "release").read_text(encoding="utf-8")
    values = dict(re.findall(r'^(\w+)="(.*)"$', release, re.MULTILINE))
    return normalised_os(values["OS_NAME"]), normalised_arch(values["OS_ARCH"])


def build_runtime(destination: Path, target_jdk: Path | None = None) -> None:
    """Build a minimal Java runtime with jlink.

    It is for the platform of the JDK that jlink is from, or of target_jdk, which has to
    be of the same version.
    """
    jlink = shutil.which("jlink")
    if jlink is None:
        raise SystemExit(
            "jlink not found. A full JDK is required to build the bundle; a JRE "
            "is not enough. Set JAVA_HOME to a JDK and put its bin on PATH."
        )

    if destination.exists():
        shutil.rmtree(destination)

    modules, strip = [], "--strip-debug"
    if target_jdk is not None:
        modules = ["--module-path", str(target_jdk / "jmods")]
        # Not from the native libraries: objcopy only knows those of its own platform, and
        # changing one breaks its signature, without which Apple silicon does not load it.
        strip = "--strip-java-debug-attributes"

    run(
        [
            jlink,
            *modules,
            "--add-modules",
            ",".join(JLINK_MODULES),
            strip,
            "--no-man-pages",
            "--no-header-files",
            "--compress=zip-6",
            "--output",
            str(destination),
        ]
    )


def copy_tree(source: Path, destination: Path, *, description: str) -> int:
    if not source.is_dir():
        raise SystemExit(f"{description} not found at {source}")
    shutil.copytree(source, destination, dirs_exist_ok=True, symlinks=False)
    return sum(1 for _ in destination.rglob("*") if _.is_file())


LAUNCHER_SH = """#!/bin/sh
# JModelica launcher. Resolves its own installation root so the bundle can be
# unpacked anywhere; nothing here is baked in at build time.
set -eu

target=$0
# Follow symlinks so `ln -s .../bin/jmodelica /usr/local/bin/jmodelica` works.
while [ -L "$target" ]; do
    link=$(readlink "$target")
    case $link in
        /*) target=$link ;;
        *)  target=$(dirname "$target")/$link ;;
    esac
done

JMODELICA_HOME=$(cd -- "$(dirname -- "$target")/.." && pwd)
export JMODELICA_HOME

JAVA_HOME=$JMODELICA_HOME/runtime
export JAVA_HOME

MODELICAPATH=$JMODELICA_HOME/ThirdParty/MSL${MODELICAPATH:+:$MODELICAPATH}
export MODELICAPATH

if [ "${1:-}" = --version ]; then
    cat "$JMODELICA_HOME/version.txt"
    exit 0
fi

# The stack is for deeply nested models. JMODELICA_JAVA_OPTS comes last so that
# it can override this, or raise the heap limit with -Xmx.
# shellcheck disable=SC2086 # the options are meant to be split
exec "$JAVA_HOME/bin/java" -Xss32m ${JMODELICA_JAVA_OPTS:-} \\
    -cp "$JMODELICA_HOME/lib/*" \\
    org.jmodelica.modelica.compiler.ModelicaCompiler "$@"
"""

LAUNCHER_BAT = """@echo off
rem JModelica launcher. Resolves its own installation root so the bundle can be
rem unpacked anywhere; nothing here is baked in at build time.
setlocal

for %%I in ("%~dp0..") do set "JMODELICA_HOME=%%~fI"
set "JAVA_HOME=%JMODELICA_HOME%\\runtime"
set "MODELICAPATH=%JMODELICA_HOME%\\ThirdParty\\MSL;%MODELICAPATH%"

if "%~1"=="--version" (
    type "%JMODELICA_HOME%\\version.txt"
    exit /b 0
)

rem The bundled C compiler, unless MINGW_HOME chooses another. GCC finds its own
rem DLLs through PATH.
if not defined MINGW_HOME if exist "%JMODELICA_HOME%\\ucrt64\\bin\\gcc.exe" set "MINGW_HOME=%JMODELICA_HOME%\\ucrt64"
if defined MINGW_HOME set "PATH=%MINGW_HOME%\\bin;%PATH%"

"%JAVA_HOME%\\bin\\java.exe" -Xss32m %JMODELICA_JAVA_OPTS% -cp "%JMODELICA_HOME%\\lib\\*" ^
    org.jmodelica.modelica.compiler.ModelicaCompiler %*
"""


def write_launchers(root: Path) -> None:
    bin_dir = root / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)

    sh = bin_dir / "jmodelica"
    sh.write_text(LAUNCHER_SH, newline="\n", encoding="utf-8")
    sh.chmod(0o755)

    bat = bin_dir / "jmodelica.bat"
    # CRLF: cmd.exe misparses a batch file with bare LF line endings.
    bat.write_text(LAUNCHER_BAT, newline="\r\n", encoding="utf-8")


def archive(root: Path, output_dir: Path, name: str, *, use_zip: bool) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)

    if use_zip:
        path = output_dir / f"{name}.zip"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for item in sorted(root.rglob("*")):
                zf.write(item, Path(name) / item.relative_to(root))
        return path

    path = output_dir / f"{name}.tar.gz"
    with tarfile.open(path, "w:gz", compresslevel=9) as tf:
        # A fixed arcname prefix keeps the archive from unpacking into the
        # current directory, and sorting makes the output reproducible.
        tf.add(root, arcname=name, recursive=True)
    return path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path("build/install"),
                        help="the CMake install tree (default: build/install)")
    parser.add_argument("--compiler-dir", type=Path, default=Path("Compiler/build/libs"),
                        help="where the compiler jars are")
    parser.add_argument("--mingw-dir", type=Path, default=None,
                        help="a MinGW-w64 toolchain to include (Windows)")
    parser.add_argument("--target-jdk", type=Path, default=None,
                        help="a JDK of the platform that the bundle is for, if that is not this one")
    parser.add_argument("--version", required=True)
    parser.add_argument("--output", type=Path, default=Path("dist"))
    parser.add_argument(
        "--staging",
        type=Path,
        default=None,
        help="where to assemble the tree (default: <output>/staging)",
    )
    args = parser.parse_args()

    if args.target_jdk is not None:
        target_os, target_arch = jdk_platform(args.target_jdk)
    else:
        target_os = normalised_os(platform.system())
        target_arch = normalised_arch(platform.machine())
    name = f"jmodelica-{args.version}-{target_os}-{target_arch}"

    print(f"Packaging {name}")
    print(f"  host: {platform.platform()}")

    staging = (args.staging or args.output / "staging") / name
    if staging.exists():
        shutil.rmtree(staging)

    print("Collecting the runtime library...")
    if not (args.home / "lib" / "RuntimeLibrary").is_dir():
        raise SystemExit(
            f"No runtime library in {args.home}. Build and install it first:\n"
            f"    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release\n"
            f"    cmake --build build && cmake --install build"
        )
    count = copy_tree(args.home, staging, description="CMake install tree")
    print(f"  {count} file(s)")

    print("Building the Java runtime with jlink...")
    build_runtime(staging / "runtime", args.target_jdk)

    print("Collecting the compiler jars...")
    jars = sorted(args.compiler_dir.glob("*.jar")) if args.compiler_dir.is_dir() else []
    if not jars:
        raise SystemExit(
            f"No jars in {args.compiler_dir}. Build the compiler first:\n"
            f"    cd Compiler && ./gradlew build"
        )
    lib = staging / "lib"
    lib.mkdir(parents=True, exist_ok=True)
    for jar in jars:
        shutil.copy2(jar, lib / jar.name)
    print(f"  {len(jars)} jar(s)")

    if args.mingw_dir is not None:
        print("Collecting the C compiler...")
        if not (args.mingw_dir / "bin" / "gcc.exe").is_file():
            raise SystemExit(f"No bin/gcc.exe in {args.mingw_dir}")
        # MSYS2's GCC finds its headers wherever it is moved to, but only in a
        # directory with the name it was built for.
        count = copy_tree(args.mingw_dir, staging / "ucrt64", description="MinGW-w64")
        print(f"  {count} file(s)")

    print("Writing the launchers...")
    write_launchers(staging)

    for filename in ("LICENSE", "README.md", "CHANGELOG.txt"):
        source = Path(filename)
        if source.is_file():
            shutil.copy2(source, staging / filename)

    # Read by the compiler, which writes it into every FMU.
    (staging / "version.txt").write_text(f"{args.version}\n", encoding="utf-8")

    needs = (
        "Includes a MinGW-w64 C compiler, so nothing else is needed."
        if args.mingw_dir is not None
        else "Needs a C/C++ compiler and make on the PATH, because compiling a\n"
             "Modelica model to an FMU compiles generated C."
    )
    (staging / "BUNDLE-INFO.txt").write_text(
        f"JModelica {args.version}\n"
        f"Platform: {target_os}-{target_arch}\n"
        f"Built on: {platform.platform()}\n"
        f"Java runtime: bundled (jlink)\n"
        f"\n"
        f"Relocatable: unpack anywhere and run bin/jmodelica.\n"
        f"\n"
        f"{needs}\n",
        encoding="utf-8",
    )

    print("Creating the archive...")
    path = archive(
        staging, args.output, name, use_zip=(target_os == "windows")
    )
    digest = sha256(path)
    (args.output / f"{path.name}.sha256").write_text(
        f"{digest}  {path.name}\n", encoding="utf-8"
    )

    size_mb = path.stat().st_size / (1024 * 1024)
    print(f"\n{path}  ({size_mb:.1f} MiB)")
    print(f"sha256  {digest}")

    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as handle:
            handle.write(f"archive={path}\n")
            handle.write(f"name={name}\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())

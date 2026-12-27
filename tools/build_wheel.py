#!/usr/bin/env python3
"""Build a Python wheel that contains a complete JModelica installation.

After `pip install jmodelica-<version>-<platform>.whl`, this works, with nothing
else to install than a C compiler (and on Windows not even that):

    from pymodelica import compile_fmu
    fmu = compile_fmu("MyModel", "MyModel.mo", target="cs")

The wheel is the packages pymodelica and pyjmi from Python/src, as far as they work,
with the tree that package_portable.py assembled in pymodelica/home. It also installs
a `jmodelica` command. Nothing in it depends on the version of Python.

Usage:
    python tools/package_portable.py --version 2.15.0
    python tools/build_wheel.py dist/staging/jmodelica-2.15.0-linux-x86_64

A wheel is a zip archive with a prescribed layout, which is less work to write
than to make a build backend include 20000 files that are not Python:
https://packaging.python.org/en/latest/specifications/binary-distribution-format/
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import os
import re
import sys
import zipfile
from pathlib import Path

from package_portable import sha256

ROOT = Path(__file__).resolve().parent.parent

# From the platform at the end of the name of the tree to what pip calls it. The
# Linux one follows from the container that the runtime is built in, see
# .github/workflows/bundle.yml, the macOS ones from JM_MACOS_VERSION in
# cmake/macos-cross.cmake.
PLATFORM_TAGS = {
    "linux-x86_64": "manylinux_2_28_x86_64",
    "linux-aarch64": "manylinux_2_28_aarch64",
    "macos-x86_64": "macosx_11_0_x86_64",
    "macos-aarch64": "macosx_11_0_arm64",
    "windows-x86_64": "win_amd64",
}

# What of Python/src works on Python 3, has tests in Python/tests, and is of use in a
# wheel. pymodelica needs nothing else, pyjmi.log needs numpy, pyjmi.optimization.dfo
# scipy, pyjmi.casadi_interface / pyjmi.linearization / pyjmi.optimization.fmux_casadi
# / pyjmi.optimization.polynomial CasADi 3, and pyjmi.ukf and the two common packages PyFMI.
MODULES = [
    "pymodelica/__init__.py",
    "pymodelica/__main__.py",
    "pymodelica/common/__init__.py",
    "pymodelica/compiler.py",
    "pymodelica/compiler_exceptions.py",
    "pymodelica/compiler_logging.py",
    "pymodelica/home.py",
    "pyjmi/__init__.py",
    "pyjmi/casadi_interface.py",
    "pyjmi/common/__init__.py",
    "pyjmi/linearization.py",
    "pyjmi/log/__init__.py",
    "pyjmi/log/jmi_log.py",
    "pyjmi/log/parser.py",
    "pyjmi/log/prettyprinter.py",
    "pyjmi/log/tree.py",
    "pyjmi/optimization/__init__.py",
    "pyjmi/optimization/dfo.py",
    "pyjmi/optimization/fmux_casadi.py",
    "pyjmi/optimization/func_eval.py",
    "pyjmi/optimization/polynomial.py",
    "pyjmi/optimization/thread_feval.py",
    "pyjmi/ukf.py",
]


def python_version(version: str) -> str:
    """The version in the form that Python requires (PEP 440).

    >>> python_version("2.15.0"), python_version("2.15.0-rc1"), python_version("0-ci")
    ('2.15.0', '2.15.0rc1', '0+ci')
    """
    match = re.fullmatch(r"(\d+(?:\.\d+)*)(?:-(.+))?", version)
    if match is None:
        raise SystemExit(f"Not a version number: {version}")
    release, suffix = match.groups()
    if suffix is None:
        return release
    if re.fullmatch(r"(a|b|rc)\d+", suffix):
        return release + suffix
    return release + "+" + re.sub(r"[^0-9a-z]+", ".", suffix.lower()).strip(".")


class Wheel:
    def __init__(self, path: Path) -> None:
        self.zip = zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9)
        self.record: list[str] = []

    def add(self, name: str, data: bytes, *, executable: bool = False) -> None:
        info = zipfile.ZipInfo(name)  # with a fixed date, for reproducible wheels
        info.compress_type = zipfile.ZIP_DEFLATED
        # pip makes the files that are executable in here executable.
        info.external_attr = (0o100755 if executable else 0o100644) << 16
        self.zip.writestr(info, data)
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=")
        quoted = f'"{name}"' if "," in name else name
        self.record.append(f"{quoted},sha256={digest.decode()},{len(data)}\n")

    def close(self, dist_info: str) -> None:
        name = f"{dist_info}/RECORD"
        self.zip.writestr(zipfile.ZipInfo(name), "".join(self.record) + f"{name},,\n")
        self.zip.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("home", type=Path, help="the tree that package_portable.py assembled")
    parser.add_argument("--output", type=Path, default=Path("dist"))
    args = parser.parse_args()

    platform = next((p for p in PLATFORM_TAGS if args.home.name.endswith("-" + p)), None)
    if platform is None:
        raise SystemExit(f"{args.home.name} does not end in a known platform")
    version = python_version((args.home / "version.txt").read_text(encoding="utf-8").strip())
    tag = f"py3-none-{PLATFORM_TAGS[platform]}"
    dist_info = f"jmodelica-{version}.dist-info"

    args.output.mkdir(parents=True, exist_ok=True)
    path = args.output / f"jmodelica-{version}-{tag}.whl"
    wheel = Wheel(path)
    for module in MODULES:
        wheel.add(module, (ROOT / "Python/src" / module).read_bytes())

    for source in sorted(args.home.rglob("*")):
        if source.is_file():
            wheel.add(f"pymodelica/home/{source.relative_to(args.home).as_posix()}",
                      source.read_bytes(),
                      executable=os.name != "nt" and os.access(source, os.X_OK))

    wheel.add(f"{dist_info}/METADATA", f"""\
Metadata-Version: 2.1
Name: jmodelica
Version: {version}
Summary: Compiler from Modelica models to FMUs
Home-page: https://github.com/JModelica/JModelica
License: CPL-1.0 OR GPL-3.0
Requires-Python: >=3.10
Description-Content-Type: text/markdown

{(ROOT / "Python/README.md").read_text(encoding="utf-8")}""".encode())
    wheel.add(f"{dist_info}/WHEEL", f"""\
Wheel-Version: 1.0
Generator: build_wheel.py
Root-Is-Purelib: false
Tag: {tag}
""".encode())
    wheel.add(f"{dist_info}/entry_points.txt",
              b"[console_scripts]\njmodelica = pymodelica.__main__:main\n")
    wheel.close(dist_info)

    (args.output / f"{path.name}.sha256").write_text(
        f"{sha256(path)}  {path.name}\n", encoding="utf-8")
    print(f"{path}  {path.stat().st_size / 1e6:.0f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# AGENTS.md

Instructions for automated coding agents (Google Jules, and any other agent that
reads `AGENTS.md`) working on this repository. Human contributors should read it
too — everything here applies to both.

---

## 1. What this project is

JModelica is a compiler and simulation platform for the [Modelica](https://modelica.org)
modelling language. It was developed by Modelon AB, open-sourced under a
CPL/GPL dual licence, and abandoned upstream in 2019 at version 2.14. This
repository is the community continuation.

The system has four layers, and a change in one usually implies a change in another:

| Layer | Path | Language | Built with |
|---|---|---|---|
| Compiler (Modelica → C) | `Compiler/` | Java + [JastAdd](https://jastadd.cs.lth.se/) aspects (`.jrag`, `.ast`, `.flex`, `.parser`) | Gradle (modern) / Ant (legacy) |
| Runtime library | `RuntimeLibrary/` | C | CMake (modern) / Autotools (legacy) |
| Python interface | `Python/src/pymodelica`, `Python/src/pyjmi` | Python + Cython | setuptools |
| Third-party solvers | `ThirdParty/`, `external/` | C, C++, Fortran | vendored |

The compiler emits C code from a `.mo` model; the runtime library is linked
against that generated C to produce an FMU (Functional Mock-up Unit); the Python
layer drives compilation and simulation.

## 2. Branches — read this before starting any task

All development happens on `master`: CMake, Gradle, Java 17/21 and Python 3. The
legacy Autotools and Ant files are still in the tree. Do not try to "fix" them
unless an issue explicitly asks for it.

Branches with unfinished work from before 2025 are kept as tags, under `archive/`.

**Unless an issue says otherwise, start from `master`.**
The repository variable `JULES_STARTING_BRANCH` overrides what the automation
passes as the starting branch; unset, the workflows use the default branch.

## 3. Building

```bash
# Runtime library (C), installed to build/install
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
cmake --install build

# Compiler (Java)
cd Compiler && ./gradlew assemble      # gradlew.bat on Windows
```

You need a C compiler, a Fortran compiler, `make`, CMake, Python 3 and JDK 17 or
later. Nothing else: SUNDIALS, CMinpack, BLAS and LAPACK are built from
`ThirdParty/` as static libraries. On Windows, use MinGW-w64 from MSYS2 (UCRT64).
Visual C++ is not supported.

Ipopt and CasADi are **optional** — they gate the optimisation features only.
A build without them is a valid build. Do not add them as hard requirements.

### Things to know about this build

1. **Vendored SUNDIALS 2.7.0 is deliberate.** It carries Modelon's patches,
   which the solver code relies on. `RuntimeLibrary/src/jmi/jmi_sundials_compat.{c,h}`
   lets the same code compile against SUNDIALS 6. Extend the shim; do not
   sprinkle `#ifdef`s across call sites.
2. **The runtime libraries are static, and linked on the user's machine.** Every
   FMU is linked from them, so an FMU needs nothing but the system's C library.
   Do not add a dependency on a shared library, libgfortran included:
   `ThirdParty/Lapack/lapack_support.c` exists to avoid that one.
3. **`build/install` is a complete `JMODELICA_HOME`**, and
   `tools/package_portable.py` turns it into the archive that is released.

### Known gaps

1. **Python 2 → 3.** What works is in the wheel, and in the list `MODULES` in
   `tools/build_wheel.py`: compiling models with `pymodelica`, `pyjmi.log`,
   `pyjmi.optimization.dfo` and `pyjmi.ukf`. The rest of `pyjmi` needs Optimica, and
   has not run on Python 3; the in-process compiler (`compiler_wrappers.py`,
   `compiler_interface.py`) is still Python 2 in parts (issue #24).
   `Python/src/common` is an old copy of `pyfmi.common` that only the legacy build
   uses; `pyjmi.common` is the installed PyFMI's.
2. **Cython/NumPy 2.x.** `external/PyFMI` and `external/Assimulo` predate the
   NumPy 2 C API.
3. **Optimica** is not packaged. `./gradlew build` makes its compiler, as
   `Compiler/build/optimica/OptimicaCompiler.jar`, and runs the tests in
   `Compiler/OptimicaFrontEnd/test`; `assemble` does not. Nothing uses that jar yet
   (issue #24).

## 4. Testing

```bash
ctest --test-dir build --output-on-failure   # C runtime
cd Compiler && ./gradlew test                # compiler unit + JUnit tests
cd Compiler && ./gradlew optimicaTest        # the same for the Optimica compiler
python -m pytest Python/tests                # Python layer; needs an installation, see the
                                             # test, and PyFMI or it skips some
```

End-to-end check — this is the one that matters. It compiles models to FMUs with
the archive that users get, simulates them with FMPy, and compares the results
with known solutions:

```bash
python tools/package_portable.py --version 0-dev
pip install -r tools/bundle_tests/requirements.txt
python tools/check_bundle.py dist/staging/jmodelica-0-dev-*
```

If you fix a build error, say so plainly and show the command output. If you
could not run the build, say that instead. **Never report a fix as verified on
the strength of the code looking right.**

## 5. Rules for commits and pull requests

### Never commit build artifacts

This is the single most important rule in this file, and it has already cost
this project one unmergeable 348,869-line pull request (#21). Nothing generated
by a build belongs in a commit:

- Cython output — `external/PyFMI/src/pyfmi/*.c`, `external/Assimulo/**/*.c`
- Installed/staged trees — `external/FMILibrary/install/**`, `include/RuntimeLibrary/**`
- Compiled output — `*.o`, `*.so`, `*.dll`, `*.dylib`, `*.a`, `*.class`, `*.jar`, `*.fmu`
- Generated Java from JastAdd/JFlex/Beaver
- `_revision.py` files, `build/`, `install/`, `dist/`, `*.egg-info/`

### Never commit a symlink to an absolute path

PR #21 committed `sundials/include -> /usr/include` and
`ThirdParty/Minpack/lib -> /app/ThirdParty/Minpack/lib64`. Those are paths
inside the build VM; in any other checkout they are meaningless, and actively
breaking. If a build needs to find a library, express that through CMake
(`find_package`, `find_library`, `CMAKE_PREFIX_PATH`) or an environment
variable. Never through a symlink in the source tree.

### Keep diffs reviewable

- **One issue, one pull request.** Do not bundle unrelated fixes.
- **No whitespace-only changes.** Do not reformat, strip trailing whitespace, or
  convert line endings in a file you are otherwise not changing. PR #21 rewrote
  all 5,864 lines of `InstanceTree.jrag` to change nothing.
- **No scratch files.** `test_import.py`, `verify_path.py`, `*_snippet.txt`,
  debug scripts — delete them before committing.
- Preserve existing line endings and indentation style in files you touch.

### Licensing

JModelica is dual-licensed CPL 1.0 / GPL 3.0 (see `LICENSE`). Do not add
dependencies under incompatible licences, and do not paste code from
incompatibly-licensed projects.

### Commit messages

Explain *why*, not just what. Reference the issue: `Fixes #NN`. If a change is
unverified, say so in the commit body — an honest "not compiled" is worth more
than a confident claim that turns out to be wrong.

## 6. Portability requirements

JModelica must be hardware-agnostic and cross-platform. Every change is held to this:

- **No hard-coded absolute paths.** Not `/usr/lib/x86_64-linux-gnu`, not
  `/usr/lib/jvm/java-8-openjdk-amd64`, not `C:\JModelica.org-SDK-1.13`.
- **No architecture assumptions.** Do not assume x86_64. arm64 (Apple Silicon,
  AWS Graviton, Raspberry Pi) is a first-class target. Do not assume
  little-endian, 64-bit pointers, or a specific `long` width.
- **No compiler-specific extensions** without a portable fallback. The C target
  is C11, the C++ target is C++17.
- **Path handling** goes through `os.path` / `pathlib` in Python and
  `std::filesystem` or CMake in C/C++. Emit forward slashes in generated XML —
  see issue #19, where backslashes in `modelDescription.xml` break FMI
  compliance validation.
- Prefer `find_package`/`pkg-config` over hard-coded library names.

## 7. What the CI will run against your pull request

`.github/workflows/ci.yml` runs on every PR:

- `meta` — actionlint on the workflows, `ruff` on Python, artifact/symlink
  guard. **This job is expected to pass and it is the one you must not break.**
- `compiler`, `python` — real builds and tests on Linux and Windows.
- `bundles` — builds the archive for every platform and runs the end-to-end
  check on it. A release is made by the same jobs. The macOS archives are built
  and checked on Linux.
- `macos` — runs the macOS archives, the runtime and the compiler on Macs.
  GitHub often has none to give. Then the job "macOS / Result" says "not run on
  a Mac", which is not a pass, and does not count as a failure.

All of these pass on `master`. If one fails on your PR, your PR caused it.

The artifact guard in the `meta` job will fail a PR that adds any of the files
listed in §5. That check exists because of PR #21.

### A green CI run does not mean JModelica builds

Read the run summary, not the tick. On a ref with no CMake and no Gradle (old
branches from before the modernization merge) the compiler and runtime jobs do
not run at all and the workflow can pass having compiled nothing. Every such
run carries a warning annotation saying so, and the summary states how much was
actually built.

Two checks say less than you might think:

- **The Python 3 job** (`tools/check_python3_syntax.py`) compiles all of
  `Python/src/pymodelica` and `pyjmi` on every run. All of them do, so there is
  no list of exceptions (`tools/python3_baseline.txt`) any more. That a file
  compiles does not mean that it works: most of `pyjmi` has not run on Python 3.
  What is in the wheel has, in the `bundles` jobs.
- **Container images** are not built on a ref with no CMake, because the build
  would fail at `cmake -S .` before compiling anything. That failure carried no
  information; it is not evidence that the image builds.

Do not create a Python baseline to make your pull request pass. If a file no
longer compiles on Python 3, fix the file.

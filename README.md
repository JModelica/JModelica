# JModelica

JModelica compiles [Modelica](https://modelica.org) models to C and packages
them as [FMUs](https://fmi-standard.org), which run in any simulation tool that
supports FMI. Modelon AB developed it as JModelica.org and stopped in 2019 at
version 2.14. This repository continues it.

## Using it

Download the archive for your platform from the
[releases](https://github.com/JModelica/JModelica/releases), unpack it anywhere
and run it:

```sh
bin/jmodelica -target=cs -version=2.0 -out=. MyModel.mo MyModel
```

This writes `MyModel.fmu`. Use `-target=me` for Model Exchange instead of
Co-Simulation. To simulate the result, for example with
[FMPy](https://github.com/CATIA-Systems/FMPy):

```sh
pip install fmpy
fmpy simulate MyModel.fmu --show-plot
```

The archive has its own Java runtime, solvers, LAPACK and the Modelica Standard
Library. Compiling a model also needs a C compiler:

| Platform | C compiler |
|---|---|
| Linux, x86-64 and arm64 | GCC (`gcc` and `g++`) and `make`, from your distribution |
| macOS, Apple silicon and Intel | Xcode command line tools: `xcode-select --install` |
| Windows, x86-64 | included |

For Python 3.10 and later there are wheels on the same page, which contain all of
this. pip finds the one for your platform:

```sh
pip install --no-index --find-links https://github.com/JModelica/JModelica/releases/expanded_assets/2.17.2 jmodelica
```

```python
from pymodelica import compile_fmu

fmu = compile_fmu("MyModel", "MyModel.mo", target="cs")
```

See [Python/README.md](Python/README.md) for more.

There is also a container image for x86-64 and arm64, with everything in it:

```sh
docker run --rm -v "$PWD:/work" ghcr.io/jmodelica/jmodelica \
    -target=cs -version=2.0 -out=. MyModel.mo MyModel
```

## What works

| Part | State |
|---|---|
| Compiler, C runtime, FMI 1.0 and 2.0 export | Works; built and tested on every platform above |
| Compiling from Python (`pymodelica`) | Works; tested in the same way |
| Solver logs, derivative-free optimization and state estimation from Python (`pyjmi.log`, `pyjmi.optimization.dfo`, `pyjmi.ukf`) | Work; tested in the same way. The last needs [PyFMI](https://github.com/modelon-community/PyFMI) |
| Optimica (dynamic optimization), CasADi interface and DAE linearization (`pymodelica.compile_fmux`, `pyjmi.optimization.fmux_casadi`, `pyjmi.casadi_interface`, `pyjmi.linearization`, `pyjmi.optimization.polynomial`) | Work with CasADi 3 (`pip install casadi numpy`); tested in CI on every platform. Legacy `casadi_collocation` / MPC / MHE wrappers are tracked in [#24](https://github.com/JModelica/JModelica/issues/24) |

## Building it

You need JDK 17 or later, CMake 3.15 or later, Python 3, and a C and a Fortran
compiler. On Windows these are the MinGW-w64 compilers of
[MSYS2](https://www.msys2.org) (UCRT64); Visual C++ is not supported. Gradle and
CMake download what is not in this repository; see below for building without
network.

```sh
# The C runtime, installed to build/install
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure
cmake --install build

# The compiler
(cd Compiler && ./gradlew assemble)

# The archive, in dist/
python3 tools/package_portable.py --version 0-dev

# Compile and simulate a set of models with it
pip install -r tools/bundle_tests/requirements.txt
python3 tools/check_bundle.py dist/staging/jmodelica-0-dev-*

# The same as a Python wheel, in dist/
python3 tools/build_wheel.py dist/staging/jmodelica-0-dev-*
```

CMake downloads SUNDIALS, CMinpack, BLAS and LAPACK, and the external C sources
of the Modelica Standard Library into the build directory, and applies the
changes in `ThirdParty/patches`. It takes each archive from the folder
`JMODELICA_ARCHIVES`, else from
[our mirror](https://github.com/JModelica/third-party-archives/releases), else
from its authors, and checks its SHA-256 wherever it came from. To build without
network, download the files of the mirror's release into a folder, and configure
with `-DJMODELICA_ARCHIVES=<folder>` or set the environment variable of that
name.

On Windows, also give `package_portable.py` a MinGW-w64 to include, with
`--mingw-dir`; see `.github/workflows/bundle.yml`.

Gradle downloads itself, and the Java tools and libraries from Maven Central. To
build the compiler without network, run the same Gradle command once with
network and add `--offline` afterwards; Gradle keeps what it downloaded in
`GRADLE_USER_HOME` (by default `.gradle` in your home directory).
`Compiler/gradle/verification-metadata.xml` holds the SHA-256 of every download.
After changing a dependency, write it anew with
`./gradlew --write-verification-metadata sha256 build`.

`./gradlew test` in `Compiler` runs the compiler's own tests, more than 4000, and
`./gradlew optimicaTest` those of the Optimica compiler.
Contributors should read [AGENTS.md](AGENTS.md).

## License

CPL 1.0 or GPL 3.0; see [LICENSE](LICENSE). Components under `ThirdParty/` have
their own licenses.

# JModelica for Python

JModelica compiles [Modelica](https://modelica.org) models to C and packages
them as [FMUs](https://fmi-standard.org), which run in any simulation tool that
supports FMI.

```python
from pymodelica import compile_fmu

fmu = compile_fmu("MyModel", "MyModel.mo", target="cs")
```

`fmu` is the path of the FMU. Simulate it with, for example,
[FMPy](https://github.com/CATIA-Systems/FMPy) (`pip install fmpy`):

```python
from fmpy import simulate_fmu

result = simulate_fmu(fmu, stop_time=10)
```

or with [PyFMI](https://github.com/modelon-community/PyFMI)
(`conda install -c conda-forge pyfmi`):

```python
from pymodelica import load_fmu

result = load_fmu(fmu).simulate(final_time=10)
```

The package contains the compiler, its Java runtime, the solvers and the Modelica
Standard Library. It also needs a C compiler:

| Platform | C compiler |
|---|---|
| Linux | GCC (`gcc` and `g++`) and `make`, from your distribution |
| macOS | Xcode command line tools: `xcode-select --install` |
| Windows | included |

It installs a `jmodelica` command as well, with the same options as the one in the
archives:

```sh
jmodelica -target=cs -version=2.0 -out=. MyModel.mo MyModel
```

To use another JModelica installation than the one in the package, set
`JMODELICA_HOME` to its directory.

`compile_fmu` takes the same arguments as in JModelica.org 2.14, except that
`separate_process=False` is not supported at the moment. `pyjmi` and Optimica are
not included yet.

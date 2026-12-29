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
`separate_process=False` is not supported at the moment.

## pyjmi

These parts of `pyjmi` are included:

| Module | What it does | Needs |
|---|---|---|
| `pyjmi.log` | Reads what the solvers in an FMU log | numpy |
| `pyjmi.optimization.dfo` | Minimizes any Python function without derivatives, such as the difference between a simulation and measurements | scipy |
| `pyjmi.optimization.fmux_casadi` | Reads Optimica FMUX XML and solves dynamic optimization problems by direct collocation with IPOPT | casadi, numpy |
| `pyjmi.casadi_interface` | Pure-Python CasADi 3 `Model`, `OptimizationProblem`, `transfer_model` and `transfer_optimization_problem`. `optimize()` takes changed parameters and attributes into account, but refuses a changed objective, equation or constraint | casadi, numpy |
| `pyjmi.linearization` | Analytical DAE linearization (`linearize_dae_with_point`, `linearize_dae_with_simresult`) with CasADi 3 | casadi, numpy |
| `pyjmi.optimization.polynomial` | Radau, Gauss and Lobatto collocation polynomials | numpy, scipy |
| `pyjmi.ukf` | State estimation with an unscented Kalman filter | PyFMI |
| `pyjmi.common`, `pymodelica.common` | Other names for the modules `io`, `core` and `algorithm_drivers` of `pyfmi.common` | PyFMI |

For example, to compile and solve an Optimica problem with CasADi 3 (`pip install casadi numpy`):

```python
from pyjmi import transfer_optimization_problem

op = transfer_optimization_problem("VDP_pack.VDP_Opt_Simple", "VDP.mop")
res = op.optimize(options={"n_e": 30, "n_cp": 3})
print(res.objective, res.final("x1"))
```

Or to see how many iterations each system of nonlinear equations took:

```python
from pyjmi.log import gather_solves, parse_jmi_log

model = load_fmu(fmu, log_file_name="log.txt", log_level=5)
model.set("_log_level", 5)
model.simulate(final_time=10)

for solve in gather_solves(parse_jmi_log("log.txt")):
    for block in solve.block_solves:
        print(solve.t, block.block, len(block.iterations))
```

With an FMU for co-simulation with FMI 1.0, it is `parse_jmi_log("log.txt", "Slave")`.

Not packaged yet are the legacy `casadi_collocation` / MPC / MHE / grey-box wrappers
([#24](https://github.com/JModelica/JModelica/issues/24)).

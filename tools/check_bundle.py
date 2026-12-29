#!/usr/bin/env python3
"""Check that a JModelica installation can do its job.

Compiles Modelica models to FMUs with the installation's own launcher, then
validates and simulates them with FMPy and compares the results with known solutions. FMPy is
an independent FMI implementation, so nothing in JModelica can hide a broken FMU
from this check.

That a bundle unpacks and that its Java starts says nothing about whether the
C runtime links, which is the part that differs between platforms.

Usage
-----
    pip install -r tools/bundle_tests/requirements.txt
    python tools/check_bundle.py path/to/jmodelica-2.15-linux-x86_64
"""

from __future__ import annotations

import argparse
import ctypes
import math
import os
import platform
import re
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field, replace
from pathlib import Path

MODELS = Path(__file__).resolve().parent / "bundle_tests" / "BundleTests.mo"


@dataclass
class Case:
    model: str
    target: str
    fmi: str
    stop_time: float
    # Variable name -> (expected final value, absolute tolerance).
    expected: dict[str, tuple[float, float]]
    files: list[Path] = field(default_factory=lambda: [MODELS])
    parameters: dict[str, float] = field(default_factory=dict)
    tolerance: float | None = 1e-6
    # With each of these parameters, the final values have to be the same to the last bit.
    same_with: list[dict[str, float]] = field(default_factory=list)
    # Texts that the log has to contain, unchanged.
    messages: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        parameters = "".join(f", {name}={value}" for name, value in self.parameters.items())
        return f"{self.model} (FMI {self.fmi} {self.target}{parameters})"


CASES = [
    Case("BundleTests.Decay", "me", "2.0", 1.0, {"x": (math.exp(-1), 1e-4)}),
    Case("BundleTests.Decay", "cs", "2.0", 1.0, {"x": (math.exp(-1), 1e-4)}),
    Case("BundleTests.Decay", "me", "1.0", 1.0, {"x": (math.exp(-1), 1e-4)}),
    Case("BundleTests.Decay", "cs", "1.0", 1.0, {"x": (math.exp(-1), 1e-4)}),
    Case("BundleTests.NonlinearLoop", "cs", "2.0", 1.0, {"residual": (0.0, 1e-5)}),
    Case("BundleTests.LinearSystem", "me", "2.0", 1.0, {"error": (0.0, 1e-9)}),
    Case("BundleTests.SparseLoop", "cs", "2.0", 1.0, {"error": (0.0, 1e-9)}),
    Case("BundleTests.HeatRod", "cs", "2.0", 0.2, {"error": (0.0, 1e-4), "half": (math.log(2), 1e-4)}),
    Case("BundleTests.HeatRod", "cs", "1.0", 0.2, {"error": (0.0, 1e-4), "half": (math.log(2), 1e-4)}),
    Case("BundleTests.HeatRod", "cs", "2.0", 0.2, {"error": (0.0, 1e-4), "half": (math.log(2), 1e-4)},
         parameters={"_cs_linear_solver": 1}),
    Case("BundleTests.HeatRod", "cs", "2.0", 0.2, {"error": (0.0, 1e-4), "half": (math.log(2), 1e-4)},
         parameters={"_cs_threads": 3}),
    Case("BundleTests.NonlinearStates", "cs", "2.0", 1.0, {"error": (0.0, 1e-4)}),
    Case("BundleTests.NonlinearStates", "cs", "2.0", 1.0, {"error": (0.0, 1e-4)}, parameters={"_cs_threads": 4}),
    Case("BundleTests.NonlinearStates", "cs", "1.0", 1.0, {"error": (0.0, 1e-4)}, parameters={"_cs_threads": 4}),
    # A solution of the loop starts from the last evaluation here, which is another one in each thread.
    Case("BundleTests.NonlinearStates", "cs", "2.0", 1.0, {"error": (0.0, 1e-4)},
         parameters={"_nle_solver_use_last_integrator_step": 0},
         same_with=[{"_cs_threads": 1}, {"_cs_threads": 2}, {"_cs_threads": 4}]),
    # The expected values are from a simulation with _cs_rel_tol = 1e-12.
    Case("BundleTests.Diodes", "cs", "2.0", 5e-3, {"u[1]": (3.124429, 1e-3), "u[4]": (4.644528, 1e-3)},
         same_with=[{"_cs_threads": 1}, {"_cs_threads": 2}, {"_cs_threads": 4}]),
    # For the Jacobian, each x has to be made smaller, because the model fails if it is larger.
    Case("BundleTests.LimitedStates", "cs", "2.0", 1.0, {"x[1]": (1.0, 1e-6), "z": (1.0, 1e-5)}),
    Case("BundleTests.LimitedStates", "cs", "2.0", 1.0, {"x[1]": (1.0, 1e-6), "z": (1.0, 1e-5)},
         parameters={"_cs_threads": 4}),
    Case("BundleTests.DynamicStates", "cs", "2.0", 2.0, {"x": (0.765391, 1e-3), "y": (-0.643565, 1e-3)}),
    Case("BundleTests.Bounce", "cs", "2.0", 1.0,
         {"firstImpact": (math.sqrt(2 / 9.81), 1e-4)}),
    # An event at h < 0 is at h = -0.1 with these tolerances for events. FMPy sets parameters
    # after the tolerance of the experiment for FMI 2.0, and before it for FMI 1.0.
    Case("BundleTests.Bounce", "cs", "2.0", 1.0, {"firstImpact": (math.sqrt(2.2 / 9.81), 1e-4)},
         parameters={"_events_tol_factor": 1e5}),
    Case("BundleTests.Bounce", "cs", "2.0", 1.0, {"firstImpact": (math.sqrt(2.2 / 9.81), 1e-4)},
         parameters={"_events_default_tol": 0.1}, tolerance=None),
    Case("BundleTests.Bounce", "cs", "1.0", 1.0, {"firstImpact": (math.sqrt(2.2 / 9.81), 1e-4)},
         parameters={"_events_tol_factor": 1e5}),
    # The last ticks before 0.95 s are at 0.9 s, and at 0.8 s for the clock that is four times slower
    *(Case("BundleTests.Clocks", target, fmi, 0.95,
           {"x": (0.95 * 0.9 ** 9, 1e-5), "f": (1 - 0.9 ** 9, 1e-9), "df": (2 * 0.9 ** 9, 1e-9),
            "n": (10, 0), "slow": (9, 0)})
      for target, fmi in (("me", "2.0"), ("cs", "2.0"), ("cs", "1.0"))),
    Case("BundleTests.ClockedLoop", "cs", "2.0", 0.25, {"held": (1.5, 1e-5)}),
    Case("BundleTests.ClockedLoop", "cs", "2.0", 0.25, {"held": (0.375 ** (1 / 3), 1e-5), "y": (0.5, 1e-5)},
         parameters={"a": 0.0}),
    Case("BundleTests.MergedLoop", "cs", "2.0", 1.5, {"x": (2.0, 1e-5), "y": (0.5, 1e-5)}),
    Case("BundleTests.InitialPre", "me", "2.0", 0.25, {"u": (3, 1e-9), "x": (6, 1e-9), "y": (7, 1e-9)}),
    Case("BundleTests.InitialPre", "cs", "2.0", 1.0, {"u": (4, 1e-9), "x": (14, 1e-9), "y": (22, 1e-9)}),
    Case("BundleTests.Table", "me", "2.0", 1.5, {"y": (2.5, 1e-6)}),
    Case("BundleTests.Table4", "cs", "2.0", 1.5, {"y": (2.5, 1e-6), "last": (2.0, 1e-9)}),
    *(Case("BundleTests.Messages", target, fmi, 1.0, {"y": (1.0, 0)},
           # FMPy shortens long messages.
           messages=["Load 100%s of 5%d", "a" * 500])
      for target, fmi in (("me", "2.0"), ("cs", "2.0"), ("cs", "1.0"))),
    # The filter's DC gain is one half. By 60 s the step response has settled.
    Case("Modelica.Electrical.Analog.Examples.CauerLowPassAnalog", "cs", "2.0", 60.0,
         {"C5.v": (0.5, 0.02)}, files=[]),
]


def compile_fmu(home: Path, case: Case, out: Path) -> Path:
    launcher = home / "bin" / ("jmodelica.bat" if os.name == "nt" else "jmodelica")
    # The launcher has to find everything itself.
    env = {k: v for k, v in os.environ.items()
           if k not in ("JMODELICA_HOME", "MODELICAPATH", "SUNDIALS_HOME", "JAVA_HOME")}
    return run_compiler([str(launcher)], env, case, out)


def run_compiler(compiler: list[str], env: dict[str, str], case: Case, out: Path) -> Path:
    command = [
        *compiler,
        "-log=w",
        f"-target={case.target}",
        f"-version={case.fmi}",
        f"-out={out}",
        ",".join(str(f) for f in case.files),
        case.model,
    ]
    result = subprocess.run(
        command, env=env, capture_output=True, text=True, check=False
    )
    fmus = list(out.glob("*.fmu"))
    if result.returncode != 0 or len(fmus) != 1:
        raise RuntimeError(
            f"compilation failed with exit code {result.returncode}\n"
            f"{result.stdout}\n{result.stderr}"
        )
    return fmus[0]


def validate(fmu: Path) -> list[str]:
    from fmpy.validation import validate_fmu

    # Python's zipfile hides backslashes on Windows, but not in orig_filename.
    with zipfile.ZipFile(fmu) as archive:
        names = [info.orig_filename for info in archive.infolist()]
    # The compiler names the variables of dynamic state sets "_ds.1.s1", which the structured
    # naming convention does not allow. The FMU loads and simulates all the same.
    problems = [p for p in validate_fmu(str(fmu)) if not re.match(r'"(der\()?_ds\.\d', p)]
    return [f"backslash in the name of {n}" for n in names if "\\" in n] + problems


def simulate(fmu: Path, case: Case) -> dict[str, float]:
    from fmpy import simulate_fmu

    # FMPy's integrator calls the FMU from a C callback, where Python can only
    # print an exception and carry on with whatever was in the output buffer.
    swallowed: list[str] = []
    previous_hook = sys.unraisablehook
    sys.unraisablehook = lambda u: swallowed.append(str(u.exc_value))
    try:
        result, log = run_simulation(simulate_fmu, fmu, case)
    finally:
        sys.unraisablehook = previous_hook
    if swallowed:
        raise RuntimeError(
            f"{len(swallowed)} FMI calls failed during integration, "
            f"the first with: {swallowed[0]}"
        )
    if abs(result["time"][-1] - case.stop_time) > 1e-6:
        raise RuntimeError(f"simulation stopped early, at t={result['time'][-1]}")
    missing = [text for text in case.messages if text not in log]
    # FMPy formats messages with a C library that it does not have for every platform. Without it,
    # there is only the format string of the runtime, and the check is that the FMU does not crash.
    if missing and set(log.split("\n")) != {"%s"}:
        raise RuntimeError(f"not in the log: {', '.join(text[:40] for text in missing)}")
    return {name: float(result[name][-1]) for name in case.expected}


def run_simulation(simulate_fmu, fmu: Path, case: Case):
    options = {"output_interval": case.stop_time / 100}
    if case.target == "me" and (platform.system(), platform.machine()) in (
            ("Linux", "aarch64"), ("Darwin", "x86_64"), ("Windows", "ARM64")):
        # FMPy has no CVode for these platforms. Its own Euler method takes a step per
        # output, and needs small ones to stay within the same tolerances.
        # Co-Simulation FMUs have their own solver.
        options = {"solver": "Euler", "step_size": 1e-4, "output_interval": 1e-4}
    log: list[str] = []
    if case.messages:
        options |= {"debug_logging": True, "logger": lambda *args: log.append(args[-1].decode())}
    result = simulate_fmu(
        str(fmu),
        **options,
        stop_time=case.stop_time,
        relative_tolerance=case.tolerance,
        fmi_type="ModelExchange" if case.target == "me" else "CoSimulation",
        output=list(case.expected),
        start_values=case.parameters,
        # FMPy's integrator steps past the end and interpolates back. Told of a
        # stop time, the FMU rejects that, as the FMI standard says it should.
        set_stop_time=case.target == "cs",
    )
    return result, "\n".join(log)


# Functions of a simulator that has its own version of the libraries an FMU contains.
HOST_LIBRARY = '''
#include <stdio.h>
#include <stdlib.h>
#define HOST(name) int name(void) { fputs("The FMU calls " #name " of the simulator\\n", stderr); _Exit(1); }
HOST(CVode) HOST(CVodeCreate) HOST(KINSol) HOST(KINCreate) HOST(dgetrf_) HOST(dgetrs_) HOST(dgemm_)
'''


def check_symbols(home: Path) -> list[str]:
    """Simulate an FMU in a process that has functions with the same names as those in the FMU."""
    case = next(case for case in CASES if case.model == "BundleTests.NonlinearLoop")
    with tempfile.TemporaryDirectory() as tmp:
        source, library = Path(tmp, "host.c"), Path(tmp, "libhost.so")
        source.write_text(HOST_LIBRARY)
        subprocess.run(["gcc", "-shared", "-fPIC", "-o", library, source], check=True)
        (Path(tmp) / "fmu").mkdir()
        fmu = compile_fmu(home, case, Path(tmp) / "fmu")
        # In another process, because this cannot be undone, and ends the process if it goes wrong.
        result = subprocess.run([sys.executable, __file__, "--host-library", library, "-k", case.label, fmu],
                                capture_output=True, text=True, check=False)
    return [] if result.returncode == 0 else [f"exit code {result.returncode}", result.stdout + result.stderr]


def check(home: Path, case: Case) -> list[str]:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        fmu = compile_fmu(home, case, Path(tmp))
        problems = validate(fmu)
        values = simulate(fmu, case)
        for parameters in case.same_with:
            others = simulate(fmu, replace(case, parameters=case.parameters | parameters))
            problems += [f"{name} = {others[name]!r} with {parameters}, and {values[name]!r} without"
                         for name in values if others[name] != values[name]]
    for name, (expected, tolerance) in case.expected.items():
        # Written so that a NaN counts as a problem.
        if not abs(values[name] - expected) <= tolerance:
            problems.append(
                f"{name} = {values[name]!r}, expected {expected!r} within {tolerance}"
            )
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("home", type=Path, help="the unpacked bundle")
    parser.add_argument("-k", metavar="TEXT", default="",
                        help="only run the cases whose label contains TEXT")
    parser.add_argument("--host-library", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    home = args.home.resolve()

    cases = [case for case in CASES if args.k in case.label]
    if args.host_library:
        ctypes.CDLL(str(args.host_library), mode=ctypes.RTLD_GLOBAL)
        print(simulate(home, cases[0]))
        return 0

    checks = [(case.label, lambda case=case: check(home, case)) for case in cases]
    # The other systems look for a function in the library that it was linked with.
    label = "FMU in a simulator with its own SUNDIALS and LAPACK"
    if platform.system() == "Linux" and args.k in label:
        checks.append((label, lambda: check_symbols(home)))
    if not checks:
        parser.error(f"no case matches {args.k!r}")

    failed = 0
    for label, run in checks:
        try:
            problems = run()
        except Exception as error:  # noqa: BLE001 - report it and go on
            problems = [f"{type(error).__name__}: {error}"]
        print(f"{'FAIL' if problems else 'ok  '} {label}", flush=True)
        for problem in problems:
            print(f"     {problem}", flush=True)
        failed += bool(problems)

    print(f"\n{len(checks) - failed} of {len(checks)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

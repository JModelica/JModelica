"""Tests for the CasADi 3 FMUX XML reader and direct collocation solver."""

from __future__ import annotations

import math
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from pyjmi.optimization.fmux_casadi import (
    load_fmux,
    parse_model_description,
    solve_collocation,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
MOP_DIR = REPO_ROOT / "Python/src/tests_jmodelica/files/Modelica"

try:
    import casadi

    HAS_CASADI = bool(casadi.has_nlpsol("ipopt"))
except ImportError:
    HAS_CASADI = False


SAMPLE_XML = """\
<?xml version="1.0" encoding="UTF-8"?>
<jmodelicaModelDescription
    xmlns:exp="https://svn.jmodelica.org/trunk/XML/daeExpressions.xsd"
    xmlns:equ="https://svn.jmodelica.org/trunk/XML/daeEquations.xsd"
    xmlns:fun="https://svn.jmodelica.org/trunk/XML/daeFunctions.xsd"
    xmlns:opt="https://svn.jmodelica.org/trunk/XML/daeOptimization.xsd"
    fmiVersion="1.0" modelName="MiniOpt" modelIdentifier="MiniOpt" guid="0"
    numberOfContinuousStates="1" numberOfEventIndicators="0">
  <ModelVariables>
    <ScalarVariable name="x" valueReference="0" variability="continuous" causality="internal" alias="noAlias">
      <Real start="1.0" fixed="true"/>
      <VariableCategory>state</VariableCategory>
    </ScalarVariable>
    <ScalarVariable name="der(x)" valueReference="1" variability="continuous" causality="internal" alias="noAlias">
      <Real/>
      <VariableCategory>derivative</VariableCategory>
    </ScalarVariable>
    <ScalarVariable name="u" valueReference="2" variability="continuous" causality="input" alias="noAlias">
      <Real min="-1.0" max="1.0" start="0.0"/>
      <VariableCategory>algebraic</VariableCategory>
    </ScalarVariable>
    <ScalarVariable name="k" valueReference="3" variability="parameter" causality="internal" alias="noAlias">
      <Real start="1.0"/>
      <VariableCategory>independentParameter</VariableCategory>
    </ScalarVariable>
    <ScalarVariable name="k2" valueReference="4" variability="parameter" causality="internal" alias="noAlias">
      <Real/>
      <VariableCategory>dependentParameter</VariableCategory>
    </ScalarVariable>
  </ModelVariables>
  <equ:BindingEquations>
    <equ:BindingEquation>
      <equ:Parameter><exp:QualifiedNamePart name="k2"/></equ:Parameter>
      <equ:BindingExp>
        <exp:Mul>
          <exp:RealLiteral>2.0</exp:RealLiteral>
          <exp:Identifier><exp:QualifiedNamePart name="k"/></exp:Identifier>
        </exp:Mul>
      </equ:BindingExp>
    </equ:BindingEquation>
  </equ:BindingEquations>
  <equ:DynamicEquations>
    <equ:Equation>
      <exp:Sub>
        <exp:Der><exp:Identifier><exp:QualifiedNamePart name="x"/></exp:Identifier></exp:Der>
        <exp:Identifier><exp:QualifiedNamePart name="u"/></exp:Identifier>
      </exp:Sub>
    </equ:Equation>
  </equ:DynamicEquations>
  <equ:InitialEquations>
    <equ:Equation>
      <exp:Sub>
        <exp:Identifier><exp:QualifiedNamePart name="x"/></exp:Identifier>
        <exp:RealLiteral>1.0</exp:RealLiteral>
      </exp:Sub>
    </equ:Equation>
  </equ:InitialEquations>
  <opt:Optimization static="false">
    <opt:ObjectiveFunction>
      <exp:TimedVariable timePointIndex="0">
        <exp:Identifier><exp:QualifiedNamePart name="x"/></exp:Identifier>
        <exp:Instant><exp:Identifier><exp:QualifiedNamePart name="finalTime"/></exp:Identifier></exp:Instant>
      </exp:TimedVariable>
    </opt:ObjectiveFunction>
    <opt:IntegrandObjectiveFunction>
      <exp:StringLiteral>No integrand objective function</exp:StringLiteral>
    </opt:IntegrandObjectiveFunction>
    <opt:IntervalStartTime>
      <opt:Value>0.0</opt:Value><opt:Free>false</opt:Free><opt:InitialGuess>0.0</opt:InitialGuess>
    </opt:IntervalStartTime>
    <opt:IntervalFinalTime>
      <opt:Value>2.0</opt:Value><opt:Free>false</opt:Free><opt:InitialGuess>2.0</opt:InitialGuess>
    </opt:IntervalFinalTime>
    <opt:TimePoints>
      <opt:TimePoint index="0" value="2.0"/>
    </opt:TimePoints>
    <opt:PathConstraints/>
    <opt:PointConstraints/>
  </opt:Optimization>
</jmodelicaModelDescription>
"""


def test_parse_model_description_without_casadi() -> None:
    prob = parse_model_description(ET.fromstring(SAMPLE_XML))
    assert prob.model_name == "MiniOpt"
    assert [v.name for v in prob.states()] == ["x"]
    assert [v.name for v in prob.inputs()] == ["u"]
    assert prob.objective is not None
    assert prob.objective_integrand is None
    assert prob.start_time.value == 0.0
    assert prob.final_time.value == 2.0


@pytest.mark.skipif(not HAS_CASADI, reason="CasADi 3 with IPOPT not installed")
def test_solve_sample_xml() -> None:
    prob = parse_model_description(ET.fromstring(SAMPLE_XML))
    res = solve_collocation(prob, n_e=10, n_cp=3)
    assert res.success, res.status
    # dx/dt = u, x(0) = 1, u in [-1, 1], t in [0, 2] -> min x(2) = 1 - 2 = -1.0
    assert math.isclose(res.objective, -1.0, abs_tol=1e-5)
    assert math.isclose(res.final("x"), -1.0, abs_tol=1e-5)


@pytest.mark.skipif(not HAS_CASADI, reason="CasADi 3 with IPOPT not installed")
def test_solve_compiled_vdp_and_mintime(tmp_path: Path) -> None:
    from pymodelica import compile_fmux, find_home

    try:
        find_home()
    except OSError:
        pytest.skip("JMODELICA_HOME installation not available")

    # 1. Lagrange VDP with path constraint u <= 0.75
    vdp_fmux = compile_fmux("VDP_pack.VDP_Opt_Simple", str(MOP_DIR / "VDP.mop"), compile_to=str(tmp_path))
    vdp_res = solve_collocation(load_fmux(vdp_fmux), n_e=30, n_cp=3)
    assert vdp_res.success, vdp_res.status
    assert 3.0 < vdp_res.objective < 3.4
    assert float(vdp_res["u"].max()) <= 0.75 + 1e-5

    # 2. Minimum-time double integrator: exact analytical optimal finalTime = 2.0
    mt_fmux = compile_fmux(
        "MinTimeProblems.MinTimeProblem1",
        str(MOP_DIR / "MinTimeProblems.mop"),
        compile_to=str(tmp_path),
    )
    mt_res = solve_collocation(load_fmux(mt_fmux), n_e=30, n_cp=3)
    assert mt_res.success, mt_res.status
    assert math.isclose(mt_res.final("finalTime"), 2.0, abs_tol=1e-2)
    assert math.isclose(mt_res.final("x"), 0.0, abs_tol=1e-5)
    assert math.isclose(mt_res.final("dx"), 0.0, abs_tol=1e-5)

    # 3. Minimum-time VDP: published reference finalTime ~= 2.2811587
    vdp_mt_fmux = compile_fmux(
        "VDP_pack.VDP_Opt_Unscaled_Min_Time",
        str(MOP_DIR / "VDP.mop"),
        compile_to=str(tmp_path),
    )
    vdp_mt_res = solve_collocation(load_fmux(vdp_mt_fmux), n_e=40, n_cp=3)
    assert vdp_mt_res.success, vdp_mt_res.status
    assert math.isclose(vdp_mt_res.final("finalTime"), 2.2811587, abs_tol=5e-3)


@pytest.mark.skipif(not HAS_CASADI, reason="CasADi 3 with IPOPT not installed")
def test_casadi_interface_linearization_and_optimize(tmp_path: Path) -> None:
    import numpy as np
    from pyjmi.casadi_interface import OptimizationProblem
    from pyjmi.linearization import linearize_dae_with_point

    # 1. OptimizationProblem.from_fmux + optimize() on inline XML
    prob = parse_model_description(ET.fromstring(SAMPLE_XML))
    op = OptimizationProblem.from_fmux(prob)
    assert op.get_state_names() == ["x"]
    res = op.optimize(options={"n_e": 10, "n_cp": 3})
    assert res.success, res.status
    assert math.isclose(res.objective, -1.0, abs_tol=1e-5)
    assert math.isclose(res.final("x"), -1.0, abs_tol=1e-5)

    # 2. Dependent parameter evaluation & override via op.set()
    assert math.isclose(op.get("k2"), 2.0, abs_tol=1e-12)
    op.set("k", 3.0)
    assert math.isclose(op.get("k2"), 6.0, abs_tol=1e-12)

    # 3. Analytical DAE linearization: F = der(x) - u = 0 -> E = [[1]], A = [[0]], B = [[1]]
    E, A, B, C, D, G, h = linearize_dae_with_point(
        op,
        0.0,
        {"x": [("x", 1.0)], "dx": [("der(x)", 0.5)], "u": [("u", 0.5)]},
    )
    assert np.allclose(np.array(E), [[1.0]])
    assert np.allclose(np.array(A), [[0.0]])
    assert np.allclose(np.array(B), [[1.0]])
    assert np.allclose(np.array(h), [[0.0]])


@pytest.mark.skipif(not HAS_CASADI, reason="CasADi 3 with IPOPT not installed")
def test_polynomial_radau_and_legendre() -> None:
    pytest.importorskip("scipy")
    from pyjmi.optimization.polynomial import GaussPol, RadauPol

    rp = RadauPol(3)
    gp = GaussPol(3)
    assert rp.der_vals.shape == (4, 4)
    assert gp.der_vals.shape == (4, 4)
    assert math.isclose(float(rp.w[1:].sum()), 1.0, abs_tol=1e-12)
    assert math.isclose(float(gp.w[1:].sum()), 1.0, abs_tol=1e-12)


@pytest.mark.skipif(not HAS_CASADI, reason="CasADi 3 with IPOPT not installed")
def test_transfer_optimization_problem_and_linearize_compiled(tmp_path: Path) -> None:
    import numpy as np
    from pymodelica import find_home
    from pyjmi import transfer_model, transfer_optimization_problem
    from pyjmi.linearization import linearize_dae_with_point

    try:
        find_home()
    except OSError:
        pytest.skip("JMODELICA_HOME installation not available")

    # End-to-end transfer_optimization_problem + op.optimize() on VDP
    op = transfer_optimization_problem("VDP_pack.VDP_Opt_Simple", str(MOP_DIR / "VDP.mop"))
    assert set(op.get_state_names()) >= {"x1", "x2"}
    res = op.optimize(options={"n_e": 30, "n_cp": 3})
    assert res.success, res.status
    assert 3.0 < res.objective < 3.4
    assert float(res["u"].max()) <= 0.75 + 1e-5

    # End-to-end transfer_model + analytical linearization on a linear DAE
    mo = tmp_path / "LinDAE.mo"
    mo.write_text(
        """\
model LinDAE
  parameter Real k = 2.0;
  Real x(start = 1.0, fixed = true);
  Real y;
  input Real u;
equation
  der(x) = -k * x + 3.0 * u;
  y = 4.0 * x - u;
end LinDAE;
""",
        encoding="utf-8",
    )
    model = transfer_model("LinDAE", str(mo))
    E, A, B, C, D, G, h = linearize_dae_with_point(
        model,
        0.0,
        {"x": [("x", 1.0)], "dx": [("der(x)", -2.0)], "w": [("y", 4.0)], "u": [("u", 0.0)]},
    )
    # Check residuals at equilibrium point (x=1, dx=-2, y=4, u=0)
    assert np.allclose(np.array(h), [[0.0], [0.0]], atol=1e-12)
    # Check E*dx - A*x - B*u - C*w == 0 identity with exact derivatives
    E_arr, A_arr, B_arr, C_arr = map(np.array, (E, A, B, C))
    assert E_arr.shape == (2, 1)
    assert A_arr.shape == (2, 1)
    assert B_arr.shape == (2, 1)
    assert C_arr.shape == (2, 1)
    # Row with non-zero E is the differential equation: der(x) + 2*x - 3*u = 0 -> A/E = -2, B/E = 3
    diff_row = int(np.argmax(np.abs(E_arr[:, 0])))
    alg_row = 1 - diff_row
    assert math.isclose(A_arr[diff_row, 0] / E_arr[diff_row, 0], -2.0, abs_tol=1e-12)
    assert math.isclose(B_arr[diff_row, 0] / E_arr[diff_row, 0], 3.0, abs_tol=1e-12)
    # Algebraic row: y - 4*x + u = 0 -> -A/C = 4, -B/C = -1 (since A*x + B*u + C*w = 0 => w = -(A/C)*x - (B/C)*u)
    assert math.isclose(-A_arr[alg_row, 0] / C_arr[alg_row, 0], 4.0, abs_tol=1e-12)
    assert math.isclose(-B_arr[alg_row, 0] / C_arr[alg_row, 0], -1.0, abs_tol=1e-12)


# Problems with known solutions. One archive for each, compiled once.
EXACT_MOP = """\
package Exact
  optimization Slide(objective = x(finalTime), startTime = t0, finalTime = tEnd)
    "x falls as fast as the bound of u allows: 1 - umax*(tEnd - t0)"
    parameter Real t0 = 0;
    parameter Real tEnd = 2;
    parameter Real umax = 2*half;
    parameter Real half = 0.5;
    parameter Real x0 = 1;
    Real x(start = x0, fixed = true);
    input Real u(min = -umax, max = umax);
  equation
    der(x) = u;
  end Slide;

  optimization Clock(objective = finalTime, startTime = 0,
                     finalTime(free = true, min = 0.2, max = 10, initialGuess = 3))
    "der(x) = time gives x = t^2/2, which is 2 at t = 2. Halfway, x is 0.5."
    Real x(start = 0, fixed = true);
    parameter Real half(free = true, initialGuess = 0);
    input Real u(min = 0, max = 1);
  equation
    der(x) = u*time;
  constraint
    x(finalTime) = 2;
    half = x((startTime + finalTime)/2);
  end Clock;

  optimization Fastest(objectiveIntegrand = 1, startTime = 0,
                       finalTime(free = true, min = 0.2, max = 10, initialGuess = 3))
    "The integral of 1 is the duration. 1 m from rest to rest with |u| <= 1 takes 2 s."
    Real x(start = 0, fixed = true);
    Real v(start = 0, fixed = true);
    input Real u(min = -1, max = 1);
  equation
    der(x) = v;
    der(v) = u;
  constraint
    x(finalTime) = 1;
    v(finalTime) = 0;
  end Fastest;

  optimization Drift(objective = finalTime, startTime = 0,
                     finalTime(free = true, min = 0.2, max = 10, initialGuess = 3))
    "0.5 s is not a fixed place in an interval with a free end"
    Real x(start = 0, fixed = true);
  equation
    der(x) = 1;
  constraint
    x(finalTime) = 2;
    x(0.5) <= 1;
  end Drift;

  optimization Points(objective = (p - x(0.7))^2 + (q - y(0.7))^2 + (r - y(startTime))^2,
                      startTime = 0, finalTime = 2)
    "x = t^3/3 and y = t^2 + 1 are polynomials that the collocation represents exactly"
    parameter Real p(free = true);
    parameter Real q(free = true);
    parameter Real r(free = true);
    Real x(start = 0, fixed = true);
    Real y;
  equation
    der(x) = time^2;
    y = time^2 + 1;
  end Points;

  optimization Start(objective = 0, startTime = 0, finalTime = 2)
    "The initial equations are about the start time: x(0) = 1, z(0) = 0"
    Real x;
    Real y;
    Real z;
  initial equation
    y = 0;
    der(z) = 0;
  equation
    y = x - 1;
    der(x) = 1;
    der(z) = time - z;
  end Start;

  optimization End(objective = (p - y(finalTime))^2, startTime = 0, finalTime = 2)
    "x = t and y = 3 t"
    parameter Real p(free = true);
    Real x(start = 0, fixed = true);
    Real y;
  equation
    der(x) = 1;
    y = 3*x;
  end End;

  optimization Tied(objective = duration, startTime = 0, finalTime = duration)
    "As Fastest, with the free final time given by a parameter"
    parameter Real duration(free = true, min = 0.2, max = 10, initialGuess = 3);
    Real x(start = 0, fixed = true);
    Real v(start = 0, fixed = true);
    input Real u(min = -1, max = 1);
  equation
    der(x) = v;
    der(v) = u;
  constraint
    x(finalTime) = 1;
    v(finalTime) = 0;
  end Tied;

  function weighted
    input Real u;
    output Real y;
  protected
    Real part[2];
  algorithm
    part[1] := u;
    part[2] := 2*u;
    y := 0;
    for i in 1:2 loop
      y := y + i*part[i];
    end for;
  end weighted;

  optimization Arrays(objective = x(finalTime), startTime = 0, finalTime = 1)
    "der(x) = 1*2 + 2*4 = 10"
    Real x(start = 0, fixed = true);
    parameter Real two = 2;
  equation
    der(x) = weighted(two + 0*x);
  end Arrays;

  optimization AliasBound(objective = x(finalTime), startTime = 0, finalTime = 2)
    "The bounds of v also hold for u: x(2) = -1"
    Real x(start = 0, fixed = true);
    input Real u(min = -3, max = 3);
    Real v(min = -0.5, max = 0.5);
  equation
    der(x) = u;
    v = u;
  end AliasBound;
end Exact;
"""


@pytest.fixture(scope="module")
def exact(tmp_path_factory):
    """Returns a function that compiles a problem of EXACT_MOP, once."""
    if not HAS_CASADI:
        pytest.skip("CasADi 3 with IPOPT not installed")
    from pymodelica import compile_fmux, find_home

    try:
        find_home()
    except OSError:
        pytest.skip("JMODELICA_HOME installation not available")
    folder = tmp_path_factory.mktemp("exact")
    source = folder / "Exact.mop"
    source.write_text(EXACT_MOP, encoding="utf-8")
    compiled = {}

    def get(name: str):
        if name not in compiled:
            compiled[name] = compile_fmux(f"Exact.{name}", str(source), compile_to=str(folder))
        return load_fmux(compiled[name])

    return get


def solved(problem, **options):
    res = solve_collocation(problem, **options)
    assert res.success, res.status
    return res


def close(value, expected, tol=1e-5) -> bool:
    return math.isclose(float(value), expected, abs_tol=tol)


@pytest.mark.parametrize("scheme", ["radau", "legendre"])
def test_time_in_free_interval(exact, scheme) -> None:
    res = solved(exact("Clock"), n_e=8, scheme=scheme)
    assert close(res.final("finalTime"), 2.0)
    assert close(res["half"], 0.5)
    assert close(res.final("der(x)"), 2.0)


def test_objective_integrand_in_free_interval(exact) -> None:
    assert close(solved(exact("Fastest")).objective, 2.0, 1e-4)


def test_final_time_that_is_a_free_parameter(exact) -> None:
    from pyjmi.casadi_interface import OptimizationProblem

    res = solved(exact("Tied"))
    assert close(res.objective, 2.0, 1e-4)
    assert close(res.time[-1], 2.0, 1e-4)
    with pytest.raises(ValueError, match="free"):
        OptimizationProblem.from_fmux(exact("Tied")).setFinalTime(4)


def test_time_point_that_moves_in_free_interval_is_refused(exact) -> None:
    with pytest.raises(NotImplementedError, match="fixed fraction"):
        solve_collocation(exact("Drift"))


@pytest.mark.parametrize("scheme", ["radau", "legendre"])
@pytest.mark.parametrize("n_e", [1, 7, 10])
def test_time_point_between_mesh_points(exact, scheme, n_e) -> None:
    res = solved(exact("Points"), n_e=n_e, scheme=scheme)
    assert close(res["p"], 0.7**3 / 3)
    assert close(res["q"], 0.7**2 + 1)
    assert close(res["r"], 1.0)


@pytest.mark.parametrize("scheme", ["radau", "legendre"])
def test_initial_equations_hold_at_start_time(exact, scheme) -> None:
    res = solved(exact("Start"), n_e=4, scheme=scheme)
    assert res.time[0] == 0.0
    assert close(res.initial("x"), 1.0)
    assert close(res.initial("y"), 0.0)
    assert close(res.initial("z"), 0.0)


@pytest.mark.parametrize("scheme", ["radau", "legendre"])
def test_trajectories_reach_final_time(exact, scheme) -> None:
    res = solved(exact("End"), n_e=4, n_cp=2, scheme=scheme)
    assert close(res.time[-1], 2.0)
    assert close(res.final("x"), 2.0)
    assert close(res.final("y"), 6.0)
    assert close(res["p"], 6.0)
    assert all(len(values) == len(res.time) for values in res.trajectories.values())


def test_array_in_function(exact) -> None:
    assert close(solved(exact("Arrays"), n_e=2).objective, 10.0)


def test_bounds_of_alias(exact) -> None:
    assert close(solved(exact("AliasBound"), n_e=4).objective, -1.0)


@pytest.mark.skipif(not HAS_CASADI, reason="CasADi 3 with IPOPT not installed")
def test_unknown_scheme_is_refused() -> None:
    from pyjmi.casadi_interface import OptimizationProblem

    prob = parse_model_description(ET.fromstring(SAMPLE_XML))
    with pytest.raises(ValueError):
        solve_collocation(prob, scheme="lobatto")
    with pytest.raises(ValueError):
        OptimizationProblem.from_fmux(prob).optimize(options={"discr": "LGL"})


def test_changed_parameters_and_attributes(exact) -> None:
    from pyjmi.casadi_interface import OptimizationProblem

    def objective(change) -> float:
        op = OptimizationProblem.from_fmux(exact("Slide"))
        change(op)
        res = op.optimize(options={"n_e": 4})
        assert res.success, res.status
        return res.objective

    assert close(objective(lambda op: None), -1.0)
    # The bound of u depends on a parameter that depends on another one.
    assert close(objective(lambda op: op.set("half", 1.0)), -3.0)
    assert close(objective(lambda op: op.set("umax", 2.0)), -3.0)
    # A bound that is set directly replaces the expression.
    assert close(objective(lambda op: op.getVariable("u").setAttribute("min", -0.25)), 0.5)
    assert close(objective(lambda op: op.set("x0", 4.0)), 2.0)
    assert close(objective(lambda op: op.setFinalTime(5)), -4.0)
    assert close(objective(lambda op: op.set("finalTime", 5)), -4.0)
    assert close(objective(lambda op: op.set("tEnd", 5)), -4.0)
    assert close(objective(lambda op: op.setStartTime(1)), 0.0)

    # A parameter can be made free. The bound of u is then a constraint.
    def free_umax(op) -> None:
        op.getVariable("umax").setAttribute("free", True)
        op.getVariable("umax").setAttribute("max", 1.5)

    assert close(objective(free_umax), -2.0)

    op = OptimizationProblem.from_fmux(exact("Slide"))
    op.set("half", 1.5)
    op.set("tEnd", 5)
    assert close(op.get("umax"), 3.0)
    assert close(op.get_attr(op.getVariable("u"), "max"), 3.0)
    assert close(casadi.evalf(op.getFinalTime()), 5.0)
    with pytest.raises(ValueError, match="not a parameter"):
        op.set("x", 3.0)
    with pytest.raises(ValueError, match="free"):
        OptimizationProblem.from_fmux(exact("Clock")).setFinalTime(4)


def test_symbolic_changes_are_refused(exact) -> None:
    """optimize() does not read the symbolic problem, so it must not ignore a change of it."""
    from pyjmi.casadi_interface import Constraint, Equation, OptimizationProblem

    changes = [
        lambda op: op.setObjective(-op.getObjective()),
        lambda op: op.setObjectiveIntegrand(casadi.MX(1.0)),
        lambda op: op.addPathConstraint(Constraint(op.getVariable("u").getVar(), casadi.MX(0.0), "geq")),
        lambda op: op.addPointConstraint(Constraint(casadi.MX(0.0), casadi.MX(0.0))),
        lambda op: op.addDaeEquation(Equation(casadi.MX(0.0), casadi.MX(0.0))),
        lambda op: op.getDaeEquations()[0].setRhs(casadi.MX(1.0)),
        lambda op: op.addInitialEquation(Equation(casadi.MX(0.0), casadi.MX(0.0))),
        lambda op: op.setFinalTime(2 * op.getVariable("half").getVar()),
        lambda op: op.getVariable("u").setAttribute("max", op.getVariable("half").getVar()),
    ]
    for change in changes:
        op = OptimizationProblem.from_fmux(exact("Slide"))
        change(op)
        with pytest.raises(NotImplementedError):
            op.optimize()


@pytest.mark.skipif(not HAS_CASADI, reason="CasADi 3 with IPOPT not installed")
def test_set_alias_of_parameter() -> None:
    from pyjmi.casadi_interface import OptimizationProblem

    alias = """<ScalarVariable name="minus_k" valueReference="3" variability="parameter" causality="internal" alias="negatedAlias">
      <Real/><VariableCategory>independentParameter</VariableCategory>
    </ScalarVariable>
  </ModelVariables>"""
    prob = parse_model_description(ET.fromstring(SAMPLE_XML.replace("</ModelVariables>", alias)))
    op = OptimizationProblem.from_fmux(prob)
    op.set("minus_k", -5.0)
    assert close(op.get("k"), 5.0)
    assert close(op.get("minus_k"), -5.0)
    assert close(op.get("k2"), 10.0)


def test_linearize_around_optimization_result(exact) -> None:
    import numpy as np
    from pyjmi.casadi_interface import OptimizationProblem
    from pyjmi.linearization import linearize_dae_with_simresult

    op = OptimizationProblem.from_fmux(exact("Slide"))
    res = op.optimize(options={"n_e": 4})
    E, A, B, C, D, G, h, ref = linearize_dae_with_simresult(op, 1.0, res)
    assert np.allclose(np.array(h), 0.0, atol=1e-6)
    assert np.allclose(ref["x"], [0.0], atol=1e-5)
    assert np.allclose(ref["dx"], [-1.0], atol=1e-5)
    assert np.allclose(ref["u"], [-1.0], atol=1e-5)

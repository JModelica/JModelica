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
    op.set("x", 2.5)
    assert math.isclose(op.get("x"), 2.5, abs_tol=1e-12)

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

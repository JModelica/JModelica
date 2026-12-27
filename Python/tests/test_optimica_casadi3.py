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
  </ModelVariables>
  <equ:BindingEquations/>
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

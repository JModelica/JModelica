"""Tests for the parts of pyjmi that need PyFMI, and for pyjmi.log on what real FMUs
log. They are skipped without PyFMI. For the installation they need, see
test_pymodelica.py."""

import importlib
import math
import pathlib
import random

import numpy as np
import pytest

pytest.importorskip("pyfmi")

from pyfmi.common.algorithm_drivers import (InvalidAlgorithmOptionException,
                                            UnrecognizedOptionError)
from pyfmi.exceptions import FMUException

from pyjmi.log import gather_solves, parse_jmi_log
from pyjmi.optimization import dfo
from pyjmi.ukf import UKF, ScaledVariable, UKFOptions
from pymodelica import compile_fmu, load_fmu

MODELS = pathlib.Path(__file__).parents[1] / "src/tests_jmodelica/files/Modelica"

VDP = """\
model VDP "Van der Pol oscillator"
  parameter Real x1_0 = 0;
  parameter Real x2_0 = 1;
  Real x1(start = x1_0);
  Real x2(start = x2_0, nominal = 2);
  input Real u;
equation
  der(x1) = (1 - x2^2) * x1 - x2 + u;
  der(x2) = x1;
end VDP;
"""


@pytest.mark.parametrize("package", ["pyjmi", "pymodelica"])
def test_common_is_that_of_pyfmi(package):
    for name in "algorithm_drivers", "core", "io":
        module = importlib.import_module(f"{package}.common.{name}")
        assert module is importlib.import_module(f"pyfmi.common.{name}")


# ---------------------------------------------------------------------------
# pyjmi.log. The numbers are from tests_jmodelica/initialization of 2.14.
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module", params=["me 1.0", "cs 1.0", "me 2.0", "cs 2.0"])
def bouncing_bounds(request, tmp_path_factory):
    """Compiles the model, and returns a function that initializes it and returns
    the equation solves in the log."""
    directory = tmp_path_factory.mktemp("fmu")
    fmu = compile_fmu("BouncingBounds", MODELS / "BouncingBounds.mo", compile_to=directory,
                      target=request.param[:2], version=request.param[3:])

    def initialize(log_level=5, **options):
        log_file = str(directory / "log.txt")
        model = load_fmu(fmu, log_file_name=log_file, log_level=5)
        model.set("_log_level", log_level)
        for name, value in options.items():
            model.set("_" + name, value)
        model.initialize()
        module = "Slave" if request.param == "cs 1.0" else "Model"
        return gather_solves(parse_jmi_log(log_file, module))
    return initialize


def test_solves_in_a_log(bouncing_bounds):
    block_solve = bouncing_bounds(log_level=6)[0].block_solves[0]
    assert block_solve.variables.tolist() == ["x_2", "x_1"]
    assert block_solve.kinsol_exit_flag == "KIN_SUCCESS"
    assert len(block_solve.iterations) > 1
    first, last = block_solve.iterations[0], block_solve.iterations[-1]
    assert last.ivs == pytest.approx([math.sqrt(11), 5])
    assert last.scaled_residual_norm < 1e-6 < first.scaled_residual_norm
    # Of (x_1^2 + x_2^2 - 36, (x_1 - 10)^2 + x_2^2 - 36), whatever their order and sign.
    x_2, x_1 = first.ivs
    rows = {tuple(np.round(np.abs(row), 3)) for row in first.jacobian}
    assert rows == {(round(abs(2 * x_2), 3), round(abs(2 * x_1), 3)),
                    (round(abs(2 * x_2), 3), round(abs(2 * (x_1 - 10)), 3))}


def test_log_level(bouncing_bounds):
    assert bouncing_bounds(log_level=4) == []
    assert "jacobian" not in bouncing_bounds(log_level=5)[0].block_solves[0].iterations[0]


def test_scaling(bouncing_bounds):
    scaled = bouncing_bounds()[0].block_solves[0]
    assert scaled.nominal.tolist() == [1, 100]
    assert scaled.iterations[0].residual_scaling.tolist() != [1, 1]
    not_scaled = bouncing_bounds(iteration_variable_scaling=0,
                                 residual_equation_scaling=0)[0].block_solves[0]
    assert not_scaled.nominal.tolist() == [1, 1]
    assert "residual_scaling" not in not_scaled.iterations[0]


def test_failure(bouncing_bounds):
    with pytest.raises(FMUException):
        bouncing_bounds(nle_solver_max_iter=3)


@pytest.mark.parametrize("start", [-20, 0, 20])
def test_warnings_in_a_log(tmp_path, start):
    fmu = compile_fmu("TestInit", MODELS / "TestInitLogging.mo", compile_to=tmp_path,
                      compiler_options={"generate_only_initial_system": True,
                                        "enforce_bounds": False})
    log_file = str(tmp_path / "log.txt")
    model = load_fmu(fmu, log_file_name=log_file, log_level=4)
    model.set("_log_level", 4)
    model.set("x_start", start)
    model.initialize()
    assert model.get("x")[0] == pytest.approx(2)
    warnings = parse_jmi_log(log_file).find("StartOutOfBounds")
    if start == 0:
        assert warnings == []
    else:
        (warning,) = warnings
        assert (warning.iv, warning.min, warning.max) == ("x", -10, 10)
        assert (warning.start, warning.clamped_start) == (start, math.copysign(10, start))


# ---------------------------------------------------------------------------
# pyjmi.ukf. From tests_jmodelica/test_ukf.py of 2.14.
# ---------------------------------------------------------------------------

def test_scaled_variable():
    variable = ScaledVariable("x", 100, 8)
    assert (variable.get_scaled_value(), variable.get_actual_value()) == (12.5, 100)
    variable.set_actual_value(200)
    assert variable.get_scaled_value() == 25
    variable.set_scaled_value(12.5)
    assert variable.get_actual_value() == 100
    assert str(variable) == "{x | Value : 100.0 | Nominal : 8.0}\n"


def set_items(options, **values):
    for key, value in values.items():
        options[key] = value


@pytest.mark.parametrize("change", [set_items, UKFOptions.update])
def test_options(change):
    options = UKFOptions()
    change(options, alpha=1, kappa=-0.3, P_0={"x1": 0.1, "x2": 3.5}, P_n={"y": 10})
    assert options == {"alpha": 1, "beta": 2, "kappa": -0.3,
                       "P_0": {"x1": 0.1, "x2": 3.5}, "P_v": {}, "P_n": {"y": 10}}
    assert type(options["alpha"]) is type(options["P_n"]["y"]) is float
    for wrong in {"alpha": "a"}, {"P_0": ["x1", "1.0"]}, {"P_0": {"x1": "a"}}:
        with pytest.raises(InvalidAlgorithmOptionException):
            change(options, **wrong)
    with pytest.raises(UnrecognizedOptionError):
        change(options, P={"x1": 0.3})


@pytest.fixture(scope="module", params=["1.0", "2.0"])
def vdp(request, tmp_path_factory):
    directory = tmp_path_factory.mktemp("vdp")
    (directory / "VDP.mo").write_text(VDP)
    return compile_fmu("VDP", directory / "VDP.mo", version=request.param, compile_to=directory)


@pytest.fixture
def ukf(vdp, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # for the result files
    options = UKFOptions(P_0={"x2": 1, "x1": 2}, P_v={"x2": 1e-3, "x1": 1e-1}, P_n={"x1": 1e-4})
    return UKF(load_fmu(vdp), {"x2": 0, "x1": 1}, ["x1"], 0.01, options)


def test_create(ukf):
    assert [state.get_name() for state in ukf.x] == ["x1", "x2"]
    assert [state.get_actual_value() for state in ukf.x] == [1, 0]
    assert [state.get_nominal_value() for state in ukf.x] == [1, 2]
    assert [measurement.get_name() for measurement in ukf.mes] == ["x1"]
    # Divided by the squares of the nominal values.
    assert ukf.P.tolist() == [[2, 0], [0, 0.25]]
    assert ukf.P_v.tolist() == [[1e-1, 0], [0, 2.5e-4]]
    assert ukf.P_n.tolist() == [[1e-4]]
    assert ukf.Wm == pytest.approx([-9.99999e5] + 4 * [2.5e5])
    assert ukf.Wc == pytest.approx([-9.99996e5] + 4 * [2.5e5])


def test_update_options(ukf):
    ukf.update_options(alpha=1.0, beta=0.0, P_v={"x2": 1e-2, "x1": 1e-3})
    assert ukf.Wm.tolist() == ukf.Wc.tolist() == [0, 0.25, 0.25, 0.25, 0.25]
    assert ukf.P_v.tolist() == [[1e-3, 0], [0, 2.5e-3]]
    assert ukf.get_options()["beta"] == 0


def test_predict_and_update(ukf):
    u = (["u"], np.array([[0.0, 0.1]]))
    nominal = np.array([1, 2])

    ukf.predict(u)
    # The gain and covariance that 2.14 computed. Not its mean: with the default alpha,
    # the weights are 1e6, and so is the factor on the errors of the integrator.
    assert ukf.K[:, 0] * nominal == pytest.approx([0.99995099, 0.00497003], rel=1e-2)
    covariance = ukf.P * np.outer(nominal, nominal)
    assert np.diag(covariance) == pytest.approx([0.100099995, 1.00115269], rel=1e-2)
    assert covariance[0, 1] == covariance[1, 0] == pytest.approx(4.97003235e-7, rel=0.1)

    # The mean, against that of sigma points that were integrated with 40 digits.
    ukf.update_options(alpha=1.0)
    ukf.P = np.diag([2, 0.25])
    ukf.currTime = 0.0
    ukf.predict(u)
    assert ukf.xp[:, 0] * nominal == pytest.approx([1.000998626, 0.01000499658], abs=1e-6)
    assert ukf.yp[0, 0] == ukf.xp[0, 0]

    ukf.K = np.array([[0.1], [0.3]])
    ukf.xp = np.array([[1.2], [0.1]])
    ukf.yp = np.array([[1.18]])
    assert ukf.update({"x1": 1.24}) == pytest.approx({"x1": 1.206, "x2": 0.236})


class Flaky:
    """An integrator whose first simulations fail."""

    def __init__(self, failures):
        self.failures = failures

    def get_variable_nominal(self, name):
        return 1.0

    def reset(self):
        pass

    def set(self, name, value):
        assert name == "x_0"
        self.x = value

    def simulate_options(self):
        return {"CVode_options": {}}

    def simulate(self, start_time, final_time, options, input):
        if self.failures > 0:
            self.failures -= 1
            raise FMUException("Failed")
        return {"x": [self.x, self.x + final_time - start_time]}


def test_simulations_that_fail():
    options = UKFOptions(alpha=1.0, P_0={"x": 1.0}, P_v={"x": 0.0}, P_n={"x": 1.0})
    ukf = UKF(Flaky(failures=2), {"x": 1.0}, ["x"], 0.5, options)
    ukf.predict()
    assert ukf.fails == {0.0: 1}  # in one of the sigma points
    assert ukf.xp[0, 0] == pytest.approx(1.5)
    assert ukf.K[0, 0] == pytest.approx(0.5)
    with pytest.raises(FMUException):
        UKF(Flaky(failures=100), {"x": 1.0}, ["x"], 0.5, options).predict()


def test_estimates_a_state_that_is_not_measured(vdp, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    noise = random.Random(1)
    result = load_fmu(vdp).simulate(final_time=3, options={"ncp": 12})
    options = UKFOptions(alpha=1.0, P_0={"x1": 1.0, "x2": 1.0}, P_v={"x1": 1e-4, "x2": 1e-4},
                         P_n={"x1": 1e-2})
    ukf = UKF(load_fmu(vdp), {"x1": 1.0, "x2": -1.0}, ["x1"], 0.25, options)
    errors = []
    for x1, x2 in zip(result["x1"][1:], result["x2"][1:]):
        ukf.predict()
        estimate = ukf.update({"x1": x1 + noise.gauss(0, 0.1)})
        errors.append(abs(estimate["x2"] - x2))
    assert ukf.fails == {}
    assert errors[0] > 1
    assert max(errors[-5:]) < 0.1


# ---------------------------------------------------------------------------
# pyjmi.optimization.dfo
# ---------------------------------------------------------------------------

def test_parameter_estimation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "Decay.mo").write_text("""\
model Decay
  parameter Real x0 = 1;
  parameter Real k = 1;
  Real x(start = x0, fixed = true);
equation
  der(x) = -k * x;
end Decay;
""")
    fmu = compile_fmu("Decay", tmp_path / "Decay.mo", compile_to=tmp_path)
    t_meas = np.linspace(0, 2, 9)
    x_meas = 3 * np.exp(-0.7 * t_meas)

    model = load_fmu(fmu, log_level=0)

    def cost(parameters):
        model.reset()
        model.set(["x0", "k"], parameters)
        options = model.simulate_options()
        options["ncp"] = 50
        options["CVode_options"].update(verbosity=50, rtol=1e-6)
        result = model.simulate(final_time=2, options=options)
        return dfo.quad_err(t_meas, x_meas, result["time"], result["x"])

    x_opt, f_opt, *_ = dfo.fmin(cost, xstart=[2.5, 1.0], lb=[0, 0], ub=[10, 5], x_tol=1e-2)
    assert x_opt == pytest.approx([3, 0.7], abs=2e-2)
    assert f_opt < 1e-3

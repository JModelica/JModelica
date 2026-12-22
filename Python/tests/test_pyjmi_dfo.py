"""Tests for pyjmi.optimization.dfo. They need scipy, but not PyFMI: see
test_pyjmi_pyfmi.py for an optimization with an FMU."""

import numpy as np
import pytest

pytest.importorskip("scipy")

from pyjmi.optimization import dfo

BOTH = pytest.mark.parametrize("alg", [1, 2])


def bowl(x):
    return (x[0] - 1) ** 2 + 10 * (x[1] + 2) ** 2 + 3


@BOTH
def test_minimum(alg):
    x_opt, f_opt, iterations, evaluations, seconds = dfo.fmin(
        bowl, xstart=[2, 2], lb=[-5, -5], ub=[5, 5], alg=alg, x_tol=1e-7, f_tol=1e-10)
    assert x_opt == pytest.approx([1, -2], abs=1e-2)
    assert f_opt == pytest.approx(3, abs=1e-3)
    assert 0 < iterations < evaluations
    assert seconds > 0


@BOTH
@pytest.mark.parametrize("bounds, x", [({"lb": [2, -5]}, [2, -2]), ({"ub": [5, -3]}, [1, -3])])
def test_minimum_at_a_bound(alg, bounds, x):
    x_opt = dfo.fmin(bowl, xstart=[3, -4], alg=alg, x_tol=1e-7, f_tol=1e-10, **bounds)[0]
    assert x_opt == pytest.approx(x, abs=2e-2)


def test_one_variable_without_bounds():
    x_opt, f_opt, *_ = dfo.fmin(lambda x: abs(x[0] - 0.5), xstart=0, f_tol=1e-9)
    assert x_opt == pytest.approx([0.5], abs=1e-4)


def test_wrong_arguments():
    for bounds in {"lb": 2, "ub": 0}, {"lb": 1}, {"ub": 1}:
        with pytest.raises(ValueError):
            dfo.fmin(abs, xstart=1, **bounds)
    with pytest.raises(ValueError, match="bounds"):
        dfo.fmin(bowl, xstart=[0, 0], alg=2)
    with pytest.raises(ValueError, match="starting point"):
        dfo.fmin(bowl)
    with pytest.raises(ValueError, match="no method 5"):
        dfo.fmin(bowl, xstart=[0, 0], alg=5)
    with pytest.raises(NotImplementedError, match="differential_evolution"):
        dfo.fmin(bowl, lb=[0, 0], ub=[1, 1], alg=3)


@pytest.fixture
def cost_file(tmp_path, monkeypatch):
    """A file with a function, which is evaluated in other processes. It has numpy
    results, and a space in its path."""
    directory = tmp_path / "some where"
    directory.mkdir()
    monkeypatch.chdir(directory)
    path = directory / "cost.py"
    path.write_text("import numpy as np\n"
                    "def cost(x):\n"
                    "    assert x[0] < 100\n"
                    "    return np.sum((x - np.array([0.25, -0.5]))**2)\n")
    return str(path)


@pytest.mark.parametrize("cores", [1, 4])
def test_function_in_a_file(cost_file, cores):
    x_opt, f_opt, *_ = dfo.fmin(cost_file, xstart=[0.2, -0.4], nbr_cores=cores,
                                x_tol=0.2, f_tol=1e-9)
    assert x_opt == pytest.approx([0.25, -0.5], abs=0.2)
    assert f_opt == pytest.approx(np.sum((x_opt - [0.25, -0.5]) ** 2), rel=1e-12)


def test_function_in_a_file_that_fails(cost_file):
    with pytest.raises(OSError, match="went wrong"):
        dfo.fmin(cost_file, xstart=[200, 0], nbr_cores=1, debug=True)
    with open("err_file_dir_1.txt") as errors:
        assert "AssertionError" in errors.read()


def test_processes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    start = [1.1, -2.1]
    x_opt, f_opt, iterations, *_ = dfo.nelme_modified(bowl, start, lb=[0, -3], h=0.1,
                                                      max_iters=3, nbr_cores=2)
    assert iterations == 3
    assert f_opt == bowl(x_opt) < bowl(start)


def test_quadratic_error():
    t_meas = np.array([0.0, 1.0, 2.0])
    t_sim = np.array([0.0, 2.0])
    assert dfo.quad_err(t_meas, [0, 1, 2], t_sim, [0, 4]) == pytest.approx(0 + 1 + 4)
    assert dfo.quad_err(t_meas, [0, 1, 2], t_sim, [0, 4], 2) == pytest.approx(10)
    two = [[0, 1, 2], [0, 0, 0]], t_sim, [[0, 4], [1, 1]]
    assert dfo.quad_err(t_meas, *two) == pytest.approx(5 + 3)
    assert dfo.quad_err(t_meas, *two, [1, 10]) == pytest.approx(5 + 30)
    assert dfo.quad_err_simple(t_meas, *two) == pytest.approx(5 + 3)
    with pytest.raises(ValueError):
        dfo.quad_err(t_meas, [0, 1], t_sim, [0, 4])


def test_quadratic_error_with_an_event():
    # The result of a simulation has the time of an event twice. It is the mean of the
    # values before and after it that counts.
    t_meas, t_sim = [0.0, 1.0, 2.0], [0.0, 1.0, 1.0, 2.0]
    assert dfo.quad_err(t_meas, [0, 0, 0], t_sim, [0, 0, 4, 4]) == pytest.approx(4 + 16)
    assert dfo.quad_err(t_meas, [[0, 0, 0], [1, 1, 1]], t_sim,
                        [[0, 0, 4, 4], [1, 1, 1, 1]]) == pytest.approx(4 + 16)

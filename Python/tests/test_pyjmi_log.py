"""Tests for pyjmi.log. They need numpy, but not PyFMI: see test_pyjmi_pyfmi.py for
the logs of real FMUs."""

import copy
import pickle
import subprocess
import sys

import numpy as np
import pytest

from pyjmi import log as jmi_log
from pyjmi.log import parser, tree

PREFIX = "FMIL: module = Model, log level = 4: [INFO][FMU status:OK] "

# Shortened from the log of an FMU.
LOG = "FMIL: module = FMILIB, log level = 5: Allocating FMIL context\n" + "".join(
    PREFIX + line + "\n" for line in """\
<EquationSolve>Model equations evaluation invoked at <value name="t">        5.0000000000000000E-01</value>
  <JacobianUpdated><value name="block">"1.1"</value>
    <matrix name="jacobian">
        1.0000000000000000E+00,        -2.0000000000000000E+00;
        0.0000000000000000E+00,         4.0000000000000000E+00;
    </matrix>
  </JacobianUpdated>
  <ResidualScalingUpdated><value name="block">"1.1"</value>
    <vector name="scaling">        1.0000000000000000E+00,         5.0000000000000000E-01</vector>
  </ResidualScalingUpdated>
  <NewtonSolve>Newton solver invoked for <value name="block">"1.1"</value>
    <vector name="variables">"x[1,2]", "'größe; m'"</vector>
    <KinsolInfo><value name="iteration_index">0</value>
      <vector name="ivs">        1.0000000000000000E+00,                          NAN</vector>
    </KinsolInfo>
    <KinsolInfo><value name="iteration_index">1</value>
    </KinsolInfo>
    Newton solver finished with <value name="kinsol_exit_flag">KIN_SUCCESS</value>
  </NewtonSolve>
</EquationSolve>""".splitlines())


@pytest.fixture
def log_file(tmp_path):
    path = tmp_path / "log.txt"
    path.write_text(LOG, encoding="utf-8")
    return path


@pytest.mark.parametrize("text, value", [
    (" 12 ", 12),
    ("       -1.5000000000000000E+01", -15.0),
    ("KIN_SUCCESS", "KIN_SUCCESS"),
    ('"2"', "2"),
    ('"say ""hi"""', 'say "hi"'),
    ('""', ""),
    ('"nan"', "nan"),
    ("-INF", -np.inf),
    ("information", "information"),
])
def test_value(text, value):
    parsed = parser.parse_value(text)
    assert parsed == value
    assert type(parsed) is type(value)


@pytest.mark.parametrize("text", ["nan", "NAN", "-nan(ind)", "-NAN(IND)"])
def test_value_not_a_number(text):
    assert np.isnan(parser.parse_value(text))


def test_vector():
    numbers = parser.parse_vector(" 1.0E+00,  2.5E+00 ")
    assert numbers.dtype == float
    assert numbers.tolist() == [1.0, 2.5]
    assert parser.parse_vector("  ").shape == (0,)
    assert parser.parse_vector("7").tolist() == [7]
    names = parser.parse_vector('"x", "a[1,2]", "", y')
    assert names.tolist() == ["x", "a[1,2]", "", "y"]


def test_matrix():
    matrix = parser.parse_matrix("\n 1.0, 2.0;\n 3.0, 4.0;\n 5.0, 6.0;\n")
    assert matrix.tolist() == [[1, 2], [3, 4], [5, 6]]
    assert parser.parse_matrix("").shape == (0, 0)


def test_gather_solves(log_file):
    (solve,) = jmi_log.gather_solves(jmi_log.parse_jmi_log(log_file))
    assert solve.t == 0.5
    (block_solve,) = solve.block_solves
    assert block_solve.block == "1.1"
    assert block_solve.variables.tolist() == ["x[1,2]", "'größe; m'"]
    assert block_solve.kinsol_exit_flag == "KIN_SUCCESS"
    assert block_solve.initial_residual_scaling.tolist() == [1, 0.5]
    first, second = block_solve.iterations
    assert first.ivs[0] == 1 and np.isnan(first.ivs[1])
    assert first.jacobian.tolist() == [[1, -2], [0, 4]]
    assert first.jacobian_updated and not second.jacobian_updated
    assert first.residual_scaling is block_solve.initial_residual_scaling


def test_extract(log_file, tmp_path):
    xml = tmp_path / "log.xml"
    jmi_log.extract_jmi_log(xml, log_file)
    assert "FMIL" not in xml.read_text(encoding="utf-8")
    extracted, direct = tmp_path / "extracted.txt", tmp_path / "direct.txt"
    jmi_log.prettyprint_to_file(extracted, jmi_log.parse_xml_log(xml))
    jmi_log.prettyprint_to_file(direct, jmi_log.parse_jmi_log(log_file))
    text = extracted.read_text(encoding="utf-8")
    assert text == direct.read_text(encoding="utf-8")
    assert "<kinsol_exit_flag = 'KIN_SUCCESS'>" in text
    assert "größe" in text


def test_other_module(log_file):
    # A co-simulation FMU with FMI 1.0 is called Slave in the log.
    log_file.write_text(LOG.replace("module = Model", "module = Slave"), encoding="utf-8")
    assert jmi_log.gather_solves(jmi_log.parse_jmi_log(log_file)) == []
    assert len(jmi_log.parse_jmi_log(log_file, "Slave").find("NewtonSolve")) == 1


def test_log_that_is_cut_off(log_file, capsys):
    lines = LOG.splitlines(keepends=True)
    log_file.write_text("".join(lines[:-2]), encoding="utf-8")
    with pytest.raises(Exception, match="Failed to parse"):
        jmi_log.parse_jmi_log(log_file)
    log = jmi_log.parse_jmi_log(log_file, accept_errors=True)
    assert "incomplete" in capsys.readouterr().out
    assert len(jmi_log.gather_solves(log)[0].block_solves[0].iterations) == 2


def test_node():
    node = tree.Node("Solve")
    node.add(tree.Comment("text"))
    node.add(1.5, "t")
    assert "t" in node and "x" not in node
    assert node.t == node["t"] == 1.5
    assert not hasattr(node, "x")
    with pytest.raises(KeyError):
        node["x"]
    assert "['t']" in repr(node)
    for duplicate in copy.deepcopy(node), pickle.loads(pickle.dumps(node)):
        assert duplicate.type == "Solve" and duplicate.t == 1.5


def test_package():
    # In a new process, to see what importing it does.
    script = """
import sys, numpy
before = set(dir(numpy))
sys.modules.update(dict.fromkeys(["pyfmi", "casadi", "jpype"]))
import pyjmi, pyjmi.log
assert not hasattr(numpy, "int") or "int" in before
assert pyjmi.__version__
from pyjmi import transfer_optimization_problem
try:
    transfer_optimization_problem("Dummy")
except ImportError as e:
    assert "casadi" in str(e).lower()
else:
    raise AssertionError
assert not hasattr(pyjmi, "nonsense")
"""
    subprocess.run([sys.executable, "-c", script], check=True)

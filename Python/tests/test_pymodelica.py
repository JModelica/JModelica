"""Tests for pymodelica, against a real JModelica installation.

It needs one that pymodelica can find: install the wheel, or put Python/src on
PYTHONPATH and set JMODELICA_HOME to the tree that package_portable.py made.
"""

import io
import os
import subprocess
import sys
import zipfile

import pytest

from pymodelica import compile_fmu, compile_fmux, compiler, compiler_exceptions, find_home, home
from pymodelica.compiler_logging import CompilerLogHandler

MODEL = """\
model Decay "Exponential decay"
  parameter Real k = 1;
  Real x(start = 1, fixed = true);
equation
  der(x) = -k * x;
end Decay;

model Undeclared
  Real x = y + 1;
end Undeclared;
"""


@pytest.fixture
def model(tmp_path):
    # With a space and a character outside ASCII, as in many home directories.
    directory = tmp_path / "my mödels"
    directory.mkdir()
    path = directory / "Decay.mo"
    path.write_text(MODEL, encoding="utf-8")
    return path


@pytest.mark.parametrize("target", ["me", "cs", "me+cs"])
def test_compile(model, target):
    fmu = compile_fmu("Decay", str(model), target=target, compile_to=str(model.parent))
    assert os.path.samefile(fmu, model.parent / "Decay.fmu")
    assert fmu.get_warnings() == []
    with zipfile.ZipFile(fmu) as archive:
        names = archive.namelist()
        description = archive.read("modelDescription.xml").decode()
    assert any(name.startswith("binaries/") for name in names)
    assert ("<ModelExchange" in description) == ("me" in target)
    assert ("<CoSimulation" in description) == ("cs" in target)


def test_accepts_paths_and_options(model):
    fmu = compile_fmu("Decay", model, version="1.0", compile_to=model.parent / "sub" / "other.fmu",
                      compiler_options={"generate_html_diagnostics": False,
                                        "nle_solver_tol_factor": 1e-3})
    assert os.path.samefile(fmu, model.parent / "sub" / "other.fmu")


def test_the_users_modelicapath_is_added_to_the_standard_library(model, monkeypatch):
    library = model.parent / "MyLibrary"
    library.mkdir()
    (library / "package.mo").write_text("""\
package MyLibrary
  model M
    Modelica.Blocks.Sources.Sine sine(freqHz = 1);
  end M;
end MyLibrary;
""")
    monkeypatch.setenv("MODELICAPATH", str(model.parent))
    assert os.path.isfile(compile_fmu("MyLibrary.M", compile_to=model.parent))


def test_errors_in_the_model(model):
    with pytest.raises(compiler_exceptions.CompilerError) as caught:
        compile_fmu("Undeclared", str(model), compile_to=str(model.parent))
    (error,) = caught.value.errors
    assert error.line == "9"
    assert "y" in error.message
    assert "Decay.mo" in str(caught.value)


def test_unknown_model(model):
    with pytest.raises(compiler_exceptions.ModelicaClassNotFoundError):
        compile_fmu("Nope", str(model))


def test_unknown_option(model):
    with pytest.raises(compiler_exceptions.UnknownOptionError):
        compile_fmu("Decay", str(model), compiler_options={"nonsense": 1})


def test_compile_fmux_optimica(tmp_path):
    mop = tmp_path / "SimpleOpt.mop"
    mop.write_text(
        """\
optimization SimpleOpt(objective = x(finalTime), startTime = 0, finalTime = 1)
  Real x(start = 1, fixed = true);
  input Real u(min = -1, max = 1);
equation
  der(x) = u;
end SimpleOpt;
""",
        encoding="utf-8",
    )
    fmux = compile_fmux("SimpleOpt", str(mop), compile_to=str(tmp_path))
    assert os.path.samefile(fmux, tmp_path / "SimpleOpt.fmux")
    with zipfile.ZipFile(fmux) as archive:
        description = archive.read("modelDescription.xml").decode("utf-8")
    assert "<opt:Optimization" in description
    assert "<exp:TimedVariable" in description


def test_bad_arguments(model):
    with pytest.raises(compiler_exceptions.IllegalCompilerArgumentError):
        compile_fmu("Decay", str(model), target="fmu")
    with pytest.raises(compiler_exceptions.IllegalCompilerArgumentError):
        compile_fmu("Decay", str(model), compiler="fortran")
    with pytest.raises(NotImplementedError):
        compile_fmu("Decay", str(model), separate_process=False)


def test_java_that_does_not_start(model):
    with pytest.raises(OSError, match="nonsense"):
        compile_fmu("Decay", str(model), jvm_args="-XX:nonsense")


def test_options_to_string():
    options = {"a": True, "b": False, "c": 1.5, "d": "True story", "e": ["x", "y"]}
    assert compiler._gen_compiler_options(options) == \
        f"a:true,b:false,c:1.5,d:True story,e:x{os.pathsep}y"


def test_log_that_is_cut_off():
    log = CompilerLogHandler()
    log.start(io.StringIO("<compilation>\n<Error>\n  <value name='kind'>"))
    with pytest.raises(OSError, match="Unexpected end of output"):
        log.end()


def test_home_from_the_environment(tmp_path, monkeypatch):
    real = find_home()
    monkeypatch.setenv("JMODELICA_HOME", str(tmp_path))
    with pytest.raises(OSError, match="not a JModelica installation"):
        find_home()
    monkeypatch.setenv("JMODELICA_HOME", real)
    assert os.path.samefile(find_home(), real)


def test_home_from_the_path(tmp_path, monkeypatch):
    fake = tmp_path / "elsewhere"
    (fake / "bin").mkdir(parents=True)
    (fake / "lib").mkdir()
    (fake / "lib" / "Compiler.jar").touch()
    command = fake / "bin" / ("jmodelica.bat" if sys.platform == "win32" else "jmodelica")
    command.touch(mode=0o755)
    monkeypatch.delenv("JMODELICA_HOME", raising=False)
    monkeypatch.setenv("PATH", str(fake / "bin"))
    # Not next to the package, where the wheel has one.
    monkeypatch.setattr(home, "__file__", str(tmp_path / "home.py"))
    assert os.path.samefile(find_home(), fake)
    monkeypatch.setenv("PATH", "")
    with pytest.raises(OSError, match="not found"):
        find_home()


def test_command():
    done = subprocess.run([sys.executable, "-m", "pymodelica", "--version"],
                          capture_output=True, text=True, check=True)
    with open(os.path.join(find_home(), "version.txt")) as version:
        assert done.stdout.strip() == version.read().strip()


def test_works_without_other_packages():
    script = '''
import sys
sys.modules.update(dict.fromkeys(["numpy", "scipy", "pyfmi", "jpype", "lxml"]))
import pymodelica
assert pymodelica.find_home()
try:
    import pymodelica.common
except ImportError as e:
    assert "needs PyFMI" in str(e)
else:
    raise AssertionError
'''
    subprocess.run([sys.executable, "-c", script], check=True)

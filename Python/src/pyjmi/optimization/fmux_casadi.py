"""Read an Optimica FMUX XML description and solve it with CasADi 3 and IPOPT.

This replaces the legacy CasADi 2 / JCC / ModelicaCasADiInterface C++ bridge
with a pure-Python reader over the ``modelDescription.xml`` produced by
``OptimicaCompiler -target=fmux``. CasADi 3 (installed from PyPI with bundled
IPOPT and MUMPS) is imported lazily when building or solving an NLP, so reading
and inspecting FMUX metadata needs only the Python standard library.

Example::

    from pymodelica import compile_fmux
    from pyjmi.optimization.fmux_casadi import load_fmux, solve_collocation

    fmux = compile_fmux("VDP_pack.VDP_Opt_Simple", "VDP.mop")
    problem = load_fmux(fmux)
    res = solve_collocation(problem, n_e=30, n_cp=3)
    print(res.objective, res.final("x1"))
"""

from __future__ import annotations

import math
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

EXP_NS = "https://svn.jmodelica.org/trunk/XML/daeExpressions.xsd"
EQU_NS = "https://svn.jmodelica.org/trunk/XML/daeEquations.xsd"
FUN_NS = "https://svn.jmodelica.org/trunk/XML/daeFunctions.xsd"
OPT_NS = "https://svn.jmodelica.org/trunk/XML/daeOptimization.xsd"


def _tag(ns: str, name: str) -> str:
    return f"{{{ns}}}{name}"


def _local(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() == "true"


def _parse_float(value: str | None) -> float | None:
    if value is None:
        return None
    return float(value)


def _qualified_name(elem: ET.Element) -> str:
    parts = [
        p.attrib["name"]
        for p in elem.findall(_tag(EXP_NS, "QualifiedNamePart"))
    ]
    return ".".join(parts)


@dataclass
class FmuxVariable:
    name: str
    value_reference: int
    variability: str
    causality: str
    alias: str
    category: str
    var_type: str
    min: float | None = None
    max: float | None = None
    nominal: float | None = None
    start: float | None = None
    fixed: bool | None = None
    free: bool = False
    initial_guess: float | None = None
    attribute_expressions: dict[str, ET.Element] = field(default_factory=dict)

    @property
    def guess(self) -> float:
        if self.initial_guess is not None:
            return self.initial_guess
        if self.start is not None:
            return self.start
        lo = self.min if self.min is not None else -math.inf
        hi = self.max if self.max is not None else math.inf
        if math.isfinite(lo) and math.isfinite(hi):
            return 0.5 * (lo + hi)
        if math.isfinite(lo):
            return max(0.0, lo)
        if math.isfinite(hi):
            return min(0.0, hi)
        return 0.0


@dataclass
class IntervalTime:
    value: float
    free: bool
    initial_guess: float


@dataclass
class FmuxConstraint:
    kind: str  # "eq", "leq", "geq"
    lhs: ET.Element
    rhs: ET.Element


@dataclass
class FmuxFunctionVar:
    name: str
    var_type: str
    kind: str  # "output", "input", "protected"
    binding: ET.Element | None = None
    size: list[ET.Element] = field(default_factory=list)


@dataclass
class FmuxFunction:
    name: str
    outputs: list[FmuxFunctionVar]
    inputs: list[FmuxFunctionVar]
    protected: list[FmuxFunctionVar]
    algorithm: ET.Element | None


@dataclass
class FmuxProblem:
    model_name: str
    variables: dict[str, FmuxVariable]
    binding_equations: dict[str, ET.Element]
    dynamic_equations: list[ET.Element]
    initial_equations: list[ET.Element]
    objective: ET.Element | None
    objective_integrand: ET.Element | None
    start_time: IntervalTime
    final_time: IntervalTime
    static: bool
    normalized: bool
    time_points: dict[int, float]
    path_constraints: list[FmuxConstraint]
    point_constraints: list[FmuxConstraint]
    functions: dict[str, FmuxFunction] = field(default_factory=dict)

    def canonical_aliases(self) -> dict[str, tuple[str, float]]:
        """Map every variable name to (canonical_name, sign)."""
        by_vr: dict[tuple[str, int], str] = {}
        for var in self.variables.values():
            if var.alias == "noAlias":
                by_vr[(var.var_type, var.value_reference)] = var.name
        mapping: dict[str, tuple[str, float]] = {}
        for var in self.variables.values():
            key = (var.var_type, var.value_reference)
            target = by_vr.get(key, var.name)
            sign = -1.0 if var.alias == "negatedAlias" else 1.0
            mapping[var.name] = (target, sign)
        return mapping

    def states(self) -> list[FmuxVariable]:
        return [
            v
            for v in self.variables.values()
            if v.alias == "noAlias" and v.category == "state" and v.var_type == "Real"
        ]

    def derivatives(self) -> list[FmuxVariable]:
        return [
            v
            for v in self.variables.values()
            if v.alias == "noAlias" and v.category == "derivative" and v.var_type == "Real"
        ]

    def inputs(self) -> list[FmuxVariable]:
        return [
            v
            for v in self.variables.values()
            if v.alias == "noAlias"
            and v.causality == "input"
            and v.category == "algebraic"
            and v.var_type == "Real"
        ]

    def algebraics(self) -> list[FmuxVariable]:
        return [
            v
            for v in self.variables.values()
            if v.alias == "noAlias"
            and v.causality != "input"
            and v.category == "algebraic"
            and v.var_type == "Real"
        ]

    def _is_bound(self, var: FmuxVariable) -> bool:
        """
        True if a parameter is given by its binding equation.

        A finalTime that is given by a free parameter is itself marked as free.
        """
        return var.name in self.binding_equations and (
            not var.free or var.category == "dependentParameter"
        )

    def free_parameters(self) -> list[FmuxVariable]:
        return [
            v
            for v in self.variables.values()
            if v.alias == "noAlias"
            and v.variability == "parameter"
            and v.free
            and v.var_type == "Real"
            and not self._is_bound(v)
        ]

    def fixed_parameters(self) -> list[FmuxVariable]:
        return [
            v
            for v in self.variables.values()
            if v.alias == "noAlias"
            and v.variability in ("parameter", "constant")
            and (not v.free or self._is_bound(v))
        ]


def load_fmux(path: str | Path) -> FmuxProblem:
    """Load an ``FmuxProblem`` from a ``.fmux`` archive or ``modelDescription.xml``."""
    p = Path(path)
    if zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as archive:
            xml_bytes = archive.read("modelDescription.xml")
        root = ET.fromstring(xml_bytes)
    else:
        root = ET.parse(p).getroot()
    return parse_model_description(root)


def parse_model_description(root: ET.Element) -> FmuxProblem:
    """Parse a ``jmodelicaModelDescription`` XML element into an ``FmuxProblem``."""
    model_name = root.attrib.get("modelName", "")

    variables: dict[str, FmuxVariable] = {}
    mv = root.find("ModelVariables")
    if mv is not None:
        for sv in mv.findall("ScalarVariable"):
            name = sv.attrib["name"]
            vr = int(sv.attrib["valueReference"])
            variability = sv.attrib.get("variability", "continuous")
            causality = sv.attrib.get("causality", "internal")
            alias = sv.attrib.get("alias", "noAlias")

            var_type = "Real"
            type_elem: ET.Element | None = None
            for candidate in ("Real", "Integer", "Boolean", "String", "Enumeration"):
                found = sv.find(candidate)
                if found is not None:
                    var_type = candidate
                    type_elem = found
                    break

            cat_elem = sv.find("VariableCategory")
            category = cat_elem.text.strip() if (cat_elem is not None and cat_elem.text) else "algebraic"

            attrs = type_elem.attrib if type_elem is not None else {}
            start_val: float | None = None
            if "start" in attrs:
                if var_type in ("Real", "Integer", "Enumeration"):
                    start_val = float(attrs["start"])
                elif var_type == "Boolean":
                    start_val = 1.0 if _parse_bool(attrs["start"]) else 0.0

            ig_val: float | None = None
            if "initialGuess" in attrs and var_type in ("Real", "Integer"):
                ig_val = float(attrs["initialGuess"])

            fixed_val = _parse_bool(attrs["fixed"]) if "fixed" in attrs else None
            attr_exps: dict[str, ET.Element] = {}
            ae_block = sv.find("AttributeExpressions")
            if ae_block is not None:
                for ae in ae_block.findall("Attribute"):
                    children = list(ae)
                    if children:
                        attr_exps[ae.attrib["name"]] = children[0]

            variables[name] = FmuxVariable(
                name=name,
                value_reference=vr,
                variability=variability,
                causality=causality,
                alias=alias,
                category=category,
                var_type=var_type,
                min=_parse_float(attrs.get("min")) if var_type in ("Real", "Integer", "Enumeration") else None,
                max=_parse_float(attrs.get("max")) if var_type in ("Real", "Integer", "Enumeration") else None,
                nominal=_parse_float(attrs.get("nominal")) if var_type == "Real" else None,
                start=start_val,
                fixed=fixed_val,
                free=_parse_bool(attrs.get("free"), False),
                initial_guess=ig_val,
                attribute_expressions=attr_exps,
            )

    binding_equations: dict[str, ET.Element] = {}
    be_block = root.find(_tag(EQU_NS, "BindingEquations"))
    if be_block is not None:
        for be in be_block.findall(_tag(EQU_NS, "BindingEquation")):
            param_elem = be.find(_tag(EQU_NS, "Parameter"))
            exp_elem = be.find(_tag(EQU_NS, "BindingExp"))
            if param_elem is not None and exp_elem is not None and len(exp_elem) > 0:
                binding_equations[_qualified_name(param_elem)] = exp_elem[0]

    def _read_equations(block_name: str) -> list[ET.Element]:
        block = root.find(_tag(EQU_NS, block_name))
        if block is None:
            return []
        result: list[ET.Element] = []
        for eq in block:
            local = _local(eq.tag)
            if local == "Equation" and len(eq) > 0:
                result.append(eq[0])
            elif local == "FunctionCallEquation":
                result.append(eq)
        return result

    dynamic_equations = _read_equations("DynamicEquations")
    initial_equations = _read_equations("InitialEquations")

    objective: ET.Element | None = None
    objective_integrand: ET.Element | None = None
    start_time = IntervalTime(0.0, False, 0.0)
    final_time = IntervalTime(1.0, False, 1.0)
    static = False
    normalized = False
    time_points: dict[int, float] = {}
    path_constraints: list[FmuxConstraint] = []
    point_constraints: list[FmuxConstraint] = []

    opt = root.find(_tag(OPT_NS, "Optimization"))
    if opt is not None:
        static = _parse_bool(opt.attrib.get("static"), False)
        normalized = _parse_bool(opt.attrib.get("normalized"), False)

        obj_el = opt.find(_tag(OPT_NS, "ObjectiveFunction"))
        if obj_el is not None and len(obj_el) > 0:
            child = obj_el[0]
            if not (_local(child.tag) == "StringLiteral" and (child.text or "").startswith("No ")):
                objective = child

        int_el = opt.find(_tag(OPT_NS, "IntegrandObjectiveFunction"))
        if int_el is not None and len(int_el) > 0:
            child = int_el[0]
            if not (_local(child.tag) == "StringLiteral" and (child.text or "").startswith("No ")):
                objective_integrand = child

        def _parse_interval(tag_name: str, default_val: float) -> IntervalTime:
            el = opt.find(_tag(OPT_NS, tag_name))
            if el is None:
                return IntervalTime(default_val, False, default_val)
            v_el = el.find(_tag(OPT_NS, "Value"))
            f_el = el.find(_tag(OPT_NS, "Free"))
            g_el = el.find(_tag(OPT_NS, "InitialGuess"))
            val = float(v_el.text) if (v_el is not None and v_el.text) else default_val
            free = _parse_bool(f_el.text if f_el is not None else None, False)
            guess = float(g_el.text) if (g_el is not None and g_el.text) else val
            return IntervalTime(val, free, guess)

        start_time = _parse_interval("IntervalStartTime", 0.0)
        final_time = _parse_interval("IntervalFinalTime", 1.0)

        tp_block = opt.find(_tag(OPT_NS, "TimePoints"))
        if tp_block is not None:
            for tp in tp_block.findall(_tag(OPT_NS, "TimePoint")):
                time_points[int(tp.attrib["index"])] = float(tp.attrib["value"])

        def _parse_constraints(block_name: str) -> list[FmuxConstraint]:
            block = opt.find(_tag(OPT_NS, block_name))
            if block is None:
                return []
            items: list[FmuxConstraint] = []
            kind_map = {"ConstraintEq": "eq", "ConstraintLeq": "leq", "ConstraintGeq": "geq"}
            for c in block:
                kind = kind_map.get(_local(c.tag))
                if kind is not None and len(c) == 2:
                    items.append(FmuxConstraint(kind=kind, lhs=c[0], rhs=c[1]))
            return items

        path_constraints = _parse_constraints("PathConstraints")
        point_constraints = _parse_constraints("PointConstraints")

    for name, interval in (("startTime", start_time), ("finalTime", final_time)):
        if name in variables and variables[name].free:
            interval.free = True

    functions: dict[str, FmuxFunction] = {}
    fn_list = root.find(_tag(FUN_NS, "FunctionsList"))
    if fn_list is not None:
        for fn in fn_list.findall(_tag(FUN_NS, "Function")):
            name_el = fn.find(_tag(FUN_NS, "Name"))
            if name_el is None:
                continue
            fn_name = _qualified_name(name_el)

            def _read_fvars(tag_name: str, kind: str) -> list[FmuxFunctionVar]:
                out: list[FmuxFunctionVar] = []
                for fv in fn.findall(_tag(FUN_NS, tag_name)):
                    n_el = fv.find(_tag(FUN_NS, "Name"))
                    if n_el is None:
                        continue
                    b_el = fv.find(_tag(FUN_NS, "BindingExpression"))
                    binding = b_el[0] if (b_el is not None and len(b_el) > 0) else None
                    s_el = fv.find(_tag(FUN_NS, "Size"))
                    out.append(
                        FmuxFunctionVar(
                            name=_qualified_name(n_el),
                            var_type=fv.attrib.get("type", "Real"),
                            kind=kind,
                            binding=binding,
                            size=list(s_el) if s_el is not None else [],
                        )
                    )
                return out

            functions[fn_name] = FmuxFunction(
                name=fn_name,
                outputs=_read_fvars("OutputVariable", "output"),
                inputs=_read_fvars("InputVariable", "input"),
                protected=_read_fvars("ProtectedVariable", "protected"),
                algorithm=fn.find(_tag(FUN_NS, "Algorithm")),
            )

    return FmuxProblem(
        model_name=model_name,
        variables=variables,
        binding_equations=binding_equations,
        dynamic_equations=dynamic_equations,
        initial_equations=initial_equations,
        objective=objective,
        objective_integrand=objective_integrand,
        start_time=start_time,
        final_time=final_time,
        static=static,
        normalized=normalized,
        time_points=time_points,
        path_constraints=path_constraints,
        point_constraints=point_constraints,
        functions=functions,
    )


@dataclass
class OptimizationResult:
    success: bool
    status: str
    objective: float
    time: Any  # numpy.ndarray
    trajectories: dict[str, Any]
    parameters: dict[str, float]

    def __getitem__(self, name: str) -> Any:
        if name in self.trajectories:
            return self.trajectories[name]
        if name in self.parameters:
            return self.parameters[name]
        raise KeyError(name)

    def final(self, name: str) -> float:
        if name in self.parameters:
            return float(self.parameters[name])
        return float(self.trajectories[name][-1])

    def initial(self, name: str) -> float:
        if name in self.parameters:
            return float(self.parameters[name])
        return float(self.trajectories[name][0])


def _import_casadi():
    try:
        import casadi
        import numpy as np
    except ImportError as exc:
        raise ImportError(
            "solve_collocation requires CasADi 3 and NumPy (`pip install casadi numpy`)."
        ) from exc
    return casadi, np


class _Evaluator:
    """Translate FMUX XML expressions into CasADi MX (or numeric) values."""

    def __init__(
        self,
        ca: Any,
        problem: FmuxProblem,
        aliases: dict[str, tuple[str, float]],
        *,
        env: dict[str, Any],
        der_env: dict[str, Any],
        time_sym: Any = None,
        timed_lookup: Any = None,
    ) -> None:
        self.ca = ca
        self.problem = problem
        self.aliases = aliases
        self.env = env
        self.der_env = der_env
        self.time_sym = time_sym
        self.timed_lookup = timed_lookup

    def _lookup_name(self, name: str, env: dict[str, Any]) -> Any:
        if name in env:
            return env[name]
        if name in self.aliases:
            target, sign = self.aliases[name]
            if target in env:
                val = env[target]
                return -val if sign < 0 else val
        raise KeyError(f"Unresolved FMUX identifier: {name}")

    def _indices(self, subs_el: ET.Element, env: dict[str, Any]) -> list[int]:
        return [
            int(round(float(self.eval(idx[0], env))))
            for idx in subs_el.findall(_tag(EXP_NS, "IndexExpression"))
        ]

    def _assign(self, target: ET.Element, value: Any, scope: dict[str, Any]) -> None:
        """Assign to a variable or an array element in the scope of a function."""
        name = _qualified_name(target)
        parts = target.findall(_tag(EXP_NS, "QualifiedNamePart"))
        subs_el = parts[-1].find(_tag(EXP_NS, "ArraySubscripts")) if parts else None
        if subs_el is None:
            scope[name] = value
            return

        def replaced(array: Any, indices: list[int]) -> Any:
            if not indices:
                return value
            if not isinstance(array, (list, tuple)) or not 1 <= indices[0] <= len(array):
                raise IndexError(f"Index {indices[0]} of {name} is outside the array")
            # A copy: other scopes can hold the same list.
            changed = list(array)
            changed[indices[0] - 1] = replaced(array[indices[0] - 1], indices[1:])
            return changed

        scope[name] = replaced(scope.get(name), self._indices(subs_el, scope))

    def eval(self, elem: ET.Element, local_env: dict[str, Any] | None = None) -> Any:
        ca = self.ca
        env = self.env if local_env is None else local_env
        tag = _local(elem.tag)

        if tag == "RealLiteral":
            return float(elem.text or "0")
        if tag == "IntegerLiteral":
            return int(elem.text or "0")
        if tag == "BooleanLiteral":
            return 1.0 if _parse_bool(elem.text) else 0.0
        if tag == "Time":
            if self.time_sym is None:
                raise ValueError("Time referenced outside a dynamic/collocation context")
            return self.time_sym
        if tag == "Identifier":
            parts = elem.findall(_tag(EXP_NS, "QualifiedNamePart"))
            name = ".".join(p.attrib["name"] for p in parts)
            # Check for array subscripts on the last part (1-based Modelica index).
            if parts and parts[-1].find(_tag(EXP_NS, "ArraySubscripts")) is not None:
                subs_el = parts[-1].find(_tag(EXP_NS, "ArraySubscripts"))
                indices = self._indices(subs_el, env)
                if name in env and isinstance(env[name], (list, tuple)):
                    val = env[name]
                    for idx in indices:
                        if not 1 <= idx <= len(val):
                            raise IndexError(f"Index {idx} of {name} is outside 1:{len(val)}")
                        val = val[idx - 1]
                    return val
                subscripted = f"{name}[{','.join(str(i) for i in indices)}]"
                return self._lookup_name(subscripted, env)
            return self._lookup_name(name, env)
        if tag == "Der":
            ident = elem[0]
            name = _qualified_name(ident)
            der_name = f"der({name})"
            if der_name in self.der_env:
                return self.der_env[der_name]
            if name in self.aliases:
                target, sign = self.aliases[name]
                t_der = f"der({target})"
                if t_der in self.der_env:
                    val = self.der_env[t_der]
                    return -val if sign < 0 else val
            raise KeyError(f"Unresolved derivative: {der_name}")
        if tag == "TimedVariable":
            if self.timed_lookup is None:
                raise ValueError("TimedVariable referenced without timed_lookup")
            ident = elem.find(_tag(EXP_NS, "Identifier"))
            instant = elem.find(_tag(EXP_NS, "Instant"))
            var_name = _qualified_name(ident)
            tp_index = int(elem.attrib["timePointIndex"])
            return self.timed_lookup(var_name, tp_index, instant[0] if (instant is not None and len(instant) > 0) else None)
        if tag == "Array":
            return [self.eval(child, env) for child in elem]

        # Unary operations
        if tag == "Neg":
            return -self.eval(elem[0], env)
        if tag == "NoEvent":
            return self.eval(elem[0], env)
        if tag == "Not":
            return 1.0 - self.eval(elem[0], env)
        if tag == "Abs":
            return ca.fabs(self.eval(elem[0], env))
        if tag == "Sign":
            return ca.sign(self.eval(elem[0], env))
        if tag == "Sin":
            return ca.sin(self.eval(elem[0], env))
        if tag == "Cos":
            return ca.cos(self.eval(elem[0], env))
        if tag == "Tan":
            return ca.tan(self.eval(elem[0], env))
        if tag == "Asin":
            return ca.asin(self.eval(elem[0], env))
        if tag == "Acos":
            return ca.acos(self.eval(elem[0], env))
        if tag == "Atan":
            return ca.atan(self.eval(elem[0], env))
        if tag == "Sinh":
            return ca.sinh(self.eval(elem[0], env))
        if tag == "Cosh":
            return ca.cosh(self.eval(elem[0], env))
        if tag == "Tanh":
            return ca.tanh(self.eval(elem[0], env))
        if tag == "Exp":
            return ca.exp(self.eval(elem[0], env))
        if tag == "Log":
            return ca.log(self.eval(elem[0], env))
        if tag == "Log10":
            return ca.log10(self.eval(elem[0], env))
        if tag == "Sqrt":
            return ca.sqrt(self.eval(elem[0], env))

        # Binary operations
        if tag == "Add":
            return self.eval(elem[0], env) + self.eval(elem[1], env)
        if tag == "Sub":
            return self.eval(elem[0], env) - self.eval(elem[1], env)
        if tag == "Mul":
            return self.eval(elem[0], env) * self.eval(elem[1], env)
        if tag == "Div":
            return self.eval(elem[0], env) / self.eval(elem[1], env)
        if tag == "Pow":
            return self.eval(elem[0], env) ** self.eval(elem[1], env)
        if tag == "Min":
            return ca.fmin(self.eval(elem[0], env), self.eval(elem[1], env))
        if tag == "Max":
            return ca.fmax(self.eval(elem[0], env), self.eval(elem[1], env))
        if tag == "Atan2":
            return ca.atan2(self.eval(elem[0], env), self.eval(elem[1], env))
        if tag == "LogLt":
            return self.eval(elem[0], env) < self.eval(elem[1], env)
        if tag == "LogLeq":
            return self.eval(elem[0], env) <= self.eval(elem[1], env)
        if tag == "LogGt":
            return self.eval(elem[0], env) > self.eval(elem[1], env)
        if tag == "LogGeq":
            return self.eval(elem[0], env) >= self.eval(elem[1], env)
        if tag == "LogEq":
            return self.eval(elem[0], env) == self.eval(elem[1], env)
        if tag == "LogNeq":
            return self.eval(elem[0], env) != self.eval(elem[1], env)
        if tag == "And":
            return ca.logic_and(self.eval(elem[0], env), self.eval(elem[1], env))
        if tag == "Or":
            return ca.logic_or(self.eval(elem[0], env), self.eval(elem[1], env))

        # Conditional expression (fun:If)
        if tag == "If":
            cond = self.eval(elem.find(_tag(FUN_NS, "Condition"))[0], env)
            then_val = self.eval(elem.find(_tag(FUN_NS, "Statements"))[0], env)
            else_el = elem.find(_tag(FUN_NS, "Else"))
            else_val = self.eval(else_el[0], env) if else_el is not None else 0.0
            for elif_el in reversed(elem.findall(_tag(FUN_NS, "ElseIf"))):
                ec = self.eval(elif_el.find(_tag(FUN_NS, "Condition"))[0], env)
                et = self.eval(elif_el.find(_tag(FUN_NS, "Statements"))[0], env)
                else_val = ca.if_else(ec, et, else_val)
            return ca.if_else(cond, then_val, else_val)

        if tag == "FunctionCall":
            outputs = self.eval_function_call(elem, env)
            if len(outputs) == 1:
                return outputs[0]
            return outputs

        raise NotImplementedError(f"Unsupported FMUX expression element: {elem.tag}")

    def eval_function_call(self, call_elem: ET.Element, env: dict[str, Any]) -> list[Any]:
        fn_name = _qualified_name(call_elem.find(_tag(EXP_NS, "Name")))
        if fn_name not in self.problem.functions:
            raise KeyError(f"Function {fn_name} not declared in FunctionsList")
        fn = self.problem.functions[fn_name]
        args_el = call_elem.find(_tag(EXP_NS, "Arguments"))
        arg_vals = [self.eval(a, env) for a in (list(args_el) if args_el is not None else [])]

        # Seed local scope with global constants / bindings from outer env, then inputs/defaults.
        scope: dict[str, Any] = dict(env)
        for inp, val in zip(fn.inputs, arg_vals):
            scope[inp.name] = val
        for inp in fn.inputs[len(arg_vals):]:
            if inp.binding is None:
                raise ValueError(f"Function {fn_name} needs a value for {inp.name}")
            scope[inp.name] = self.eval(inp.binding, scope)
        for var in (*fn.outputs, *fn.protected):
            if var.binding is not None:
                scope[var.name] = self.eval(var.binding, scope)
            else:
                value: Any = 0.0
                for size in reversed(var.size):
                    value = [value] * int(round(float(self.eval(size, scope))))
                scope[var.name] = value

        if fn.algorithm is not None:
            self._exec_statements(list(fn.algorithm), scope)

        return [scope[out.name] for out in fn.outputs]

    def _exec_statements(self, stmts: list[ET.Element], scope: dict[str, Any]) -> bool:
        for stmt in stmts:
            kind = _local(stmt.tag)
            if kind == "Return":
                return True
            if kind == "Assign":
                expr = stmt.find(_tag(FUN_NS, "Expression"))[0]
                self._assign(stmt[0], self.eval(expr, scope), scope)
            elif kind == "FunctionCallStatement":
                call_el = stmt.find(_tag(EXP_NS, "FunctionCall"))
                results = self.eval_function_call(call_el, scope)
                out_args = stmt.findall(_tag(FUN_NS, "OutputArgument"))
                for out_arg, res in zip(out_args, results):
                    if out_arg.find(_tag(FUN_NS, "EmptyOutputArgument")) is None and len(out_arg) > 0:
                        self._assign(out_arg[0], res, scope)
            elif kind == "For":
                idx_el = stmt.find(_tag(FUN_NS, "Index"))
                iter_var = _qualified_name(idx_el.find(_tag(FUN_NS, "IterationVariable")))
                range_el = idx_el.find(_tag(FUN_NS, "IterationSet"))[0]
                start = int(round(float(self.eval(range_el[0], scope))))
                if len(range_el) == 2:
                    step = 1
                    stop = int(round(float(self.eval(range_el[1], scope))))
                else:
                    step = int(round(float(self.eval(range_el[1], scope))))
                    stop = int(round(float(self.eval(range_el[2], scope))))
                body = list(stmt.find(_tag(FUN_NS, "Statements")))
                for i in range(start, stop + (1 if step > 0 else -1), step):
                    scope[iter_var] = i
                    if self._exec_statements(body, scope):
                        return True
            elif kind == "If":
                # The compiler does not accept if-statements for this target yet.
                if stmt.find(_tag(FUN_NS, "ElseIf")) is not None:
                    raise NotImplementedError("elseif in an if-statement of a function")
                if any(_local(part.tag) == "Return" for part in stmt.iter()):
                    raise NotImplementedError("return inside an if-statement of a function")
                cond = self.eval(stmt.find(_tag(FUN_NS, "Condition"))[0], scope)
                then_scope = dict(scope)
                self._exec_statements(list(stmt.find(_tag(FUN_NS, "Statements"))), then_scope)
                else_scope = dict(scope)
                else_el = stmt.find(_tag(FUN_NS, "Else"))
                if else_el is not None:
                    self._exec_statements(list(else_el), else_scope)
                for k in list(scope.keys()):
                    if then_scope.get(k) is not else_scope.get(k):
                        scope[k] = self.ca.if_else(cond, then_scope[k], else_scope[k])
            elif kind == "InitArray":
                continue
            else:
                raise NotImplementedError(f"Unsupported function statement: {stmt.tag}")
        return False


def _number(ca: Any, value: Any) -> float | None:
    """Return ``value`` as a float, or None if it depends on a decision variable."""
    if isinstance(value, (bool, int, float)):
        return float(value)
    if isinstance(value, ca.DM):
        return float(value)
    if isinstance(value, ca.MX) and not ca.symvar(value):
        return float(ca.evalf(value))
    return None


def _flatten(value: Any) -> list[Any]:
    if isinstance(value, (list, tuple)):
        return [item for part in value for item in _flatten(part)]
    return [value]


def _lagrange_basis(nodes: list[float], at: float) -> list[float]:
    """Values at ``at`` of the polynomials that are 1 at one node and 0 at the others."""
    basis = []
    for i, node in enumerate(nodes):
        value = 1.0
        for j, other in enumerate(nodes):
            if j != i:
                value *= (at - other) / (node - other)
        basis.append(value)
    return basis


def solve_collocation(
    problem: FmuxProblem,
    *,
    n_e: int = 20,
    n_cp: int = 3,
    scheme: str = "radau",
    ipopt_options: dict[str, Any] | None = None,
) -> OptimizationResult:
    """
    Solve an ``FmuxProblem`` by direct orthogonal collocation using CasADi 3 and IPOPT.

    ``scheme`` is "radau" or "legendre". The equations and path constraints hold at
    the collocation points, at the start time and at the final time. Inputs are
    polynomials in each element, so their value at the start time follows from the
    collocation points of the first element. A time point inside the interval is
    evaluated on the polynomial of its element.
    """
    ca, np = _import_casadi()

    if scheme not in ("radau", "legendre"):
        raise ValueError(f"Unknown collocation scheme {scheme!r}. Use 'radau' or 'legendre'.")
    if n_e < 1 or n_cp < 1:
        raise ValueError("n_e and n_cp must be at least 1.")

    aliases = problem.canonical_aliases()
    states = problem.states()
    algebraics = problem.algebraics()
    inputs = problem.inputs()
    free_params = problem.free_parameters()
    fixed_params = problem.fixed_parameters()
    state_names = {v.name for v in states}

    # Decision variables of the NLP. A point is a dict from variable name to index.
    w_syms: list[Any] = []
    w0: list[float] = []
    lbw: list[float] = []
    ubw: list[float] = []

    def add_var(name: str, guess: float) -> int:
        w_syms.append(ca.MX.sym(name))
        w0.append(float(guess))
        lbw.append(-math.inf)
        ubw.append(math.inf)
        return len(w_syms) - 1

    def syms(point: dict[str, int]) -> dict[str, Any]:
        return {name: w_syms[i] for name, i in point.items()}

    g_exprs: list[Any] = []
    lbg: list[float] = []
    ubg: list[float] = []

    def add_constraint(expr: Any, lo: float, hi: float) -> None:
        g_exprs.append(expr)
        lbg.append(lo)
        ubg.append(hi)

    # Parameters. The values of dependent ones follow from their binding equations.
    free_index = {vp.name: add_var(vp.name, vp.guess) for vp in free_params}
    param_env: dict[str, Any] = syms(free_index)
    strings = {v.name for v in problem.variables.values() if v.var_type == "String"}
    pending = {
        name: expr
        for name, expr in problem.binding_equations.items()
        if name not in free_index and name not in strings
    }
    for vp in fixed_params:
        if vp.start is not None and vp.name not in pending and vp.name not in strings:
            param_env[vp.name] = vp.start
    for name, interval in (("startTime", problem.start_time), ("finalTime", problem.final_time)):
        if name not in pending:
            param_env.setdefault(name, interval.value)

    param_eval = _Evaluator(ca, problem, aliases, env=param_env, der_env={})
    progressed = True
    while pending and progressed:
        progressed = False
        for name in list(pending):
            try:
                param_env[name] = param_eval.eval(pending[name])
            except KeyError:
                continue
            del pending[name]
            progressed = True

    t0_sym = param_env["startTime"]
    tf_sym = param_env["finalTime"]
    horizon_sym = tf_sym - t0_sym
    horizon_num = _number(ca, horizon_sym)
    if horizon_num is None:
        # A free horizon must remain positive.
        add_constraint(horizon_sym, 1e-6, math.inf)
    elif horizon_num <= 0:
        raise ValueError("finalTime must be greater than startTime.")

    # Bounds. The expression of a bound takes precedence over its number, which is the
    # value at compile time. An alias can have bounds of its own.
    same_variable: dict[str, list[tuple[FmuxVariable, float]]] = {}
    for var in problem.variables.values():
        target, sign = aliases[var.name]
        same_variable.setdefault(target, []).append((var, sign))

    bounds_cache: dict[str, tuple[float, float, list[Any], list[Any]]] = {}

    def bounds_of(name: str) -> tuple[float, float, list[Any], list[Any]]:
        if name not in bounds_cache:
            low, high = -math.inf, math.inf
            sym_low: list[Any] = []
            sym_high: list[Any] = []
            for var, sign in same_variable.get(name, []):
                for attr, number in (("min", var.min), ("max", var.max)):
                    expr = var.attribute_expressions.get(attr)
                    value = param_eval.eval(expr) if expr is not None else number
                    if value is None:
                        continue
                    is_low = (attr == "min") == (sign > 0)
                    value = sign * value
                    known = _number(ca, value)
                    if known is None:
                        (sym_low if is_low else sym_high).append(value)
                    elif is_low:
                        low = max(low, known)
                    else:
                        high = min(high, known)
            bounds_cache[name] = (low, high, sym_low, sym_high)
        return bounds_cache[name]

    def bound(point: dict[str, int]) -> None:
        for name, i in point.items():
            low, high, sym_low, sym_high = bounds_of(name)
            lbw[i], ubw[i] = low, high
            for value in sym_low:
                add_constraint(w_syms[i] - value, 0.0, math.inf)
            for value in sym_high:
                add_constraint(w_syms[i] - value, -math.inf, 0.0)

    def new_point(variables: list[FmuxVariable], label: str) -> dict[str, int]:
        point = {v.name: add_var(f"{v.name}_{label}", v.guess) for v in variables}
        bound(point)
        return point

    bound(free_index)

    # Collocation coefficients on [0, 1].
    tau_roots = [0.0, *[float(t) for t in ca.collocation_points(n_cp, scheme)]]
    C, D, B = ca.collocation_coeff(tau_roots[1:])
    C = np.array(C, dtype=float)  # shape (n_cp + 1, n_cp)
    D = np.array(D, dtype=float).ravel()  # shape (n_cp + 1,)
    B = np.array(B, dtype=float).ravel()  # shape (n_cp,)

    # In a normalized problem the compiler has written der(x) as der(x)/(finalTime - startTime),
    # so derivatives are with respect to a time in [0, 1]. The variable time is not rewritten.
    h_grid = (1.0 / n_e) if problem.normalized else (horizon_sym / n_e)

    # States X[k][r], r = 0 is the start of element k. Algebraics Z and inputs U at
    # the collocation points only.
    X = [[new_point(states, f"{k}_{r}") for r in range(n_cp + 1)] for k in range(n_e)]
    Z = [[new_point(algebraics, f"{k}_{j}") for j in range(1, n_cp + 1)] for k in range(n_e)]
    U = [[new_point(inputs, f"{k}_{j}") for j in range(1, n_cp + 1)] for k in range(n_e)]
    X_end = new_point(states, "end")

    def polynomial_input(k: int, tau: float, label: str) -> dict[str, int]:
        """Inputs at a point of element k that is not a collocation point."""
        point = new_point(inputs, label)
        basis = _lagrange_basis(tau_roots[1:], tau)
        for name, i in point.items():
            value = sum(basis[j] * w_syms[U[k][j][name]] for j in range(n_cp))
            add_constraint(w_syms[i] - value, 0.0, 0.0)
        return point

    def free_derivatives(label: str) -> dict[str, int]:
        return {f"der({v.name})": add_var(f"der({v.name})_{label}", 0.0) for v in states}

    # The start time, and with Legendre points also the final time, are not collocation
    # points. The equations determine the derivatives and algebraics there.
    Z_start = new_point(algebraics, "start")
    U_start = polynomial_input(0, 0.0, "start")
    DX_start = free_derivatives("start")
    if scheme == "radau":
        Z_end, U_end, DX_end = Z[-1][-1], U[-1][-1], None
    else:
        Z_end = new_point(algebraics, "end")
        U_end = polynomial_input(n_e - 1, 1.0, "end")
        DX_end = free_derivatives("end")

    def derivatives(k: int, j: int) -> dict[str, Any]:
        return {
            f"der({v.name})": sum(C[r, j - 1] * w_syms[X[k][r][v.name]] for r in range(n_cp + 1)) / h_grid
            for v in states
        }

    def env_at(*points: dict[str, int], der: dict[str, Any] | None = None) -> dict[str, Any]:
        env = dict(param_env)
        for point in points:
            env.update(syms(point))
        # A variable can be an alias of a derivative.
        env.update(der or {})
        return env

    der_start = syms(DX_start)
    der_end = syms(DX_end) if DX_end is not None else derivatives(n_e - 1, n_cp)
    env_start = env_at(X[0][0], Z_start, U_start, der=der_start)
    env_end = env_at(X_end, Z_end, U_end, der=der_end)

    def time_fraction(tp_index: int, instant_el: ET.Element | None) -> float:
        """Position of a time point in the interval, from 0 to 1."""
        if instant_el is not None:
            instant = param_eval.eval(instant_el)
        elif tp_index in problem.time_points:
            instant = problem.time_points[tp_index]
        else:
            raise ValueError(f"Time point {tp_index} has no value.")
        position = (instant - t0_sym) / horizon_sym
        fraction = _number(ca, position)
        if fraction is None:
            # With a free start or final time, only points that move with the interval,
            # such as finalTime or (startTime + finalTime)/2, stay in the same place.
            symbols = ca.symvar(position)
            at = ca.Function("position", symbols, [position])
            samples = [
                float(at(*[scale * (1.0 + 0.618 * i) for i in range(len(symbols))]))
                for scale in (0.7, 1.9, 5.3)
            ]
            if max(samples) - min(samples) > 1e-9:
                raise NotImplementedError(
                    "A time point must be a fixed fraction of the interval when "
                    "startTime or finalTime is free."
                )
            fraction = samples[0]
        if not -1e-9 <= fraction <= 1.0 + 1e-9:
            raise ValueError("A time point is outside the interval from startTime to finalTime.")
        return min(1.0, max(0.0, fraction))

    def timed_lookup(var_name: str, tp_index: int, instant_el: ET.Element | None) -> Any:
        target, sign = aliases.get(var_name, (var_name, 1.0))
        fraction = time_fraction(tp_index, instant_el)
        if fraction <= 1e-9:
            value = env_start[target]
        elif fraction >= 1.0 - 1e-9:
            value = env_end[target]
        elif target in param_env:
            value = param_env[target]
        else:
            position = fraction * n_e
            k = max(0, min(n_e - 1, math.ceil(position - 1e-9) - 1))
            if target in state_names:
                basis = _lagrange_basis(tau_roots, position - k)
                points = X[k]
            elif target in Z_start or target in U_start:
                basis = _lagrange_basis(tau_roots[1:], position - k)
                points = Z[k] if target in Z_start else U[k]
            else:
                raise NotImplementedError(f"{var_name} at a time point inside the interval.")
            value = sum(b * w_syms[point[target]] for b, point in zip(basis, points))
        return -value if sign < 0 else value

    def add_equation(eq_el: ET.Element, ev: _Evaluator) -> None:
        if _local(eq_el.tag) != "FunctionCallEquation":
            add_constraint(ev.eval(eq_el), 0.0, 0.0)
            return
        results = ev.eval_function_call(eq_el.find(_tag(EXP_NS, "FunctionCall")), ev.env)
        for out_arg, res in zip(eq_el.findall(_tag(EQU_NS, "OutputArgument")), results):
            if out_arg.find(_tag(EQU_NS, "EmptyOutputArgument")) is None and len(out_arg) > 0:
                lhs, rhs = _flatten(ev.eval(out_arg[0])), _flatten(res)
                if len(lhs) != len(rhs):
                    raise ValueError("The result of a function has another size than its left-hand side.")
                for left, right in zip(lhs, rhs):
                    add_constraint(left - right, 0.0, 0.0)

    def add_inequality(c: FmuxConstraint, ev: _Evaluator) -> None:
        lo, hi = {"eq": (0.0, 0.0), "leq": (-math.inf, 0.0), "geq": (0.0, math.inf)}[c.kind]
        add_constraint(ev.eval(c.lhs) - ev.eval(c.rhs), lo, hi)

    def impose(env: dict[str, Any], der: dict[str, Any], time: Any) -> _Evaluator:
        """Add the equations and path constraints at one point."""
        ev = _Evaluator(ca, problem, aliases, env=env, der_env=der, time_sym=time, timed_lookup=timed_lookup)
        for eq in problem.dynamic_equations:
            add_equation(eq, ev)
        for c in problem.path_constraints:
            add_inequality(c, ev)
        return ev

    ev_start = impose(env_start, der_start, t0_sym)
    for eq in problem.initial_equations:
        add_equation(eq, ev_start)

    lagrange_cost: Any = 0.0
    for k in range(n_e):
        for j in range(1, n_cp + 1):
            der = derivatives(k, j)
            env = env_at(X[k][j], Z[k][j - 1], U[k][j - 1], der=der)
            ev = impose(env, der, t0_sym + (k + tau_roots[j]) / n_e * horizon_sym)
            if problem.objective_integrand is not None:
                weight = horizon_sym / n_e * B[j - 1]
                lagrange_cost = lagrange_cost + weight * ev.eval(problem.objective_integrand)

        # The states are continuous.
        next_x = X[k + 1][0] if k + 1 < n_e else X_end
        for v in states:
            at_end = sum(D[r] * w_syms[X[k][r][v.name]] for r in range(n_cp + 1))
            add_constraint(w_syms[next_x[v.name]] - at_end, 0.0, 0.0)

    if DX_end is not None:
        impose(env_end, der_end, tf_sym)

    ev_end = _Evaluator(
        ca, problem, aliases, env=env_end, der_env=der_end, time_sym=tf_sym, timed_lookup=timed_lookup
    )
    mayer_cost: Any = ev_end.eval(problem.objective) if problem.objective is not None else 0.0
    for c in problem.point_constraints:
        add_inequality(c, ev_end)

    w_vec = ca.vertcat(*w_syms) if w_syms else ca.MX.sym("_dummy", 0)
    g_vec = ca.vertcat(*g_exprs) if g_exprs else ca.MX.zeros(0, 1)

    opts: dict[str, Any] = {
        "print_time": False,
        "ipopt.print_level": 0,
        "ipopt.sb": "yes",
        "ipopt.tol": 1e-8,
    }
    if ipopt_options:
        for key, val in ipopt_options.items():
            opts[key if key.startswith("ipopt.") else f"ipopt.{key}"] = val

    solver = ca.nlpsol("nlp", "ipopt", {"x": w_vec, "f": mayer_cost + lagrange_cost, "g": g_vec}, opts)
    sol = solver(x0=w0, lbx=lbw, ubx=ubw, lbg=lbg, ubg=ubg)
    stats = solver.stats()
    w_opt = np.array(sol["x"]).ravel()

    # Parameters, including those that depend on free ones.
    param_out: dict[str, float] = {name: float(w_opt[i]) for name, i in free_index.items()}
    for name, val in param_env.items():
        if name in param_out or isinstance(val, (list, tuple)):
            continue
        known = _number(ca, val)
        if known is None:
            known = float(ca.Function("parameter", [w_vec], [val])(w_opt))
        param_out[name] = known

    t0_val, tf_val = param_out["startTime"], param_out["finalTime"]
    horizon = tf_val - t0_val

    # Trajectories: the start time, every collocation point, and the final time.
    fractions = [0.0, *[(k + tau_roots[j]) / n_e for k in range(n_e) for j in range(1, n_cp + 1)]]
    if DX_end is not None:
        fractions.append(1.0)
    time_arr = np.array([t0_val + fraction * horizon for fraction in fractions], dtype=float)

    def trajectory(name: str, start: dict[str, int], inner: list[dict[str, int]], end: dict[str, int]) -> Any:
        points = [start, *inner, *([end] if DX_end is not None else [])]
        return np.array([w_opt[point[name]] for point in points], dtype=float)

    trajectories: dict[str, Any] = {}
    for v in states:
        inner = [X[k][j] for k in range(n_e) for j in range(1, n_cp + 1)]
        trajectories[v.name] = trajectory(v.name, X[0][0], inner, X_end)
        # With respect to time, also in a normalized problem.
        der_name = f"der({v.name})"
        scale = horizon if problem.normalized else 1.0
        values = [w_opt[DX_start[der_name]] / scale]
        for k in range(n_e):
            nodes = np.array([w_opt[X[k][r][v.name]] for r in range(n_cp + 1)])
            values.extend(nodes @ C[:, j] * n_e / horizon for j in range(n_cp))
        if DX_end is not None:
            values.append(w_opt[DX_end[der_name]] / scale)
        trajectories[der_name] = np.array(values, dtype=float)
    for variables, start, blocks, end in ((algebraics, Z_start, Z, Z_end), (inputs, U_start, U, U_end)):
        inner = [point for block in blocks for point in block]
        for v in variables:
            trajectories[v.name] = trajectory(v.name, start, inner, end)

    for name, (target, sign) in aliases.items():
        if name not in trajectories and target in trajectories:
            trajectories[name] = sign * trajectories[target]
        elif name not in param_out and target in param_out:
            param_out[name] = sign * param_out[target]

    return OptimizationResult(
        success=bool(stats.get("success", False)),
        status=str(stats.get("return_status", "unknown")),
        objective=float(sol["f"]),
        time=time_arr,
        trajectories=trajectories,
        parameters=param_out,
    )

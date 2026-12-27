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

    def free_parameters(self) -> list[FmuxVariable]:
        return [
            v
            for v in self.variables.values()
            if v.alias == "noAlias"
            and v.variability == "parameter"
            and v.free
            and v.var_type == "Real"
        ]

    def fixed_parameters(self) -> list[FmuxVariable]:
        return [
            v
            for v in self.variables.values()
            if v.alias == "noAlias"
            and v.variability in ("parameter", "constant")
            and not v.free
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
                    out.append(
                        FmuxFunctionVar(
                            name=_qualified_name(n_el),
                            var_type=fv.attrib.get("type", "Real"),
                            kind=kind,
                            binding=binding,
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
                indices = [
                    int(round(float(self.eval(idx[0], env))))
                    for idx in subs_el.findall(_tag(EXP_NS, "IndexExpression"))
                ]
                if name in env and isinstance(env[name], (list, tuple)):
                    val = env[name]
                    for idx in indices:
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
        for var in (*fn.outputs, *fn.protected):
            if var.binding is not None:
                scope[var.name] = self.eval(var.binding, scope)
            else:
                scope[var.name] = 0.0

        if fn.algorithm is not None:
            self._exec_statements(list(fn.algorithm), scope)

        return [scope[out.name] for out in fn.outputs]

    def _exec_statements(self, stmts: list[ET.Element], scope: dict[str, Any]) -> bool:
        for stmt in stmts:
            kind = _local(stmt.tag)
            if kind == "Return":
                return True
            if kind == "Assign":
                lhs = _qualified_name(stmt[0])
                expr = stmt.find(_tag(FUN_NS, "Expression"))[0]
                scope[lhs] = self.eval(expr, scope)
            elif kind == "FunctionCallStatement":
                call_el = stmt.find(_tag(EXP_NS, "FunctionCall"))
                results = self.eval_function_call(call_el, scope)
                out_args = stmt.findall(_tag(FUN_NS, "OutputArgument"))
                for out_arg, res in zip(out_args, results):
                    if out_arg.find(_tag(FUN_NS, "EmptyOutputArgument")) is None and len(out_arg) > 0:
                        scope[_qualified_name(out_arg[0])] = res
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


def solve_collocation(
    problem: FmuxProblem,
    *,
    n_e: int = 20,
    n_cp: int = 3,
    scheme: str = "radau",
    ipopt_options: dict[str, Any] | None = None,
) -> OptimizationResult:
    """Solve an ``FmuxProblem`` by direct orthogonal collocation using CasADi 3 and IPOPT."""
    ca, np = _import_casadi()

    aliases = problem.canonical_aliases()
    states = problem.states()
    algebraics = problem.algebraics()
    inputs = problem.inputs()
    free_params = problem.free_parameters()
    fixed_params = problem.fixed_parameters()

    # Build symbolic NLP decision vector and resolve fixed parameters.
    w_syms: list[Any] = []
    w0: list[float] = []
    lbw: list[float] = []
    ubw: list[float] = []

    def add_var(name: str, guess: float, lo: float | None, hi: float | None) -> Any:
        sym = ca.MX.sym(name)
        w_syms.append(sym)
        w0.append(float(guess))
        lbw.append(-math.inf if lo is None else float(lo))
        ubw.append(math.inf if hi is None else float(hi))
        return sym

    param_env: dict[str, Any] = {}
    free_param_syms: dict[str, Any] = {}
    for vp in free_params:
        sym = add_var(vp.name, vp.guess, vp.min, vp.max)
        param_env[vp.name] = sym
        free_param_syms[vp.name] = sym

    # Seed independent fixed parameters from start values, then evaluate binding equations.
    for vp in fixed_params:
        if vp.start is not None:
            param_env[vp.name] = vp.start
        elif vp.name == "startTime":
            param_env[vp.name] = problem.start_time.value
        elif vp.name == "finalTime":
            param_env[vp.name] = problem.final_time.value

    pending = {
        name: expr
        for name, expr in problem.binding_equations.items()
        if name not in free_param_syms
    }
    param_eval = _Evaluator(ca, problem, aliases, env=param_env, der_env={})
    for _ in range(len(pending) + 1):
        if not pending:
            break
        progressed = False
        for name in list(pending.keys()):
            try:
                param_env[name] = param_eval.eval(pending[name])
                del pending[name]
                progressed = True
            except KeyError:
                continue
        if not progressed:
            break

    # Horizon bounds (symbolic when startTime or finalTime is free).
    t0_sym = param_env.get("startTime", problem.start_time.value)
    tf_sym = param_env.get("finalTime", problem.final_time.value)
    horizon_sym = tf_sym - t0_sym

    # Collocation coefficients on [0, 1]
    tau_roots = [0.0, *list(ca.collocation_points(n_cp, scheme))]
    C, D, B = ca.collocation_coeff(tau_roots[1:])
    C = np.array(C, dtype=float)  # shape (n_cp + 1, n_cp)
    D = np.array(D, dtype=float).ravel()  # shape (n_cp + 1,)
    B = np.array(B, dtype=float).ravel()  # shape (n_cp,)

    # Grid element width: [0, 1] when equations are normalized, else [t0, tf].
    h_grid = (1.0 / n_e) if problem.normalized else (horizon_sym / n_e)
    quad_scale = horizon_sym / n_e if problem.normalized else h_grid

    # Allocate state trajectories X[k][r][name] for k in 0..n_e-1, r in 0..n_cp, plus terminal X_end[name].
    X: list[list[dict[str, Any]]] = []
    Z: list[list[dict[str, Any]]] = []  # algebraics at collocation points j=1..n_cp
    U: list[list[dict[str, Any]]] = []  # inputs at collocation points j=1..n_cp

    for k in range(n_e):
        elem_x: list[dict[str, Any]] = []
        for r in range(n_cp + 1):
            if k > 0 and r == 0:
                # Continuity link created below; allocate mesh state here for k=0 only or every k.
                pass
            pt_x: dict[str, Any] = {}
            for vs in states:
                pt_x[vs.name] = add_var(f"{vs.name}_{k}_{r}", vs.guess, vs.min, vs.max)
            elem_x.append(pt_x)
        X.append(elem_x)

        elem_z: list[dict[str, Any]] = []
        elem_u: list[dict[str, Any]] = []
        for j in range(1, n_cp + 1):
            pt_z = {va.name: add_var(f"{va.name}_{k}_{j}", va.guess, va.min, va.max) for va in algebraics}
            pt_u = {vu.name: add_var(f"{vu.name}_{k}_{j}", vu.guess, vu.min, vu.max) for vu in inputs}
            elem_z.append(pt_z)
            elem_u.append(pt_u)
        Z.append(elem_z)
        U.append(elem_u)

    X_end: dict[str, Any] = {
        vs.name: add_var(f"{vs.name}_end", vs.guess, vs.min, vs.max) for vs in states
    }

    g_exprs: list[Any] = []
    lbg: list[float] = []
    ubg: list[float] = []

    def add_constraint(expr: Any, lo: float, hi: float) -> None:
        g_exprs.append(expr)
        lbg.append(lo)
        ubg.append(hi)

    def _eval_equation(eq_el: ET.Element, ev: _Evaluator) -> None:
        if _local(eq_el.tag) == "FunctionCallEquation":
            call_el = eq_el.find(_tag(EXP_NS, "FunctionCall"))
            results = ev.eval_function_call(call_el, ev.env)
            out_args = eq_el.findall(_tag(EQU_NS, "OutputArgument"))
            for out_arg, res in zip(out_args, results):
                if out_arg.find(_tag(EQU_NS, "EmptyOutputArgument")) is None and len(out_arg) > 0:
                    lhs = ev.eval(out_arg[0])
                    add_constraint(lhs - res, 0.0, 0.0)
        else:
            add_constraint(ev.eval(eq_el), 0.0, 0.0)

    def _apply_symbolic_bounds(point_env: dict[str, Any], vars_at_point: list[FmuxVariable]) -> None:
        ev = _Evaluator(ca, problem, aliases, env=point_env, der_env={})
        for var in vars_at_point:
            if not var.attribute_expressions:
                continue
            sym = point_env[var.name]
            if "max" in var.attribute_expressions:
                add_constraint(sym - ev.eval(var.attribute_expressions["max"]), -math.inf, 0.0)
            if "min" in var.attribute_expressions:
                add_constraint(sym - ev.eval(var.attribute_expressions["min"]), 0.0, math.inf)

    # Timed variable lookup for Mayer objective and point constraints.
    def _env_at_start() -> dict[str, Any]:
        env = dict(param_env)
        env.update(X[0][0])
        env.update(Z[0][0])
        env.update(U[0][0])
        return env

    def _env_at_end() -> dict[str, Any]:
        env = dict(param_env)
        env.update(X_end)
        env.update(Z[-1][-1])
        env.update(U[-1][-1])
        return env

    def _timed_lookup(var_name: str, tp_index: int, instant_el: ET.Element | None) -> Any:
        target, sign = aliases.get(var_name, (var_name, 1.0))
        chosen_env: dict[str, Any] | None = None
        if instant_el is not None and _local(instant_el.tag) == "Identifier":
            inst_name = _qualified_name(instant_el)
            if inst_name == "finalTime":
                chosen_env = _env_at_end()
            elif inst_name == "startTime":
                chosen_env = _env_at_start()

        if chosen_env is None:
            t_val = problem.time_points.get(tp_index)
            t0_ref = 0.0 if problem.normalized else problem.start_time.value
            tf_ref = 1.0 if problem.normalized else problem.final_time.value
            if t_val is not None and abs(t_val - tf_ref) <= 1e-9:
                chosen_env = _env_at_end()
            elif t_val is not None and abs(t_val - t0_ref) <= 1e-9:
                chosen_env = _env_at_start()
            elif t_val is not None and tf_ref > t0_ref:
                frac = max(0.0, min(1.0, (t_val - t0_ref) / (tf_ref - t0_ref)))
                k = min(n_e - 1, int(round(frac * n_e)))
                if k >= n_e or abs(frac - 1.0) <= 1e-9:
                    chosen_env = _env_at_end()
                else:
                    chosen_env = dict(param_env)
                    chosen_env.update(X[k][0])
                    chosen_env.update(Z[k][0])
                    chosen_env.update(U[k][0])
            else:
                chosen_env = _env_at_end()

        val = chosen_env[target]
        return -val if sign < 0 else val

    # Initial equations at k=0, r=0.
    init_env = _env_at_start()
    init_der: dict[str, Any] = {}
    for vs in states:
        init_der[f"der({vs.name})"] = sum(C[r, 0] * X[0][r][vs.name] for r in range(n_cp + 1)) / h_grid
    init_eval = _Evaluator(
        ca, problem, aliases, env=init_env, der_env=init_der, time_sym=t0_sym, timed_lookup=_timed_lookup
    )
    for eq in problem.initial_equations:
        _eval_equation(eq, init_eval)

    # Collocation dynamics, continuity, path constraints, and Lagrange objective.
    lagrange_cost: Any = 0.0
    for k in range(n_e):
        for j in range(1, n_cp + 1):
            tau_k = (k + tau_roots[j]) / n_e
            t_kj = tau_k if problem.normalized else (t0_sym + tau_k * horizon_sym)

            pt_env = dict(param_env)
            pt_env.update(X[k][j])
            pt_env.update(Z[k][j - 1])
            pt_env.update(U[k][j - 1])

            der_env = {
                f"der({vs.name})": sum(C[r, j - 1] * X[k][r][vs.name] for r in range(n_cp + 1)) / h_grid
                for vs in states
            }
            ev = _Evaluator(
                ca, problem, aliases, env=pt_env, der_env=der_env, time_sym=t_kj, timed_lookup=_timed_lookup
            )

            for eq in problem.dynamic_equations:
                _eval_equation(eq, ev)

            for c in problem.path_constraints:
                diff = ev.eval(c.lhs) - ev.eval(c.rhs)
                if c.kind == "eq":
                    add_constraint(diff, 0.0, 0.0)
                elif c.kind == "leq":
                    add_constraint(diff, -math.inf, 0.0)
                elif c.kind == "geq":
                    add_constraint(diff, 0.0, math.inf)

            _apply_symbolic_bounds(pt_env, [*states, *algebraics, *inputs])

            if problem.objective_integrand is not None:
                lagrange_cost = lagrange_cost + quad_scale * B[j - 1] * ev.eval(problem.objective_integrand)

        # Element-end continuity
        next_x = X[k + 1][0] if k + 1 < n_e else X_end
        for vs in states:
            x_end_k = sum(D[r] * X[k][r][vs.name] for r in range(n_cp + 1))
            add_constraint(next_x[vs.name] - x_end_k, 0.0, 0.0)

    # Symbolic bounds on terminal states and free parameters.
    _apply_symbolic_bounds(_env_at_end(), states)
    _apply_symbolic_bounds(param_env, free_params)

    # A free horizon must remain strictly positive (finalTime > startTime).
    if "startTime" in free_param_syms or "finalTime" in free_param_syms:
        add_constraint(horizon_sym, 1e-6, math.inf)

    # Mayer objective and point constraints.
    end_eval = _Evaluator(
        ca, problem, aliases, env=_env_at_end(), der_env={}, time_sym=tf_sym, timed_lookup=_timed_lookup
    )
    mayer_cost: Any = end_eval.eval(problem.objective) if problem.objective is not None else 0.0

    for c in problem.point_constraints:
        diff = end_eval.eval(c.lhs) - end_eval.eval(c.rhs)
        if c.kind == "eq":
            add_constraint(diff, 0.0, 0.0)
        elif c.kind == "leq":
            add_constraint(diff, -math.inf, 0.0)
        elif c.kind == "geq":
            add_constraint(diff, 0.0, math.inf)

    total_cost = mayer_cost + lagrange_cost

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

    solver = ca.nlpsol("nlp", "ipopt", {"x": w_vec, "f": total_cost, "g": g_vec}, opts)
    sol = solver(x0=w0, lbx=lbw, ubx=ubw, lbg=lbg, ubg=ubg)
    stats = solver.stats()
    status = str(stats.get("return_status", "unknown"))
    success = bool(stats.get("success", False))

    w_opt = np.array(sol["x"]).ravel()
    idx_map = {sym.name(): float(w_opt[i]) for i, sym in enumerate(w_syms)}

    # Extract parameter values
    param_out: dict[str, float] = {}
    for vp in free_params:
        param_out[vp.name] = idx_map[vp.name]
    for name, val in param_env.items():
        if name not in param_out and isinstance(val, (int, float)):
            param_out[name] = float(val)

    t0_val = param_out.get("startTime", problem.start_time.value)
    tf_val = param_out.get("finalTime", problem.final_time.value)

    # Collect collocation mesh times and trajectories (start + every collocation point).
    times: list[float] = [t0_val]
    for k in range(n_e):
        for j in range(1, n_cp + 1):
            tau_k = (k + tau_roots[j]) / n_e
            times.append(t0_val + tau_k * (tf_val - t0_val))
    time_arr = np.array(times, dtype=float)

    trajectories: dict[str, Any] = {}
    for vs in states:
        vals = [idx_map[f"{vs.name}_0_0"]]
        for k in range(n_e):
            for j in range(1, n_cp + 1):
                vals.append(idx_map[f"{vs.name}_{k}_{j}"])
        trajectories[vs.name] = np.array(vals, dtype=float)

    for v in (*algebraics, *inputs):
        vals = [idx_map[f"{v.name}_0_1"]]
        for k in range(n_e):
            for j in range(1, n_cp + 1):
                vals.append(idx_map[f"{v.name}_{k}_{j}"])
        trajectories[v.name] = np.array(vals, dtype=float)

    # Populate alias trajectories
    for name, (target, sign) in aliases.items():
        if name not in trajectories and target in trajectories:
            trajectories[name] = sign * trajectories[target]
        elif name not in param_out and target in param_out:
            param_out[name] = sign * param_out[target]

    return OptimizationResult(
        success=success,
        status=status,
        objective=float(sol["f"]),
        time=time_arr,
        trajectories=trajectories,
        parameters=param_out,
    )

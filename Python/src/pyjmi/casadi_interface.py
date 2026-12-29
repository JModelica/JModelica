# -*- coding: utf-8 -*-

#    Copyright (C) 2014 Modelon AB
#
#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation, version 3 of the License.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.
#
#    You should have received a copy of the GNU General Public License
#    along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""
Pure-Python CasADi 3 interface for Modelica and Optimica models.

Replaces the legacy CasADi 2 / JCC ``modelicacasadi_wrapper`` bridge by
compiling models to FMUX via :func:`pymodelica.compile_fmux`, loading the XML
with :mod:`pyjmi.optimization.fmux_casadi`, and exposing the symbolic CasADi 3
``Model`` and ``OptimizationProblem`` API.
"""

from __future__ import annotations

import copy
import os
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from pyjmi.optimization.fmux_casadi import (
    EXP_NS,
    EQU_NS,
    FmuxProblem,
    FmuxVariable,
    OptimizationResult,
    _Evaluator,
    _flatten,
    _local,
    _qualified_name,
    _tag,
    load_fmux,
    solve_collocation,
)

modelicacasadi_present = True


def _import_casadi():
    try:
        import casadi
    except ImportError as exc:
        raise ImportError(
            "pyjmi.casadi_interface requires CasADi 3 (`pip install casadi`)."
        ) from exc
    return casadi


# Attributes of a variable, and the fields of FmuxVariable that hold them.
_ATTRIBUTE_FIELDS = (
    ("min", "min"),
    ("max", "max"),
    ("start", "start"),
    ("initialGuess", "initial_guess"),
    ("nominal", "nominal"),
)


def _to_float(val: Any) -> float:
    if isinstance(val, bool):
        return float(val)
    if isinstance(val, (int, float)):
        return float(val)
    return float(val)


def _casadi_substitute(ca: Any, expr: Any, src: list[Any], dst: list[Any]) -> Any:
    if not src:
        return expr
    src_vec = ca.vertcat(*src)
    dst_vec = ca.vertcat(*[ca.MX(v) if not isinstance(v, ca.MX) else v for v in dst])
    return ca.substitute(expr, src_vec, dst_vec)


class Equation:
    """Symbolic equation ``lhs = rhs`` (residual ``lhs - rhs = 0``)."""

    def __init__(self, lhs: Any, rhs: Any) -> None:
        self._lhs = lhs
        self._rhs = rhs

    def getLhs(self) -> Any:
        return self._lhs

    def getRhs(self) -> Any:
        return self._rhs

    def setLhs(self, lhs: Any) -> None:
        self._lhs = lhs

    def setRhs(self, rhs: Any) -> None:
        self._rhs = rhs

    def getResidual(self) -> Any:
        return self._lhs - self._rhs


class Constraint:
    """Symbolic constraint (equality or inequality)."""

    EQ = "eq"
    LEQ = "leq"
    GEQ = "geq"

    def __init__(self, lhs: Any, rhs: Any, kind: str = EQ) -> None:
        self._lhs = lhs
        self._rhs = rhs
        self._kind = kind

    def getLhs(self) -> Any:
        return self._lhs

    def getRhs(self) -> Any:
        return self._rhs

    def setLhs(self, lhs: Any) -> None:
        self._lhs = lhs

    def setRhs(self, rhs: Any) -> None:
        self._rhs = rhs

    def getType(self) -> str:
        return self._kind

    def getResidual(self) -> Any:
        return self._lhs - self._rhs


class Variable:
    """Symbolic model variable mirroring the legacy ModelicaCasADi Variable API."""

    # Causality constants
    INPUT = "input"
    OUTPUT = "output"
    INTERNAL = "internal"

    # Variability constants
    CONTINUOUS = "continuous"
    DISCRETE = "discrete"
    PARAMETER = "parameter"
    CONSTANT = "constant"

    # Data type constants
    REAL = "Real"
    INTEGER = "Integer"
    BOOLEAN = "Boolean"
    STRING = "String"

    def __init__(
        self,
        model: "Model",
        var: Any,
        causality: str = INTERNAL,
        variability: str = CONTINUOUS,
        *,
        name: str | None = None,
        var_type: str = REAL,
        alias: bool = False,
        negated: bool = False,
        model_variable: "Variable | None" = None,
        attributes: dict[str, Any] | None = None,
    ) -> None:
        self._model = model
        self._var = var
        if name is not None:
            self._name = name
        elif hasattr(var, "is_symbolic") and var.is_symbolic():
            self._name = var.name()
        else:
            self._name = str(var)
        self._causality = causality
        self._variability = variability
        self._var_type = var_type
        self._is_alias = alias
        self._is_negated = negated
        self._model_variable = model_variable
        self._eliminated = False
        self._my_diff_var: Variable | None = None
        self._my_der_var: Variable | None = None
        self._attributes: dict[str, Any] = dict(attributes or {})

    def getName(self) -> str:
        return self._name

    def getVar(self) -> Any:
        return self._var

    def getCausality(self) -> str:
        return self._causality

    def getVariability(self) -> str:
        return self._variability

    def getType(self) -> str:
        return self._var_type

    def isAlias(self) -> bool:
        return self._is_alias

    def isNegated(self) -> bool:
        return self._is_negated

    def getModelVariable(self) -> "Variable":
        return self._model_variable if self._model_variable is not None else self

    def wasEliminated(self) -> bool:
        return self._eliminated

    def setEliminated(self, eliminated: bool = True) -> None:
        self._eliminated = bool(eliminated)

    def isDerivative(self) -> bool:
        return isinstance(self, DerivativeVariable)

    def getMyDifferentiatedVariable(self) -> "Variable | None":
        return self._my_diff_var

    def getMyDerivativeVariable(self) -> "Variable | None":
        return self._my_der_var

    def getAttribute(self, name: str) -> Any:
        return self._attributes.get(name)

    def setAttribute(self, name: str, value: Any) -> None:
        self._attributes[name] = value

    def hasAttributeSet(self, name: str) -> bool:
        return name in self._attributes and self._attributes[name] is not None

    def getStart(self) -> Any:
        return self.getAttribute("start")

    def getMin(self) -> Any:
        return self.getAttribute("min")

    def getMax(self) -> Any:
        return self.getAttribute("max")

    def getNominal(self) -> Any:
        return self.getAttribute("nominal")

    def getFree(self) -> Any:
        return self.getAttribute("free")

    def getInitialGuess(self) -> Any:
        return self.getAttribute("initialGuess")

    def getBindingExpression(self) -> Any:
        return self.getAttribute("bindingExpression")

    def getEvaluatedBindingExpression(self) -> Any:
        return self.getAttribute("evaluatedBindingExpression")

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}({self._name!r})"


class RealVariable(Variable):
    def __init__(
        self,
        model: "Model",
        var: Any,
        causality: str = Variable.INTERNAL,
        variability: str = Variable.CONTINUOUS,
        **kwargs: Any,
    ) -> None:
        super().__init__(model, var, causality, variability, var_type=Variable.REAL, **kwargs)


class DerivativeVariable(RealVariable):
    def __init__(
        self,
        model: "Model",
        var: Any,
        my_differentiated_variable: Variable,
        **kwargs: Any,
    ) -> None:
        super().__init__(model, var, Variable.INTERNAL, Variable.CONTINUOUS, **kwargs)
        self._my_diff_var = my_differentiated_variable
        my_differentiated_variable._my_der_var = self


class IntegerVariable(Variable):
    def __init__(
        self,
        model: "Model",
        var: Any,
        causality: str = Variable.INTERNAL,
        variability: str = Variable.DISCRETE,
        **kwargs: Any,
    ) -> None:
        super().__init__(model, var, causality, variability, var_type=Variable.INTEGER, **kwargs)


class BooleanVariable(Variable):
    def __init__(
        self,
        model: "Model",
        var: Any,
        causality: str = Variable.INTERNAL,
        variability: str = Variable.DISCRETE,
        **kwargs: Any,
    ) -> None:
        super().__init__(model, var, causality, variability, var_type=Variable.BOOLEAN, **kwargs)


class TimedVariable(RealVariable):
    def __init__(
        self,
        model: "Model",
        var: Any,
        base_variable: Variable,
        time_point: Any,
        **kwargs: Any,
    ) -> None:
        super().__init__(model, var, Variable.INTERNAL, Variable.CONTINUOUS, **kwargs)
        self._base_variable = base_variable
        self._time_point = time_point

    def getBaseVariable(self) -> Variable:
        return self._base_variable

    def getTimePoint(self) -> Any:
        return self._time_point


class Model:
    """
    Pure-Python CasADi 3 representation of a Modelica DAE model.
    """

    # Variable kind constants matching ModelicaCasADi::Model::VariableKind
    REAL_ALGEBRAIC = "REAL_ALGEBRAIC"
    REAL_DISCRETE = "REAL_DISCRETE"
    REAL_INPUT = "REAL_INPUT"
    REAL_CONSTANT = "REAL_CONSTANT"
    REAL_PARAMETER_INDEPENDENT = "REAL_PARAMETER_INDEPENDENT"
    REAL_PARAMETER_DEPENDENT = "REAL_PARAMETER_DEPENDENT"
    DIFFERENTIATED = "DIFFERENTIATED"
    DERIVATIVE = "DERIVATIVE"
    INTEGER_CONSTANT = "INTEGER_CONSTANT"
    INTEGER_PARAMETER_INDEPENDENT = "INTEGER_PARAMETER_INDEPENDENT"
    INTEGER_PARAMETER_DEPENDENT = "INTEGER_PARAMETER_DEPENDENT"
    INTEGER_DISCRETE = "INTEGER_DISCRETE"
    INTEGER_INPUT = "INTEGER_INPUT"
    BOOLEAN_CONSTANT = "BOOLEAN_CONSTANT"
    BOOLEAN_PARAMETER_INDEPENDENT = "BOOLEAN_PARAMETER_INDEPENDENT"
    BOOLEAN_PARAMETER_DEPENDENT = "BOOLEAN_PARAMETER_DEPENDENT"
    BOOLEAN_DISCRETE = "BOOLEAN_DISCRETE"
    BOOLEAN_INPUT = "BOOLEAN_INPUT"
    STRING_CONSTANT = "STRING_CONSTANT"
    STRING_PARAMETER_INDEPENDENT = "STRING_PARAMETER_INDEPENDENT"
    STRING_PARAMETER_DEPENDENT = "STRING_PARAMETER_DEPENDENT"
    STRING_DISCRETE = "STRING_DISCRETE"
    STRING_INPUT = "STRING_INPUT"
    TIMED = "TIMED"

    def __init__(self, fmux_problem: FmuxProblem | None = None) -> None:
        ca = _import_casadi()
        self._ca = ca
        self._fmux_problem: FmuxProblem | None = None
        self._identifier: str = ""
        self._time_var = ca.MX.sym("time")
        self._variables: dict[str, Variable] = {}
        self._var_kinds: dict[str, list[Variable]] = {}
        self._dae_equations: list[Equation] = []
        self._initial_equations: list[Equation] = []
        self._param_values: dict[str, float] = {}
        self._loaded_state: list[Any] = []
        if fmux_problem is not None:
            self._load_fmux_problem(fmux_problem)
            self._loaded_state = self._symbolic_state()

    @classmethod
    def from_fmux(cls, fmux: str | os.PathLike[str] | FmuxProblem) -> "Model":
        prob = fmux if isinstance(fmux, FmuxProblem) else load_fmux(fmux)
        return cls(prob)

    def _symbolic_state(self) -> list[Any]:
        """The symbolic objects that :meth:`OptimizationProblem.optimize` does not read."""
        return [
            side
            for eq in (*self._dae_equations, *self._initial_equations)
            for side in (eq.getLhs(), eq.getRhs())
        ]

    def _classify_variable(self, fvar: FmuxVariable, has_binding: bool) -> str:
        if fvar.var_type == "Real":
            if fvar.category == "derivative":
                return self.DERIVATIVE
            if fvar.category == "state":
                return self.DIFFERENTIATED
            if fvar.variability == "constant":
                return self.REAL_CONSTANT
            if fvar.variability == "parameter":
                return self.REAL_PARAMETER_DEPENDENT if has_binding else self.REAL_PARAMETER_INDEPENDENT
            if fvar.causality == "input":
                return self.REAL_INPUT
            if fvar.variability == "discrete":
                return self.REAL_DISCRETE
            return self.REAL_ALGEBRAIC
        if fvar.var_type == "Integer":
            if fvar.variability == "constant":
                return self.INTEGER_CONSTANT
            if fvar.variability == "parameter":
                return self.INTEGER_PARAMETER_DEPENDENT if has_binding else self.INTEGER_PARAMETER_INDEPENDENT
            if fvar.causality == "input":
                return self.INTEGER_INPUT
            return self.INTEGER_DISCRETE
        if fvar.var_type == "Boolean":
            if fvar.variability == "constant":
                return self.BOOLEAN_CONSTANT
            if fvar.variability == "parameter":
                return self.BOOLEAN_PARAMETER_DEPENDENT if has_binding else self.BOOLEAN_PARAMETER_INDEPENDENT
            if fvar.causality == "input":
                return self.BOOLEAN_INPUT
            return self.BOOLEAN_DISCRETE
        if fvar.variability == "constant":
            return self.STRING_CONSTANT
        if fvar.variability == "parameter":
            return self.STRING_PARAMETER_DEPENDENT if has_binding else self.STRING_PARAMETER_INDEPENDENT
        if fvar.causality == "input":
            return self.STRING_INPUT
        return self.STRING_DISCRETE

    def _load_fmux_problem(self, problem: FmuxProblem) -> None:
        ca = self._ca
        self._fmux_problem = copy.deepcopy(problem)
        self._identifier = problem.model_name
        aliases = problem.canonical_aliases()

        # Pass 1: create non-alias non-derivative variables
        sym_env: dict[str, Any] = {}
        der_env: dict[str, Any] = {}
        non_alias_fvars = [v for v in problem.variables.values() if v.alias == "noAlias"]

        def _make_attrs(fvar: FmuxVariable) -> dict[str, Any]:
            attrs: dict[str, Any] = {
                "free": bool(fvar.free),
                "nominal": 1.0 if fvar.nominal is None else float(fvar.nominal),
            }
            if fvar.start is not None:
                attrs["start"] = float(fvar.start)
            if fvar.min is not None:
                attrs["min"] = float(fvar.min)
            if fvar.max is not None:
                attrs["max"] = float(fvar.max)
            if fvar.fixed is not None:
                attrs["fixed"] = bool(fvar.fixed)
            if fvar.initial_guess is not None:
                attrs["initialGuess"] = float(fvar.initial_guess)
            return attrs

        for fvar in non_alias_fvars:
            if fvar.category == "derivative":
                continue
            sym = ca.MX.sym(fvar.name)
            attrs = _make_attrs(fvar)
            if fvar.var_type == "Integer":
                var: Variable = IntegerVariable(
                    self, sym, fvar.causality, fvar.variability, name=fvar.name, attributes=attrs
                )
            elif fvar.var_type == "Boolean":
                var = BooleanVariable(
                    self, sym, fvar.causality, fvar.variability, name=fvar.name, attributes=attrs
                )
            else:
                var = RealVariable(
                    self, sym, fvar.causality, fvar.variability, name=fvar.name, attributes=attrs
                )
            kind = self._classify_variable(fvar, fvar.name in problem.binding_equations)
            self._register_variable(var, kind)
            sym_env[fvar.name] = sym

        # Pass 2: create derivative variables linked to states
        for fvar in non_alias_fvars:
            if fvar.category != "derivative":
                continue
            sym = ca.MX.sym(fvar.name)
            attrs = _make_attrs(fvar)
            state_name = fvar.name[4:-1] if fvar.name.startswith("der(") and fvar.name.endswith(")") else fvar.name
            diff_var = self._variables.get(state_name)
            if diff_var is not None:
                dvar: Variable = DerivativeVariable(self, sym, diff_var, name=fvar.name, attributes=attrs)
            else:
                dvar = RealVariable(
                    self, sym, Variable.INTERNAL, Variable.CONTINUOUS, name=fvar.name, attributes=attrs
                )
            self._register_variable(dvar, self.DERIVATIVE)
            der_env[fvar.name] = sym
            sym_env[fvar.name] = sym

        # Pass 3: create alias variables
        for fvar in problem.variables.values():
            if fvar.alias == "noAlias":
                continue
            target_name, sign = aliases.get(fvar.name, (fvar.name, 1.0))
            target_var = self._variables.get(target_name)
            target_sym = target_var.getVar() if target_var is not None else ca.MX.sym(fvar.name)
            alias_sym = -target_sym if sign < 0 else target_sym
            avar = Variable(
                self,
                alias_sym,
                fvar.causality,
                fvar.variability,
                name=fvar.name,
                var_type=fvar.var_type,
                alias=True,
                negated=(sign < 0),
                model_variable=target_var,
                attributes=_make_attrs(fvar),
            )
            kind = self._classify_variable(fvar, fvar.name in problem.binding_equations)
            self._register_variable(avar, kind)

        # Evaluate parameter bindings (both symbolic MX and numeric)
        sym_eval = _Evaluator(ca, problem, aliases, env=sym_env, der_env=der_env, time_sym=self._time_var)
        for pname, expr_el in problem.binding_equations.items():
            var = self._variables.get(pname)
            if var is not None:
                try:
                    var.setAttribute("bindingExpression", sym_eval.eval(expr_el))
                except Exception:
                    pass

        for fvar in non_alias_fvars:
            if fvar.variability in ("parameter", "constant") and fvar.start is not None:
                var = self._variables[fvar.name]
                if not var.hasAttributeSet("bindingExpression"):
                    var.setAttribute("bindingExpression", float(fvar.start))
                var.setAttribute("evaluatedBindingExpression", float(fvar.start))

        self.calculateValuesForDependentParameters()

        # Build DAE and initial equations as CasADi MX residuals
        def _build_equations(eq_list: list[Any], target_list: list[Equation]) -> None:
            for eq_el in eq_list:
                if _local(eq_el.tag) == "FunctionCallEquation":
                    call_el = eq_el.find(_tag(EXP_NS, "FunctionCall"))
                    results = sym_eval.eval_function_call(call_el, sym_env)
                    out_args = eq_el.findall(_tag(EQU_NS, "OutputArgument"))
                    for out_arg, res in zip(out_args, results):
                        if out_arg.find(_tag(EQU_NS, "EmptyOutputArgument")) is None and len(out_arg) > 0:
                            lhs, rhs = _flatten(sym_eval.eval(out_arg[0])), _flatten(res)
                            if len(lhs) != len(rhs):
                                raise ValueError("The result of a function has another size than its left-hand side.")
                            for left, right in zip(lhs, rhs):
                                target_list.append(Equation(ca.MX(left), ca.MX(right)))
                else:
                    res = sym_eval.eval(eq_el)
                    target_list.append(Equation(ca.MX(res), ca.MX(0.0)))

        _build_equations(problem.dynamic_equations, self._dae_equations)
        _build_equations(problem.initial_equations, self._initial_equations)

    def _register_variable(self, var: Variable, kind: str) -> None:
        self._variables[var.getName()] = var
        self._var_kinds.setdefault(kind, []).append(var)

    def getIdentifier(self) -> str:
        return self._identifier

    def getName(self) -> str:
        return self._identifier

    def getTimeVariable(self) -> Any:
        return self._time_var

    def getVariables(self, kind: str) -> list[Variable]:
        return list(self._var_kinds.get(kind, []))

    def getAllVariables(self) -> list[Variable]:
        return list(self._variables.values())

    def getModelVariables(self) -> list[Variable]:
        return [v for v in self._variables.values() if not v.isAlias()]

    def getAliases(self) -> list[Variable]:
        return [v for v in self._variables.values() if v.isAlias()]

    def getVariable(self, name: str) -> Variable | None:
        return self._variables.get(name)

    def addVariable(self, var: Variable) -> None:
        if isinstance(var, DerivativeVariable):
            kind = self.DERIVATIVE
        elif isinstance(var, TimedVariable):
            kind = self.TIMED
        elif var.getVariability() == Variable.PARAMETER:
            kind = self.REAL_PARAMETER_INDEPENDENT
        elif var.getVariability() == Variable.CONSTANT:
            kind = self.REAL_CONSTANT
        elif var.getCausality() == Variable.INPUT:
            kind = self.REAL_INPUT
        else:
            kind = self.REAL_ALGEBRAIC
        self._register_variable(var, kind)

    def getDaeEquations(self) -> list[Equation]:
        return list(self._dae_equations)

    def getDaeResidual(self) -> Any:
        if not self._dae_equations:
            return self._ca.MX(0, 1)
        return self._ca.vertcat(*[eq.getResidual() for eq in self._dae_equations])

    def addDaeEquation(self, eq: Equation) -> None:
        self._dae_equations.append(eq)

    def getInitialEquations(self) -> list[Equation]:
        return list(self._initial_equations)

    def getInitialResidual(self) -> Any:
        if not self._initial_equations:
            return self._ca.MX(0, 1)
        return self._ca.vertcat(*[eq.getResidual() for eq in self._initial_equations])

    def addInitialEquation(self, eq: Equation) -> None:
        self._initial_equations.append(eq)

    def calculateValuesForDependentParameters(self) -> None:
        if self._fmux_problem is None:
            return
        problem = self._fmux_problem
        aliases = problem.canonical_aliases()
        param_env: dict[str, Any] = {}
        pending = {
            name: expr
            for name, expr in problem.binding_equations.items()
            if not (self._variables.get(name) is not None and self._variables[name].getAttribute("free"))
        }
        for var in self._variables.values():
            if var.isAlias() or var.getVariability() not in (Variable.PARAMETER, Variable.CONSTANT):
                continue
            if var.getName() in pending:
                continue
            if var.hasAttributeSet("evaluatedBindingExpression"):
                val = var.getAttribute("evaluatedBindingExpression")
                if isinstance(val, (int, float, bool)):
                    param_env[var.getName()] = float(val)
            elif var.hasAttributeSet("start"):
                val = var.getAttribute("start")
                if isinstance(val, (int, float, bool)):
                    param_env[var.getName()] = float(val)

        for name, interval in (("startTime", problem.start_time), ("finalTime", problem.final_time)):
            if name not in pending:
                param_env.setdefault(name, float(interval.value))

        ev = _Evaluator(self._ca, problem, aliases, env=param_env, der_env={})
        for _ in range(len(pending) + 1):
            if not pending:
                break
            progressed = False
            for name in list(pending.keys()):
                try:
                    val = ev.eval(pending[name])
                    if isinstance(val, (int, float, bool)):
                        param_env[name] = float(val)
                    else:
                        param_env[name] = float(self._ca.evalf(val))
                    del pending[name]
                    progressed = True
                except Exception:
                    continue
            if not progressed:
                break

        self._param_values = param_env
        for name, val in param_env.items():
            var = self._variables.get(name)
            if var is not None:
                var.setAttribute("evaluatedBindingExpression", float(val))

        # Attributes that are expressions in parameters, unless they have been replaced.
        for name, fvar in problem.variables.items():
            var = self._variables.get(name)
            for attr, field_name in _ATTRIBUTE_FIELDS:
                if var is None or attr not in fvar.attribute_expressions:
                    continue
                old = var.getAttribute(attr)
                if isinstance(old, self._ca.MX) or old != getattr(fvar, field_name):
                    continue
                try:
                    val = float(self._ca.evalf(self._ca.MX(ev.eval(fvar.attribute_expressions[attr]))))
                except Exception:
                    continue  # depends on a free parameter
                var.setAttribute(attr, val)
                setattr(fvar, field_name, val)

    def evaluateExpression(self, expr: Any) -> Any:
        if expr is None:
            return None
        if isinstance(expr, (bool, int, float)):
            return expr
        ca = self._ca
        par_vars: list[Any] = []
        par_vals: list[float] = []
        for name, val in self._param_values.items():
            var = self._variables.get(name)
            if var is not None and not var.isAlias():
                par_vars.append(var.getVar())
                par_vals.append(float(val))
        sub = _casadi_substitute(ca, expr, par_vars, par_vals)
        return float(ca.evalf(sub))

    def get(self, name: str) -> Any:
        var = self.getVariable(name)
        if var is None:
            raise KeyError(f"Unknown variable: {name}")
        if var.getVariability() in (Variable.PARAMETER, Variable.CONSTANT):
            value = self.get_attr(var.getModelVariable(), "_value")
            return -value if var.isNegated() else value
        return self.get_attr(var, "start")

    def set(self, name: str, value: Any) -> None:
        """
        Set the value of a parameter. Parameters that depend on it follow.

        The value of a free parameter is its initial guess.
        """
        var = self.getVariable(name)
        if var is None:
            raise KeyError(f"Unknown variable: {name}")
        if var.getVariability() != Variable.PARAMETER:
            raise ValueError(
                f"{name} is not a parameter. The initial value of a state comes from the "
                "initial equations: give it a parameter as start value and set that. For the "
                "initial guess, use getVariable(name).setAttribute('initialGuess', value)."
            )
        fval = -float(value) if var.isNegated() else float(value)
        var = var.getModelVariable()
        name = var.getName()
        var.setAttribute("start", fval)
        fvar = self._fmux_problem.variables.get(name) if self._fmux_problem is not None else None
        if fvar is not None:
            fvar.start = fval
            fvar.attribute_expressions.pop("start", None)
        if var.getAttribute("free"):
            var.setAttribute("initialGuess", fval)
            if fvar is not None:
                fvar.initial_guess = fval
                fvar.attribute_expressions.pop("initialGuess", None)
            return
        var.setAttribute("evaluatedBindingExpression", fval)
        var.setAttribute("bindingExpression", fval)
        self._param_values[name] = fval
        if self._fmux_problem is not None:
            self._fmux_problem.binding_equations.pop(name, None)
        self.calculateValuesForDependentParameters()

    def get_attr(self, var: Variable, attr: str) -> Any:
        """Get the value of an attribute on ``var``."""
        if attr == "_value":
            val = var.getAttribute("evaluatedBindingExpression")
            if val is None:
                val = var.getAttribute("bindingExpression")
            if val is None:
                if var.getVariability() not in (Variable.PARAMETER, Variable.CONSTANT):
                    raise ValueError(f"{var.getName()} is not a parameter.")
                if var.getName() in self._param_values:
                    return self._param_values[var.getName()]
                val = var.getAttribute("start")
                if val is None:
                    raise RuntimeError(f"Unable to evaluate value of {var.getName()}.")
            return self.evaluateExpression(val)
        if attr == "comment":
            var_desc = var.getAttribute("comment")
            if var_desc is None:
                return ""
            return var_desc.name() if hasattr(var_desc, "name") else str(var_desc)
        if attr == "nominal":
            if var.isDerivative() and var.getMyDifferentiatedVariable() is not None:
                var = var.getMyDifferentiatedVariable()
            val_expr = var.getAttribute(attr)
            return 1.0 if val_expr is None else self.evaluateExpression(val_expr)
        val_expr = var.getAttribute(attr)
        if val_expr is None:
            if attr == "free":
                return False
            if attr == "initialGuess":
                return self.get_attr(var, "start")
            raise ValueError(f"Variable {var.getName()} does not have attribute {attr}.")
        return self.evaluateExpression(val_expr)

    def augment_sensitivities(self, parameters: list[str]) -> None:
        """Add forward sensitivity variables and equations with respect to ``parameters``."""
        ca = self._ca
        dae = self.getDaeResidual()
        init = self.getInitialResidual()
        var_kinds = {
            "dx": self.DERIVATIVE,
            "x": self.DIFFERENTIATED,
            "w": self.REAL_ALGEBRAIC,
        }
        mvar_vectors = {
            k: [v for v in self.getVariables(vk) if (not v.isAlias() and not v.wasEliminated())]
            for k, vk in var_kinds.items()
        }
        mvar_par = [self.getVariable(par) for par in parameters]

        for par in mvar_par:
            for mvar in mvar_vectors["x"]:
                name = f"d{mvar.getName()}/d{par.getName()}"
                sens = RealVariable(self, ca.MX.sym(name), Variable.INTERNAL, Variable.CONTINUOUS)
                self.addVariable(sens)

                dx_name = f"der(d{mvar.getName()}/d{par.getName()})"
                dx_sens = DerivativeVariable(self, ca.MX.sym(dx_name), sens)
                self.addVariable(dx_sens)
            for mvar in mvar_vectors["w"]:
                name = f"d{mvar.getName()}/d{par.getName()}"
                sens = RealVariable(self, ca.MX.sym(name), Variable.INTERNAL, Variable.CONTINUOUS)
                self.addVariable(sens)

        dfdx: dict[str, dict[str, list[Any]]] = {}
        df0dx: dict[str, dict[str, list[Any]]] = {}
        for vk in var_kinds:
            dfdx[vk] = {}
            df0dx[vk] = {}
            for mvar in mvar_vectors[vk]:
                mvar_var = mvar.getVar()
                dfdx[vk][mvar.getName()] = [ca.jacobian(dae[i], mvar_var) for i in range(dae.numel())]
                df0dx[vk][mvar.getName()] = [ca.jacobian(init[i], mvar_var) for i in range(init.numel())]

        mx_zero = ca.MX(0.0)
        for par in mvar_par:
            for i in range(dae.numel()):
                eq = mx_zero
                for vk in var_kinds:
                    for mvar in mvar_vectors[vk]:
                        if vk == "dx":
                            name = f"der(d{mvar.getMyDifferentiatedVariable().getName()}/d{par.getName()})"
                        else:
                            name = f"d{mvar.getName()}/d{par.getName()}"
                        eq = eq + dfdx[vk][mvar.getName()][i] * self.getVariable(name).getVar()
                eq = eq + ca.jacobian(dae[i], par.getVar())
                self.addDaeEquation(Equation(eq, mx_zero))

            for i in range(init.numel()):
                init_eq = mx_zero
                for vk in var_kinds:
                    for mvar in mvar_vectors[vk]:
                        if vk == "dx":
                            name = f"der(d{mvar.getMyDifferentiatedVariable().getName()}/d{par.getName()})"
                        else:
                            name = f"d{mvar.getName()}/d{par.getName()}"
                        init_eq = init_eq + df0dx[vk][mvar.getName()][i] * self.getVariable(name).getVar()
                init_eq = init_eq + ca.jacobian(init[i], par.getVar())
                self.addInitialEquation(Equation(init_eq, mx_zero))


class OptimizationProblem(Model):
    """
    Pure-Python CasADi 3 representation of an Optimica OptimizationProblem.
    """

    def __init__(self, fmux_problem: FmuxProblem | None = None) -> None:
        self._start_time: Any = None
        self._final_time: Any = None
        self._objective: Any = None
        self._objective_integrand: Any = None
        self._path_constraints: list[Constraint] = []
        self._point_constraints: list[Constraint] = []
        self._timed_variables: list[TimedVariable] = []
        self._normalized_time: bool = False
        super().__init__(fmux_problem)
        if fmux_problem is not None:
            self._loaded_times = [self._start_time, self._final_time]
        else:
            self._start_time = self._ca.MX(0.0)
            self._final_time = self._ca.MX(1.0)
            self._objective = self._ca.MX(0.0)
            self._objective_integrand = self._ca.MX(0.0)

    def _load_fmux_problem(self, problem: FmuxProblem) -> None:
        super()._load_fmux_problem(problem)
        ca = self._ca
        self._normalized_time = bool(problem.normalized)
        st_var = self.getVariable("startTime")
        ft_var = self.getVariable("finalTime")
        self._start_time = st_var.getVar() if (st_var is not None and problem.start_time.free) else ca.MX(problem.start_time.value)
        self._final_time = ft_var.getVar() if (ft_var is not None and problem.final_time.free) else ca.MX(problem.final_time.value)

        aliases = problem.canonical_aliases()
        sym_env = {v.getName(): v.getVar() for v in self._variables.values() if not v.isAlias()}
        der_env = {v.getName(): v.getVar() for v in self.getVariables(self.DERIVATIVE) if not v.isAlias()}

        timed_cache: dict[tuple[str, int], TimedVariable] = {}

        def _timed_lookup(var_name: str, tp_index: int, instant_el: Any) -> Any:
            key = (var_name, tp_index)
            if key not in timed_cache:
                base = self.getVariable(var_name)
                if base is None:
                    target, _ = aliases.get(var_name, (var_name, 1.0))
                    base = self.getVariable(target)
                tp_val = problem.time_points.get(tp_index, problem.final_time.value)
                tp_mx = self._final_time if (instant_el is not None and _local(instant_el.tag) == "Identifier" and _qualified_name(instant_el) == "finalTime") else (
                    self._start_time if (instant_el is not None and _local(instant_el.tag) == "Identifier" and _qualified_name(instant_el) == "startTime") else ca.MX(tp_val)
                )
                tv_sym = ca.MX.sym(f"{var_name}({tp_index})")
                tv = TimedVariable(self, tv_sym, base, tp_mx, name=f"{var_name}({tp_index})")
                timed_cache[key] = tv
                self.addTimedVariable(tv)
            return timed_cache[key].getVar()

        ev = _Evaluator(
            ca, problem, aliases, env=sym_env, der_env=der_env, time_sym=self._time_var, timed_lookup=_timed_lookup
        )
        self._objective = ca.MX(ev.eval(problem.objective)) if problem.objective is not None else ca.MX(0.0)
        self._objective_integrand = (
            ca.MX(ev.eval(problem.objective_integrand)) if problem.objective_integrand is not None else ca.MX(0.0)
        )
        self._path_constraints = [
            Constraint(ca.MX(ev.eval(c.lhs)), ca.MX(ev.eval(c.rhs)), c.kind)
            for c in problem.path_constraints
        ]
        self._point_constraints = [
            Constraint(ca.MX(ev.eval(c.lhs)), ca.MX(ev.eval(c.rhs)), c.kind)
            for c in problem.point_constraints
        ]

    def _symbolic_state(self) -> list[Any]:
        return [
            *super()._symbolic_state(),
            self._objective,
            self._objective_integrand,
            *[
                part
                for c in (*self._path_constraints, *self._point_constraints)
                for part in (c.getLhs(), c.getRhs(), c.getType())
            ],
        ]

    def calculateValuesForDependentParameters(self) -> None:
        super().calculateValuesForDependentParameters()
        problem = self._fmux_problem
        if problem is None:
            return
        # The start and final time can depend on parameters.
        for name, interval, field_name in (
            ("startTime", problem.start_time, "_start_time"),
            ("finalTime", problem.final_time, "_final_time"),
        ):
            if not interval.free and name in self._param_values:
                interval.value = self._param_values[name]
                setattr(self, field_name, self._ca.MX(interval.value))
        self._loaded_times = [self._start_time, self._final_time]

    def _set_time(self, name: str, value: Any) -> None:
        field_name, interval_name = (
            ("_start_time", "start_time") if name == "startTime" else ("_final_time", "final_time")
        )
        expr = value if isinstance(value, self._ca.MX) else self._ca.MX(value)
        if self._fmux_problem is None or self._ca.symvar(expr):
            setattr(self, field_name, expr)
            return
        interval = getattr(self._fmux_problem, interval_name)
        if interval.free:
            raise ValueError(f"{name} is free. Change its min, max or initialGuess attribute instead.")
        interval.value = float(self._ca.evalf(expr))
        if self.getVariable(name) is not None:
            self.set(name, interval.value)
        else:
            self._param_values[name] = interval.value
            self.calculateValuesForDependentParameters()

    def getStartTime(self) -> Any:
        return self._start_time

    def setStartTime(self, start_time: Any) -> None:
        self._set_time("startTime", start_time)

    def getFinalTime(self) -> Any:
        return self._final_time

    def setFinalTime(self, final_time: Any) -> None:
        self._set_time("finalTime", final_time)

    def getObjective(self) -> Any:
        return self._objective

    def setObjective(self, obj: Any) -> None:
        self._objective = obj

    def getObjectiveIntegrand(self) -> Any:
        return self._objective_integrand

    def setObjectiveIntegrand(self, obj_integrand: Any) -> None:
        self._objective_integrand = obj_integrand

    def getPathConstraints(self) -> list[Constraint]:
        return list(self._path_constraints)

    def setPathConstraints(self, constraints: list[Constraint]) -> None:
        self._path_constraints = list(constraints)

    def addPathConstraint(self, constraint: Constraint) -> None:
        self._path_constraints.append(constraint)

    def getPointConstraints(self) -> list[Constraint]:
        return list(self._point_constraints)

    def setPointConstraints(self, constraints: list[Constraint]) -> None:
        self._point_constraints = list(constraints)

    def addPointConstraint(self, constraint: Constraint) -> None:
        self._point_constraints.append(constraint)

    def getTimedVariables(self) -> list[TimedVariable]:
        return list(self._timed_variables)

    def addTimedVariable(self, tv: TimedVariable) -> None:
        self._timed_variables.append(tv)
        self._var_kinds.setdefault(self.TIMED, []).append(tv)

    def getNormalizedTimeFlag(self) -> bool:
        return self._normalized_time

    def get_state_names(self) -> list[str]:
        return [var.getName() for var in self.getVariables(self.DIFFERENTIATED) if not var.isAlias()]

    def optimize_options(self, algorithm: str = "LocalDAECollocationAlg") -> dict[str, Any]:
        """Return default options for :meth:`optimize`."""
        if algorithm != "LocalDAECollocationAlg":
            raise ValueError("LocalDAECollocationAlg is the only supported algorithm.")
        return {
            "n_e": 20,
            "n_cp": 3,
            "discr": "LGR",
            "IPOPT_options": {},
        }

    def _sync_fmux_attributes(self) -> FmuxProblem:
        if self._fmux_problem is None:
            raise RuntimeError("OptimizationProblem was not loaded from an FMUX problem.")
        now = [*self._symbolic_state(), self._start_time, self._final_time]
        loaded = [*self._loaded_state, *self._loaded_times]
        if len(now) != len(loaded) or any(a is not b for a, b in zip(now, loaded)):
            raise NotImplementedError(
                "optimize() solves the problem as it was compiled, with changed parameters and "
                "attributes. It does not support a changed objective, equations or constraints, or "
                "a start or final time that is an expression. Change them in the Optimica code."
            )
        prob = copy.deepcopy(self._fmux_problem)
        for name, fvar in prob.variables.items():
            var = self._variables.get(name)
            if var is None:
                continue
            for attr_name, field_name in _ATTRIBUTE_FIELDS:
                val = var.getAttribute(attr_name)
                if attr_name == "nominal":
                    continue  # not used
                if val is not None and not isinstance(val, (int, float)):
                    raise NotImplementedError(f"The attribute {attr_name} of {name} must be a number.")
                if val == getattr(fvar, field_name):
                    continue
                setattr(fvar, field_name, None if val is None else float(val))
                fvar.attribute_expressions.pop(attr_name, None)
            free_val = var.getAttribute("free")
            if isinstance(free_val, bool) and free_val != fvar.free:
                fvar.free = free_val
                if free_val:
                    # No longer given by its binding equation.
                    prob.binding_equations.pop(name, None)
        return prob

    def optimize(
        self,
        algorithm: str = "LocalDAECollocationAlg",
        options: dict[str, Any] | None = None,
    ) -> OptimizationResult:
        """
        Solve the optimization problem by direct collocation with CasADi 3 and IPOPT.

        The problem is the compiled one, with the current values of parameters and
        attributes. If the objective, equations or constraints have been changed in
        Python, a NotImplementedError is raised.
        """
        if algorithm != "LocalDAECollocationAlg":
            raise ValueError("LocalDAECollocationAlg is the only supported algorithm.")
        opts = self.optimize_options(algorithm)
        if options:
            opts.update(options)
        discr = str(opts.get("scheme", opts.get("discr", "radau"))).lower()
        schemes = {"lgr": "radau", "radau": "radau", "lg": "legendre", "legendre": "legendre"}
        if discr not in schemes:
            raise ValueError(f"Unknown discretization {discr!r}. Use 'LGR' (Radau) or 'LG' (Gauss).")
        scheme = schemes[discr]
        ipopt_opts = opts.get("ipopt_options", opts.get("IPOPT_options"))
        prob = self._sync_fmux_attributes()
        return solve_collocation(
            prob,
            n_e=int(opts["n_e"]),
            n_cp=int(opts["n_cp"]),
            scheme=scheme,
            ipopt_options=ipopt_opts,
        )

    solve_options = optimize_options
    solve = optimize

    def create_timed_sensitivities(
        self, outputs: list[str], parameters: list[str], time_points: list[float]
    ) -> list[Any]:
        """Create timed variables for output sensitivities at ``time_points``."""
        import numpy as N

        ca = self._ca
        tp_list = [ca.MX(tp) for tp in time_points]
        sensitivities = N.array(
            [[self.getVariable(f"d{var}/d{par}") for par in parameters] for var in outputs],
            dtype=object,
        )
        timed_sens = []
        for tp in tp_list:
            tp_val = float(ca.evalf(tp))
            timed_sens_i = []
            for j in range(len(outputs)):
                timed_sens_ij = []
                for k in range(len(parameters)):
                    sens = sensitivities[j, k]
                    tv_sym = ca.MX.sym(f"{sens.getName()}({tp_val})")
                    tv = TimedVariable(self, tv_sym, sens, tp)
                    self.addTimedVariable(tv)
                    timed_sens_ij.append(tv)
                timed_sens_i.append(timed_sens_ij)
            timed_sens.append(N.array(timed_sens_i, dtype=object))
        return timed_sens

    def setup_oed(
        self,
        outputs: list[str],
        parameters: list[str],
        sigma: Any,
        time_points: list[float],
        design: str = "A",
    ) -> None:
        """Transform into an Optimal Experimental Design problem."""
        ca = self._ca
        self.augment_sensitivities(parameters)
        timed_sens = self.create_timed_sensitivities(outputs, parameters, time_points)

        Q = []
        for j in range(len(outputs)):
            rows = [ca.horzcat(*[s.getVar() for s in timed_sens[i][j]]) for i in range(len(time_points))]
            Q.append(ca.vertcat(*rows))
        Fisher = sum(
            sigma[i, j] * ca.mtimes(Q[i].T, Q[j])
            for i in range(len(outputs))
            for j in range(len(outputs))
        )

        if design == "A":
            b = ca.MX.sym("b", Fisher.shape[1], 1)
            Fisher_inv = ca.jacobian(ca.solve(Fisher, b), b)
            obj = ca.trace(Fisher_inv)
        elif design == "T":
            obj = -ca.trace(Fisher)
        elif design == "D":
            raise NotImplementedError("D-optimal design is not supported.")
        else:
            raise ValueError(f"Invalid design {design}.")
        self.setObjective(self.getObjective() + obj)


def _compile_and_load(
    class_name: str,
    file_name: str | os.PathLike[str] | list[Any] | tuple[Any, ...] = (),
    compiler_options: dict[str, Any] | None = None,
    compiler_log_level: str = "warning",
) -> FmuxProblem:
    # Ensure CasADi 3 is available before spawning the compiler.
    _import_casadi()
    from pymodelica import compile_fmux

    with tempfile.TemporaryDirectory(prefix="jmodelica_fmux_") as tmpdir:
        fmux_path = compile_fmux(
            class_name,
            file_name=file_name,
            compiler_options=compiler_options or {},
            compiler_log_level=compiler_log_level,
            compile_to=tmpdir,
        )
        return load_fmux(fmux_path)


def transfer_model(
    class_name: str,
    file_name: str | os.PathLike[str] | list[Any] | tuple[Any, ...] = (),
    compiler_options: dict[str, Any] | None = None,
    compiler_log_level: str = "warning",
) -> Model:
    """Compile and transfer a Modelica model to the CasADi 3 interface."""
    return Model(_compile_and_load(class_name, file_name, compiler_options, compiler_log_level))


def transfer_optimization_problem(
    class_name: str,
    file_name: str | os.PathLike[str] | list[Any] | tuple[Any, ...] = (),
    compiler_options: dict[str, Any] | None = None,
    compiler_log_level: str = "warning",
    accept_model: bool = False,
) -> OptimizationProblem:
    """Compile and transfer an Optimica optimization problem to the CasADi 3 interface."""
    return OptimizationProblem(_compile_and_load(class_name, file_name, compiler_options, compiler_log_level))


def transfer_to_casadi_interface(*args: Any, **kwargs: Any) -> OptimizationProblem:
    return transfer_optimization_problem(*args, **kwargs)


def convert_casadi_der_name(name: str) -> str:
    n = name.split("der_")[1]
    qnames = n.split(".")
    prefix = "".join(q + "." for q in qnames[:-1])
    return prefix + "der(" + qnames[-1] + ")"


def unzip_fmux(archive: str | os.PathLike[str], path: str | os.PathLike[str] = ".") -> dict[str, str]:
    """Unzip an FMUX archive and return ``{'model_desc': <path to modelDescription.xml>}``."""
    archive_path = Path(path) / archive if not os.path.isabs(str(archive)) else Path(archive)
    tmpdir = Path(tempfile.mkdtemp(prefix="jmodelica_fmux_unzip_"))
    with zipfile.ZipFile(archive_path) as zf:
        zf.extractall(tmpdir)
    desc = tmpdir / "modelDescription.xml"
    if not desc.is_file():
        raise IOError(f"modelDescription.xml not found in FMUX archive: {archive_path}")
    return {"model_desc": str(desc)}


class CasadiModel:
    """This class is obsolete."""

    def __init__(self, name: str, path: str = ".", verbose: bool = True, ode: bool = False) -> None:
        raise DeprecationWarning(
            "CasadiModel is obsolete. Use pyjmi.transfer_optimization_problem instead."
        )

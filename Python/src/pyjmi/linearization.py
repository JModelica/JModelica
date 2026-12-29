#!/usr/bin/env python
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

# References:
#     http://www.python.org/doc/2.5.2/lib/module-ctypes.html
#     http://starship.python.net/crew/theller/ctypes/tutorial.html
#     http://www.scipy.org/Cookbook/Ctypes 

import numpy as N
from collections import OrderedDict
from functools import reduce


def _casadi_substitute(expr, src, dst):
    """CasADi 3 substitute helper supporting lists of scalar MX symbols."""
    import casadi
    if not src:
        return expr
    src_vec = casadi.vertcat(*src)
    dst_vec = casadi.vertcat(*[casadi.MX(v) if not isinstance(v, casadi.MX) else v for v in dst])
    return casadi.substitute(expr, src_vec, dst_vec)


def linear_dae_to_ode(E_dae,A_dae,B_dae,F_dae,g_dae):
    """ 
    Transform a linear constant coefficient index-1 DAE to ODE form. The DAE is 
    given by the system

      E_dae*dx = A_dae*x + B_dae*u + F_dae*w + g_dae

    where the matrix [E_dae,F_dae] is assumed to have full rank.

    The DAE is transformed into the ODE system

      dx = A*x + B*u + g
       w = H*x + M*u + q
       
    Parameters::
    
        E_dae -- 
        
        A_dae -- 
        
        B_dae -- 
        
        F_dae -- 
        
        g_dae -- 

    Returns::
    
        A -- 
            n_x x n_x matrix of constant coefficients.
            
        B -- 
            n_x x n_u matrix of constant coefficients.
            
        g -- 
            n_x x 1 matrix of constant coefficients.
            
        H -- 
            n_w x n_x matrix of constant coefficients.
            
        M -- 
            n_w x n_u matrix of constant coefficients.
            
        q -- 
            n_w x 1 matrix of constant coefficients
        
    Limitations::
    
        Outputs in the Modelica model are currently not taken into account - all 
        algebraic variables are provided as outputs. 
    """
    
    n_x = N.size(A_dae,1)
    n_u = N.size(B_dae,1)
    n_w = N.size(F_dae,1)

    EE = N.hstack((E_dae,-F_dae))
    AH = N.linalg.solve(EE,A_dae)
    BM = N.linalg.solve(EE,B_dae)
    gq = N.linalg.solve(EE,g_dae)

    A = AH[0:n_x,:]
    H = AH[n_x:,:]
    B = BM[0:n_x,:]
    M = BM[n_x:,:]
    g = gq[0:n_x,:]
    q = gq[n_x:,:]

    return A,B,g,H,M,q

def linearize_dae_with_point(optProblem,t0,z0):
    """
    Linearize a DAE represented by an OptimizationProblem object. The DAE is 
    represented by
    
      F(dx,x,u,w,t) = 0

    and the linearized model is given by

      E*(dx-dx0) = A*(x-x0) + B*(u-u0) + C*(w-w0) + D*(t-t0) + G*(p-p0) + h

    where E, A, B, C, D ,G , and h are constant coefficient matrices. The 
    linearization is done around the reference point z0 specified by the user.
    
    The matrices are computed by evaluating Jacobians with CasADi. 
    (That is, no numerical finite differences are used in the linearization.)
    
    Parameters::
    
        z0 -- 
            Dictionary with the reference point around which 
            the linearization is done. 
            z0['variable_type']= [("variable_name",value),("name",z_r)]
            z0['x']= [("x1",v1),("x2",v2)...]
            z0['dx']= [("der(x1)",dv1),("der(x2)",dv2)...]
            z0['u']= [("u1",uv1),("u2",uv2)...]
            z0['w']= [("w1",wv1),("w2",wv2)...]
            z0['p_opt']= [("p1",pv1),("p2",pv2)...]
            
        t0 -- 
            Time for which the linearization is done.

    Returns::
    
        E -- 
            n_eq_F x n_dx matrix corresponding to dF/ddx.
            
        A -- 
            n_eq_F x n_x matrix corresponding to -dF/dx.
            
        B -- 
            n_eq_F x n_u matrix corresponding to -dF/du.
            
        C -- 
            n_eq_F x n_w matrix corresponding to -dF/dw.
            
        D --
            n_eq_F x 1  matrix corresponding to -dF/dt
            
        G --
            n_eq_F x n_p_opt  matrix corresponding to -dF/dp
            
        h -- 
            n_eq_F x 1 matrix corresponding to F(dx0,x0,u0,w0,t0)
            
        
    """
    import casadi #Import in function since this module can be used without casadi
    
    optProblem.calculateValuesForDependentParameters()
    
    # Get model variable vectors
    var_kinds = {'dx': optProblem.DERIVATIVE,
                 'x': optProblem.DIFFERENTIATED,
                 'u': optProblem.REAL_INPUT,
                 'w': optProblem.REAL_ALGEBRAIC} 
    mvar_vectors = {'dx': N.array([var for var in
                                   optProblem.getVariables(var_kinds['dx'])
                                   if not var.isAlias()]),
                    'x': N.array([var for var in
                                  optProblem.getVariables(var_kinds['x'])
                                  if not var.isAlias()]),
                    'u': N.array([var for var in
                                  optProblem.getVariables(var_kinds['u'])
                                  if not var.isAlias()]),
                    'w': N.array([var for var in
                                  optProblem.getVariables(var_kinds['w'])
                                  if not var.isAlias()])}
    # Count variables (uneliminated inputs and free parameters are counted
    # later)
    n_var = {'dx': len(mvar_vectors["dx"]),
             'x': len(mvar_vectors["x"]),
             'u': len(mvar_vectors["u"]),
             'w': len(mvar_vectors["w"])}
    
    # Sort parameters
    par_kinds = [optProblem.BOOLEAN_CONSTANT,
                 optProblem.BOOLEAN_PARAMETER_DEPENDENT,
                 optProblem.BOOLEAN_PARAMETER_INDEPENDENT,
                 optProblem.INTEGER_CONSTANT,
                 optProblem.INTEGER_PARAMETER_DEPENDENT,
                 optProblem.INTEGER_PARAMETER_INDEPENDENT,
                 optProblem.REAL_CONSTANT,
                 optProblem.REAL_PARAMETER_INDEPENDENT,
                 optProblem.REAL_PARAMETER_DEPENDENT]
    pars = reduce(list.__add__, [list(optProblem.getVariables(par_kind)) for
                                 par_kind in par_kinds])
    mvar_vectors['p_fixed'] = [par for par in pars
                               if not optProblem.get_attr(par, "free")]
    mvar_vectors['p_opt'] = [par for par in pars
                             if optProblem.get_attr(par, "free")]
    n_var['p_opt'] = len(mvar_vectors['p_opt'])   
    
    # Create named symbolic variable structure
    named_mvar_struct = OrderedDict()
    named_mvar_struct["time"] = [optProblem.getTimeVariable()]
    named_mvar_struct["dx"] = \
        [mvar.getVar() for mvar in mvar_vectors['dx']]    
    named_mvar_struct["x"] = \
        [mvar.getVar() for mvar in mvar_vectors['x']]
    named_mvar_struct["w"] = \
        [mvar.getVar() for mvar in mvar_vectors['w']]
    named_mvar_struct["u"] = \
        [mvar.getVar() for mvar in mvar_vectors['u']]    
    named_mvar_struct["p_opt"] = \
        [mvar.getVar() for mvar in mvar_vectors['p_opt']]
    
    # Get parameter values
    par_vars = [par.getVar() for par in mvar_vectors['p_fixed']]
    par_vals = [optProblem.get_attr(par, "_value")
                for par in mvar_vectors['p_fixed']]
    
    # Substitute non-free parameters in expressions for their values
    dae = _casadi_substitute(optProblem.getDaeResidual(), par_vars, par_vals)
    
    # Substitute named variables with vector variables in expressions
    named_vars = reduce(list.__add__, named_mvar_struct.values()) 
    mvar_struct = OrderedDict()
    mvar_struct["time"] = casadi.MX.sym("time")
    mvar_struct["dx"] = casadi.MX.sym("dx", n_var['dx'])
    mvar_struct["x"] = casadi.MX.sym("x", n_var['x'])
    mvar_struct["w"] = casadi.MX.sym("w", n_var['w'])
    mvar_struct["u"] = casadi.MX.sym("u", n_var['u'])
    mvar_struct["p_opt"] = casadi.MX.sym("p_opt", n_var['p_opt'])
    svector_vars=[mvar_struct["time"]]
    
    
    # Create map from name to variable index and type
    name_map = {}
    for vt in ["dx","x", "w", "u", "p_opt"]:
        i = 0
        for var in mvar_vectors[vt]:
            name = var.getName()
            name_map[name] = (i, vt)
            svector_vars.append(mvar_struct[vt][i])
            i = i + 1

    # DAEResidual in terms of the substituted variables
    DAE = _casadi_substitute(dae, named_vars, svector_vars)    
    
    # Defines the DAEResidual Function and analytical Jacobians
    fcn_inputs = [
        mvar_struct["time"],
        mvar_struct["dx"],
        mvar_struct["x"],
        mvar_struct["w"],
        mvar_struct["u"],
        mvar_struct["p_opt"],
    ]
    Fdae = casadi.Function("Fdae", fcn_inputs, [DAE])
    dF_dt = casadi.Function("dF_dt", fcn_inputs, [casadi.jacobian(DAE, mvar_struct["time"])])
    dF_dxdot = casadi.Function("dF_dxdot", fcn_inputs, [casadi.jacobian(DAE, mvar_struct["dx"])])
    dF_dx = casadi.Function("dF_dx", fcn_inputs, [casadi.jacobian(DAE, mvar_struct["x"])])
    dF_dw = casadi.Function("dF_dw", fcn_inputs, [casadi.jacobian(DAE, mvar_struct["w"])])
    dF_du = casadi.Function("dF_du", fcn_inputs, [casadi.jacobian(DAE, mvar_struct["u"])])
    dF_dp = casadi.Function("dF_dp", fcn_inputs, [casadi.jacobian(DAE, mvar_struct["p_opt"])])
    
    # Compute reference point for the linearization [t0, dotx0, x0, w0, u0, p0]
    RefPoint=dict()
    var_kinds = ["dx","x", "w", "u", "p_opt"]            
    
    RefPoint["time"] = t0 
    
    #Sort Values for reference point
    missing_vars = []
    for vt in z0.keys():
        RefPoint[vt] = N.zeros(n_var[vt])
        passed_indices = list()
        for var_tuple in z0[vt]:
            index = name_map[var_tuple[0]][0]
            value = var_tuple[1]
            RefPoint[vt][index] = value
            passed_indices.append(index)
        missing_indices = [i for i in range(n_var[vt]) \
                           if i not in passed_indices]
        for j in missing_indices:
            missing_vars.append(mvar_vectors[vt][j].getName())

    if missing_vars:
        raise ValueError(
            "Please provide the value for the following variables in z0: "
            + ", ".join(missing_vars)
        )
                
    missing_types = [vt for vt in var_kinds \
                     if vt not in z0.keys() and n_var[vt]!=0]
    if missing_types:
        raise ValueError(
            "Please provide the following types in z0: "
            + ", ".join(missing_types)
        )
           
    for vk in var_kinds:
        if n_var[vk]==0:
            RefPoint[vk] = N.zeros(n_var[vk])
            
    # Evaluate residual and Jacobians
    eval_args = [RefPoint[vt] for vt in ["time", "dx", "x", "w", "u", "p_opt"]]
    D = -dF_dt(*eval_args)
    E = dF_dxdot(*eval_args)
    A = -dF_dx(*eval_args)
    B = -dF_du(*eval_args)
    C = -dF_dw(*eval_args)
    h = Fdae(*eval_args)
    G = -dF_dp(*eval_args)
    
    return E, A, B, C, D, G, h

def linearize_dae_with_simresult(optProblem, t0, sim_result):
    """
    Linearize a DAE represented by an OptimizationProblem object. The DAE is 
    represented by
    
      F(t,dx,x,u,w,p) = 0

    and the linearized model is given by

      E*(dx-dx0) = A*(x-x0) + B*(u-u0) + C*(w-w0) + D*(t-t0) + G*(p-p0) + h

    where E, A, B, C, D ,G , and h are constant coefficient matrices. The 
    linearization is done around the reference point z0 specified by the user.
    
    The matrices are computed by evaluating Jacobians with CasADi. 
    (That is, no numerical finite differences are used in the linearization.)
    
    Parameters::
    
        sim_result -- 
            Variable trajectory data use to determine the reference point 
            around which the linearization is done 
            
            Type: pyjmi.optimization.fmux_casadi.OptimizationResult, or a
                  result of PyFMI
            
        t0 -- 
            Time for which the linearization is done.

    Returns::
    
        E -- 
            n_eq_F x n_dx matrix corresponding to dF/ddx.
            
        A -- 
            n_eq_F x n_x matrix corresponding to -dF/dx.
            
        B -- 
            n_eq_F x n_u matrix corresponding to -dF/du.
            
        C -- 
            n_eq_F x n_w matrix corresponding to -dF/dw.
            
        D --
            n_eq_F x 1  matrix corresponding to -dF/dt
            
        G --
            n_eq_F x n_p_opt  matrix corresponding to -dF/dp
            
        h -- 
            n_eq_F x 1 matrix corresponding to F(dx0,x0,u0,w0,t0)
            
        RefPoint --
            dictionary with the values for the reference point 
            around which the linearization is done
    """
    import casadi #Import in function since this module can be used without casadi
    
    optProblem.calculateValuesForDependentParameters()
    
    # Get model variable vectors
    var_kinds = {'dx': optProblem.DERIVATIVE,
                 'x': optProblem.DIFFERENTIATED,
                 'u': optProblem.REAL_INPUT,
                 'w': optProblem.REAL_ALGEBRAIC} 
    mvar_vectors = {'dx': N.array([var for var in
                                   optProblem.getVariables(var_kinds['dx'])
                                   if not var.isAlias()]),
                    'x': N.array([var for var in
                                  optProblem.getVariables(var_kinds['x'])
                                  if not var.isAlias()]),
                    'u': N.array([var for var in
                                  optProblem.getVariables(var_kinds['u'])
                                  if not var.isAlias()]),
                    'w': N.array([var for var in
                                  optProblem.getVariables(var_kinds['w'])
                                  if not var.isAlias()])}
    # Count variables (uneliminated inputs and free parameters are counted
    # later)
    n_var = {'dx': len(mvar_vectors["dx"]),
             'x': len(mvar_vectors["x"]),
             'u': len(mvar_vectors["u"]),
             'w': len(mvar_vectors["w"])}
    
    # Sort parameters
    par_kinds = [optProblem.BOOLEAN_CONSTANT,
                 optProblem.BOOLEAN_PARAMETER_DEPENDENT,
                 optProblem.BOOLEAN_PARAMETER_INDEPENDENT,
                 optProblem.INTEGER_CONSTANT,
                 optProblem.INTEGER_PARAMETER_DEPENDENT,
                 optProblem.INTEGER_PARAMETER_INDEPENDENT,
                 optProblem.REAL_CONSTANT,
                 optProblem.REAL_PARAMETER_INDEPENDENT,
                 optProblem.REAL_PARAMETER_DEPENDENT]
    pars = reduce(list.__add__, [list(optProblem.getVariables(par_kind)) for
                                 par_kind in par_kinds])
    mvar_vectors['p_fixed'] = [par for par in pars
                               if not optProblem.get_attr(par, "free")]
    mvar_vectors['p_opt'] = [par for par in pars
                             if optProblem.get_attr(par, "free")]
    n_var['p_opt'] = len(mvar_vectors['p_opt'])   
    
    # Create named symbolic variable structure
    named_mvar_struct = OrderedDict()
    named_mvar_struct["time"] = [optProblem.getTimeVariable()]
    named_mvar_struct["dx"] = \
        [mvar.getVar() for mvar in mvar_vectors['dx']]    
    named_mvar_struct["x"] = \
        [mvar.getVar() for mvar in mvar_vectors['x']]
    named_mvar_struct["w"] = \
        [mvar.getVar() for mvar in mvar_vectors['w']]
    named_mvar_struct["u"] = \
        [mvar.getVar() for mvar in mvar_vectors['u']]    
    named_mvar_struct["p_opt"] = \
        [mvar.getVar() for mvar in mvar_vectors['p_opt']]
    
    # Get parameter values
    par_vars = [par.getVar() for par in mvar_vectors['p_fixed']]
    par_vals = [optProblem.get_attr(par, "_value")
                for par in mvar_vectors['p_fixed']]
    
    # Substitute non-free parameters in expressions for their values
    dae = _casadi_substitute(optProblem.getDaeResidual(), par_vars, par_vals)
    
    # Substitute named variables with vector variables in expressions
    named_vars = reduce(list.__add__, named_mvar_struct.values()) 
    mvar_struct = OrderedDict()
    mvar_struct["time"] = casadi.MX.sym("time")
    mvar_struct["dx"] = casadi.MX.sym("dx", n_var['dx'])
    mvar_struct["x"] = casadi.MX.sym("x", n_var['x'])
    mvar_struct["w"] = casadi.MX.sym("w", n_var['w'])
    mvar_struct["u"] = casadi.MX.sym("u", n_var['u'])
    mvar_struct["p_opt"] = casadi.MX.sym("p_opt", n_var['p_opt'])
    svector_vars=[mvar_struct["time"]]
    
    
    # Create map from name to variable index and type
    name_map = {}
    for vt in ["dx","x", "w", "u", "p_opt"]:
        i = 0
        for var in mvar_vectors[vt]:
            name = var.getName()
            name_map[name] = (i, vt)
            svector_vars.append(mvar_struct[vt][i])
            i = i + 1

    # DAEResidual in terms of the substituted variables
    DAE = _casadi_substitute(dae, named_vars, svector_vars)    
    
    # Defines the DAEResidual Function and analytical Jacobians
    fcn_inputs = [
        mvar_struct["time"],
        mvar_struct["dx"],
        mvar_struct["x"],
        mvar_struct["w"],
        mvar_struct["u"],
        mvar_struct["p_opt"],
    ]
    Fdae = casadi.Function("Fdae", fcn_inputs, [DAE])
    dF_dt = casadi.Function("dF_dt", fcn_inputs, [casadi.jacobian(DAE, mvar_struct["time"])])
    dF_dxdot = casadi.Function("dF_dxdot", fcn_inputs, [casadi.jacobian(DAE, mvar_struct["dx"])])
    dF_dx = casadi.Function("dF_dx", fcn_inputs, [casadi.jacobian(DAE, mvar_struct["x"])])
    dF_dw = casadi.Function("dF_dw", fcn_inputs, [casadi.jacobian(DAE, mvar_struct["w"])])
    dF_du = casadi.Function("dF_du", fcn_inputs, [casadi.jacobian(DAE, mvar_struct["u"])])
    dF_dp = casadi.Function("dF_dp", fcn_inputs, [casadi.jacobian(DAE, mvar_struct["p_opt"])])
    
    # Compute reference point for the linearization [t0, dotx0, x0, w0, u0, p0]
    from pyjmi.optimization.fmux_casadi import OptimizationResult
    if isinstance(sim_result, OptimizationResult):
        if getattr(optProblem, "getNormalizedTimeFlag", lambda: False)():
            raise NotImplementedError(
                "Linearization of a problem with a free start or final time.")
        var_not_found = (KeyError,)

        def variable_data(name):
            values = N.atleast_1d(sim_result[name])
            return (sim_result.time if len(values) > 1 else N.array([0.])), values
    else:
        # The results of PyFMI. pyjmi.common is the module of PyFMI.
        import pyjmi.common.io
        import pyfmi.common.io
        var_not_found = (pyfmi.common.io.VariableNotFoundError,
                         pyjmi.common.io.VariableNotFoundError)

        def variable_data(name):
            data = sim_result.result_data.get_variable_data(name)
            return N.atleast_1d(data.t), N.ravel(data.x)

    RefPoint=dict()
    var_kinds = ["dx","x", "w", "u", "p_opt"]
    
    traj = {}
    for vt in ["dx", "x", "w", "u", "p_opt"]:
        for var in mvar_vectors[vt]:
            name = var.getName()
            try:
                abscissae, ordinates = variable_data(name)
            except var_not_found:
                print("Warning: Could not find initial " +
                      "trajectory for variable " + name +
                      ". Using initialGuess attribute value " +
                      "instead.")
                ordinates = N.array([optProblem.get_attr(var, "initialGuess")])
                abscissae = N.array([0.])
            # Constant if there is one point only.
            traj[var] = (abscissae[:len(ordinates)], ordinates)
            
    RefPoint["time"] = t0 
    
    
    for vk in var_kinds: 
        RefPoint[vk] = N.zeros(n_var[vk])
        for j in range(len(mvar_vectors[vk])):
            RefPoint[vk][j] = N.interp(t0, *traj[mvar_vectors[vk][j]])
    
    # Evaluate residual and Jacobians
    eval_args = [RefPoint[vt] for vt in ["time", "dx", "x", "w", "u", "p_opt"]]
    D = -dF_dt(*eval_args)
    E = dF_dxdot(*eval_args)
    A = -dF_dx(*eval_args)
    B = -dF_du(*eval_args)
    C = -dF_dw(*eval_args)
    h = Fdae(*eval_args)
    G = -dF_dp(*eval_args)   
    
    return E, A , B ,C ,D , G, h, RefPoint

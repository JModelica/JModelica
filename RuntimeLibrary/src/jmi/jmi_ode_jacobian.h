/*
    Copyright (C) 2026 The JModelica contributors

    This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License version 3 as published
    by the Free Software Foundation, or optionally, under the terms of the
    Common Public License version 1.0 as published by IBM.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License, or the Common Public License, for more details.

    You should have received copies of the GNU General Public License
    and the Common Public License along with this program.  If not,
    see <http://www.gnu.org/licenses/> or
    <http://www.ibm.com/developerworks/library/os-cpl.html/> respectively.
*/

/** \file jmi_ode_jacobian.h
 *  \brief The Jacobian of the state derivatives for CVODE, when it is known where it is zero.
 *
 * Columns without an element in the same row are perturbed together, so the Jacobian takes as
 * many evaluations of the model as there are such groups, instead of one for each state. The
 * Newton matrix is factorised with jmi_sparse_lu, or with a dense solver if most of it would
 * be filled.
 */

#ifndef _JMI_ODE_JACOBIAN_H
#define _JMI_ODE_JACOBIAN_H

#include "jmi_ode_solver.h"
#include "jmi_ode_problem.h"

/**
 * \brief Let CVODE use the sparsity of the Jacobian.
 *
 * CVODE owns what this allocates.
 *
 * @param cvode_mem A CVODE solver that is initialised and has no linear solver yet.
 * @param problem The ODE problem, with its sparsity if that is known.
 * @param linear_solver Which one to use. The automatic choice depends on the number of operations.
 * @return 1 if it was done, 0 if CVODE should use its own dense solver, or -1 on failure.
 */
int jmi_ode_jacobian_attach(void* cvode_mem, jmi_ode_problem_t* problem,
                            jmi_ode_linear_solver_t linear_solver);

#endif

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
/** \file jmi_copies.h
 *  \brief Copies of the model, to evaluate the derivatives in several threads at the same time.
 */

#ifndef _JMI_COPIES_H
#define _JMI_COPIES_H

#include "jmi.h"
#include "jmi_ode_problem.h"

/**
 * \brief Set up problem->parallel for a model, if its derivatives can be evaluated in several threads.
 *
 * That is not so if they use external functions or objects, or delays.
 *
 * This is for one thread too, so that the result does not depend on the number of threads.
 *
 * @param n_threads How many threads to use, or 0 for as many as are useful.
 */
void jmi_copies_attach(jmi_ode_problem_t* problem, jmi_t* jmi, int n_threads);

/** \brief Delete what jmi_copies_attach created. It may be called without that. */
void jmi_copies_detach(jmi_ode_problem_t* problem);

#endif

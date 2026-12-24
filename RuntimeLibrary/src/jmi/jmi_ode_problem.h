 /*
    Copyright (C) 2009 Modelon AB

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


/** \file jmi_ode_problem.h
 *  \brief Structures and functions for handling an ODE problem.
 */

#ifndef _JMI_ODE_PROBLEM_H
#define _JMI_ODE_PROBLEM_H

#include "jmi_log.h"
#include "jmi_ode_solver.h"

typedef struct {
    size_t states;
    size_t event_indicators;
} jmi_ode_sizes_t;

/**
 * \brief An ode right-hand-side signature.
 *
 * @param t The ODE time.
 * @param y A pointer to the states of the ODE.
 * @param rhs A pointer to an evaluation of state derivatives of the ODE.
 * @param sizes A jmi_ode_sizes_t struct with ODE state and root sizes.
 * @param problem_data Opac callback data depending on implementation.
 * @return Error code.
  */
typedef int (*jmi_rhs_func_t)(jmi_real_t t, jmi_real_t* y, jmi_real_t* rhs, jmi_ode_sizes_t sizes, void* problem_data);

/**
 * \brief An ode root-function signature.
 *
 * @param t The ODE time.
 * @param y A pointer to the states of the ODE.
 * @param root A pointer to an evaluation of the event indicator of the ODE.
 * @param sizes A jmi_ode_sizes_t struct with ODE state and root sizes.
 * @param problem_data Opac callback data depending on implementation.
 * @return Error code.
  */
typedef int (*jmi_root_func_t)(jmi_real_t t, jmi_real_t *y, jmi_real_t *root, jmi_ode_sizes_t sizes, void* problem_data);

/**
 * \brief An ode complete-step-function signature.
 *
 * @param step_event An indicator of whether a step event has occured or not.
 * @param terminate An indicator of wheter the simulation should be terminated.
 * @param problem_data Opac callback data depending on implementation.
 * @return Error code.
  */
typedef int (*jmi_complete_step_func_t)(char* step_event, char* termiante, void* problem_data);

/**
 * \brief An ode event update function called after state, time or step-event is detected
 *
 * @param ode_problem The jmi_ode_problem_t struct.
 * @return Error code, should not return JMI_ODE_EVENT.
  */
typedef jmi_ode_status_t (*jmi_event_update_func_t)(jmi_ode_problem_t* ode_problem);

typedef struct {
    jmi_rhs_func_t            rhs_func;             /**< \brief A callback function for the rhs of the ODE problem. */
    jmi_root_func_t           root_func;            /**< \brief A callback function for the root of the ODE problem. */
    jmi_complete_step_func_t  complete_step_func;   /**< \brief A callback function for completing the step. */
    jmi_event_update_func_t   event_update_func;    /**< \brief A callback function for updating at events. */
} jmi_ode_callbacks_t;

typedef struct {
    int nominals_updated;
    int exists_time_event;
    jmi_real_t next_time_event;
} jmi_ode_event_info_t;

/**
 * \brief How to evaluate the right hand side in several threads at the same time.
 *
 * The thread that calls the solver keeps using the function in ode_callbacks. This is for the other ones.
 */
typedef struct {
    void* data;
    int n_threads;      /**< \brief How many to use, or 0 for as many as are useful. */
    /**
     * \brief Take over the time, the inputs and so on of the last evaluation with the function in ode_callbacks.
     *
     * @return n, or 0 if the evaluations have to be done one after the other now.
     */
    int (*prepare)(void* data, int n);
    /**
     * \brief Evaluate the right hand side in thread i, from 0 to n - 1.
     *
     * Any other return value than 0 means that the function in ode_callbacks has to do it.
     */
    int (*rhs_func)(void* data, int i, const jmi_real_t* states, jmi_real_t* derivatives);
    /**
     * \brief Remember what the last evaluation with the function in ode_callbacks left for the next one, such as where
     *        iterations start. NULL if an evaluation does not depend on the ones before it.
     *
     * This comes before prepare. After it, each evaluation with rhs_func starts from what is remembered, and so does one
     * with the function in ode_callbacks after a call of restore. Then the result is the same for each order and each
     * number of threads. A return value other than 0 means that it is not possible now. Then do not call the others.
     */
    int (*save)(void* data);
    void (*restore)(void* data);
} jmi_ode_parallel_t;

struct jmi_ode_problem_t {
    jmi_callbacks_t*      jmi_callbacks;        /**< \brief A pointer to the jmi_callbacks_t struct */
    void*                 problem_data;         /**< \brief Reference to opaque callback data. */
    jmi_ode_solver_t*     ode_solver;           /**< \brief Struct containing the ODE solver. */
    jmi_log_t*            log;                  /**< \brief A pointer to the jmi_log_t struct */
    
    jmi_ode_callbacks_t   ode_callbacks;        /**< \brief Struct with all ODE callback functions. */
    
    jmi_ode_event_info_t  event_info;
    jmi_ode_sizes_t       sizes;                /**< \brief The dimensions of the ODE problem. */
    const jmi_ode_sparsity_t* sparsity;         /**< \brief The structure of the Jacobian, or NULL if it is not known. */
    const jmi_ode_parallel_t* parallel;         /**< \brief NULL if the right hand side cannot be evaluated in several threads. */
    jmi_real_t            time;                 /**< \brief The time, independent variable of the ODE. */
    jmi_real_t*           states;               /**< \brief The states of the ODE. */
    jmi_real_t*           nominals;             /**< \brief The nominals for the states. */
};

/**
 * \brief Creates a ode_callback_funcs_t struct with default values.
 *
 * @return A ode_callback_funcs_t struct with default callbacks.
  */
jmi_ode_callbacks_t jmi_ode_problem_default_callbacks(void);

/**
 * \brief Creates a new jmi_ode_problem_t instance.
 *
 * @param cb A jmi_callbacks_t pointer.
 * @param problem_data An opace pointer for the problem definition. 
 * @param ode_callbacks A ode_callback_funcs_t struct with all callbacks for the ODE problem.
 * @param dims A ode_dims_t struct with the sizes of the ODE problem.
 * @param log A pointer to a jmi_log_t struct.
 * @return A pointer to a jmi_ode_problem_t struct, NULL on failure.
  */
jmi_ode_problem_t* jmi_new_ode_problem(jmi_callbacks_t*     cb,
                                       void*                problem_data,
                                       jmi_ode_callbacks_t  ode_callbacks,
                                       jmi_ode_sizes_t      dims,
                                       jmi_log_t*           log);

/**
 * \brief Deletes the jmi_ode_problem_t instance.
 *
 * @param ode_problem A jmi_ode_problem_t struct.
  */
void jmi_free_ode_problem(jmi_ode_problem_t* problem);

/**
 * \brief Resets the jmi_ode_problem_t instance. The struct will be in the state
 * it was after jmi_new_ode_problem. NOTE that this does not mean that the
 * structs jmi_callbacks_t and jmi_log_t are reset. So jmi_ode_problem_t don't
 * own them but only holds a reference to and use them.
 *
 * @param ode_problem A jmi_ode_problem_t struct.
  */
void jmi_reset_ode_problem(jmi_ode_problem_t* problem);

#endif

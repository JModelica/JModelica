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
#include <stdlib.h>
#include <string.h>

#include "jmi_copies.h"
#include "jmi_block_residual.h"
#include "jmi_dynamic_state.h"
#include "jmi_linear_solver.h"
#include "jmi_log.h"
#include "jmi_math.h"
#include "jmi_me.h"
#include "jmi_util.h"

/* Messages of this level or higher come with every evaluation. */
#define LOG_LEVEL_INFO 4

typedef struct {
    jmi_t* jmi;
    jmi_t* original;
    int has_message;    /* The copies do not log, but this tells that they would have. */
    int is_fresh;       /* If it has not been used since it was updated. */
} copy_t;

typedef struct {
    jmi_ode_parallel_t parallel;
    jmi_t* original;
    int n;
    copy_t* copies;
    /* The state that all evaluations for a Jacobian start from, if there are blocks. Never used for an evaluation.
     *
     * The solver of a block starts from the solution of the last evaluation, with the block Jacobian of that one, and
     * both differ between a copy and the original. So without this, the derivatives, which are only exact within the
     * tolerance of the solver, would depend on which thread did which evaluations before. */
    copy_t start;
} copies_t;

static void emit_log(jmi_callbacks_t* callbacks, jmi_log_category_t category,
                     jmi_log_category_t severest_category, char* message) {
    ((copy_t*)callbacks->model_data)->has_message = 1;
}

static int is_log_category_emitted(jmi_callbacks_t* callbacks, jmi_log_category_t category) {
    jmi_callbacks_t* original = &((copy_t*)callbacks->model_data)->original->jmi_callbacks;
    return original->is_log_category_emitted(original, category);
}

static void delete_copy(copy_t* copy) {
    if (copy->jmi != NULL) {
        jmi_delete(copy->jmi);
        free(copy->jmi);
        copy->jmi = NULL;
    }
}

static int new_copy(copy_t* copy, jmi_t* original) {
    jmi_t* jmi = (jmi_t*)calloc(1, sizeof(jmi_t));

    if (jmi == NULL) return -1;
    copy->original = original;
    jmi->jmi_callbacks = original->jmi_callbacks;
    jmi->jmi_callbacks.emit_log = emit_log;
    jmi->jmi_callbacks.is_log_category_emitted = is_log_category_emitted;
    jmi->jmi_callbacks.model_data = copy;
    jmi->jmi_callbacks.log_options.logging_on_flag = 1;
    jmi->jmi_callbacks.log_options.log_level = LOG_LEVEL_INFO - 1;
    jmi->jmi_callbacks.log_options.copy_log_to_file_flag = 0;
    if (jmi_new(&jmi, &jmi->jmi_callbacks) != 0) {
        free(jmi);
        return -1;
    }
    copy->jmi = jmi;
    jmi->resource_location = original->resource_location;
    /* This also computes the global constants. */
    if (jmi_me_init_modules(jmi) != 0 || jmi_init_eval_independent(jmi) != 0) {
        delete_copy(copy);
        return -1;
    }
    return 0;
}

/* Continue from the values and the solvers of the other model, which has to be the original or a copy that was updated
 * since it changed. */
static void copy_state(jmi_t* to, const jmi_t* from) {
    int i;
    memcpy(*to->z, *from->z, from->n_z * sizeof(jmi_real_t));
    for (i = 0; i < from->n_dae_blocks; i++) {
        /* A solver initializes itself when it solves its block for the first time. */
        if (from->dae_block_residuals[i]->init || to->dae_block_residuals[i]->init) continue;
        jmi_block_solver_copy_state(to->dae_block_residuals[i]->block_solver, from->dae_block_residuals[i]->block_solver);
    }
}

/* Give the copy the values that the original has now. Returns -1 if that is not possible. */
static int update_copy(copy_t* copy) {
    jmi_t* jmi = copy->jmi;
    const jmi_t* original = copy->original;
    jmi_log_options_t* log_options = jmi->options.log_options;
    int i, j, has_to_solve = 0;

    memcpy(*jmi->z, *original->z, original->n_z * sizeof(jmi_real_t));
    memcpy(jmi->variable_scaling_factors, original->variable_scaling_factors, original->n_z * sizeof(jmi_real_t));
    memcpy(jmi->nominals, original->nominals, original->n_real_x * sizeof(jmi_real_t));
    for (i = 0; i < (int)original->z_t.strings.n; i++) {
        if (strcmp(jmi->z_t.strings.values[i], original->z_t.strings.values[i]) != 0) {
            JMI_ASG_STR_Z(jmi->z_t.strings.values[i], original->z_t.strings.values[i]);
        }
    }

    jmi->options = original->options;
    jmi->options.log_options = log_options;
    jmi->events_epsilon = original->events_epsilon;
    jmi->time_events_epsilon = original->time_events_epsilon;
    jmi->tmp_events_epsilon = original->tmp_events_epsilon;
    jmi->newton_tolerance = original->newton_tolerance;
    jmi->atEvent = original->atEvent;
    jmi->atInitial = original->atInitial;
    jmi->atTimeEvent = original->atTimeEvent;
    jmi->eventPhase = original->eventPhase;
    jmi->nextTimeEvent = original->nextTimeEvent;
    jmi->is_initialized = original->is_initialized;
    jmi->save_restore_solver_state_mode = original->save_restore_solver_state_mode;
    jmi->updated_states = original->updated_states;

    for (i = 0; i < original->n_dynamic_state_sets; i++) {
        jmi_dynamic_state_set_t* to = &jmi->dynamic_state_sets[i];
        const jmi_dynamic_state_set_t* from = &original->dynamic_state_sets[i];
        for (j = 0; j < from->n_states; j++) {
            to->state_value_references[j] = from->state_value_references[j];
            to->ds_state_value_local_index[j] = from->ds_state_value_local_index[j];
        }
        for (j = 0; j < from->n_algebraics; j++) {
            to->algebraic_value_references[j] = from->algebraic_value_references[j];
            to->ds_algebraic_value_local_index[j] = from->ds_algebraic_value_local_index[j];
        }
    }

    /* A solver initializes itself when it solves its block for the first time. */
    for (i = 0; i < original->n_dae_blocks; i++) {
        if (jmi->dae_block_residuals[i]->init && !original->dae_block_residuals[i]->init) has_to_solve = 1;
    }
    if (has_to_solve) {
        if (jmi_ode_derivatives(jmi) != 0) return -1;
        memcpy(*jmi->z, *original->z, original->n_z * sizeof(jmi_real_t));
    }
    /* Where the solvers start, from the last step or from the last evaluation. */
    for (i = 0; i < original->n_dae_blocks; i++) {
        if (original->dae_block_residuals[i]->init) continue;
        if (jmi->dae_block_residuals[i]->init) return -1;
        jmi_block_solver_copy_saved_state(jmi->dae_block_residuals[i]->block_solver,
                                          original->dae_block_residuals[i]->block_solver);
    }
    copy_state(jmi, original);
    /* Where to go back to if an evaluation fails. */
    memcpy(jmi_get_z_last(jmi), *jmi->z, jmi->n_z * sizeof(jmi_real_t));
    copy->has_message = 0;
    copy->is_fresh = 1;
    return 0;
}

static int save(void* data) {
    copies_t* copies = (copies_t*)data;
    if (copies->start.jmi == NULL && new_copy(&copies->start, copies->original) != 0) return -1;
    return update_copy(&copies->start);
}

static void restore(void* data) {
    copies_t* copies = (copies_t*)data;
    copy_state(copies->original, copies->start.jmi);
}

static int prepare(void* data, int n) {
    copies_t* copies = (copies_t*)data;
    int i;

    /* The messages that belong to an evaluation have to be logged. */
    if (copies->original->jmi_callbacks.log_options.log_level >= LOG_LEVEL_INFO) return 0;
    if (n > copies->n) {
        copy_t* more = (copy_t*)calloc(n, sizeof(copy_t));
        if (more == NULL) return 0;
        for (i = 0; i < copies->n; i++) {
            more[i] = copies->copies[i];
            more[i].jmi->jmi_callbacks.model_data = &more[i];
        }
        free(copies->copies);
        copies->copies = more;
        while (copies->n < n) {
            if (new_copy(&copies->copies[copies->n], copies->original) != 0) return 0;
            copies->n++;
        }
    }
    for (i = 0; i < n; i++) {
        if (update_copy(&copies->copies[i]) != 0) return 0;
    }
    return n;
}

/* What fails here is evaluated again with the original, so this has to find each failure that jmi_get_derivatives
 * finds, also derivatives that are not finite. But it does not need the second attempt that is made there. */
static int evaluate(void* data, int i, const jmi_real_t* states, jmi_real_t* derivatives) {
    copies_t* copies = (copies_t*)data;
    copy_t* copy = &copies->copies[i];
    jmi_t* jmi = copy->jmi;
    jmi_int_t index_of_nan;
    int failed;

    if (copies->start.jmi != NULL && !copy->is_fresh) copy_state(jmi, copies->start.jmi);
    copy->is_fresh = 0;
    memcpy(jmi_get_real_x(jmi), states, jmi->n_real_x * sizeof(jmi_real_t));
    failed = jmi_ode_derivatives(jmi) != 0 || copy->has_message ||
        jmi_check_nan(jmi, jmi_get_real_dx(jmi), jmi->n_real_x, &index_of_nan) != 0;
    copy->has_message = 0;
    if (failed) {
        /* The next evaluation must not start from what this one left. */
        memcpy(*jmi->z, jmi_get_z_last(jmi), jmi->n_z * sizeof(jmi_real_t));
        return -1;
    }
    memcpy(derivatives, jmi_get_real_dx(jmi), jmi->n_real_x * sizeof(jmi_real_t));
    return 0;
}

void jmi_copies_attach(jmi_ode_problem_t* problem, jmi_t* jmi, int n_threads) {
    copies_t* copies;
    int i;

    jmi_copies_detach(problem);
    if (!jmi->ode_is_reentrant || jmi->n_delays > 0 || jmi->n_spatialdists > 0) return;
    for (i = 0; i < jmi->n_dae_blocks; i++) {
        if (!jmi_block_solver_can_copy_state(jmi->dae_block_residuals[i]->block_solver)) return;
    }
    copies = (copies_t*)calloc(1, sizeof(copies_t));
    if (copies == NULL) return;
    copies->original = jmi;
    copies->parallel.data = copies;
    copies->parallel.n_threads = n_threads;
    copies->parallel.prepare = prepare;
    copies->parallel.rhs_func = evaluate;
    if (jmi->n_dae_blocks > 0) {
        copies->parallel.save = save;
        copies->parallel.restore = restore;
    }
    problem->parallel = &copies->parallel;
}

void jmi_copies_detach(jmi_ode_problem_t* problem) {
    if (problem->parallel != NULL) {
        copies_t* copies = (copies_t*)problem->parallel->data;
        int i;
        for (i = 0; i < copies->n; i++) delete_copy(&copies->copies[i]);
        delete_copy(&copies->start);
        free(copies->copies);
        free(copies);
        problem->parallel = NULL;
    }
}

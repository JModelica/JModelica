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
#include <math.h>

#include <cvode/cvode.h>
#include <nvector/nvector_serial.h>
#include "jmi_sundials_compat.h"
#include "jmi_ode_jacobian.h"
#include "jmi_sparse_lu.h"
#include "jmi_threads.h"
#include "jmi_log.h"

#if SUNDIALS_VERSION_MAJOR >= 6

/* The interface for linear solvers is another one in these versions. */
int jmi_ode_jacobian_attach(void* cvode_mem, jmi_ode_problem_t* problem,
                            jmi_ode_linear_solver_t linear_solver) {
    return 0;
}

#else

#include <cvode/cvode_impl.h>
#include <sundials/sundials_dense.h>
#include <sundials/sundials_math.h>

/* The same as in CVODE's dense solver: when to use a new Jacobian, and the perturbation. */
#define MAX_STEPS_WITH_JACOBIAN 50
#define MAX_GAMMA_CHANGE 0.2
#define MIN_INCREMENT_FACTOR 1000.0

/* An operation of the sparse solver, with its indices, takes this many times as long as one of
 * the dense solver. Measured on x86_64: 1.1 to 2.1 for matrices with 20 to 320 rows that fill up.
 * The others have so few operations that the exact number does not matter. */
#define SPARSE_OPERATION_COST 2.0

/* With less than this, do not even try. It took 4 microseconds to wake three threads and wait for them on Windows, and
 * 120 to 260 in a virtual machine with Linux, so the time with threads is always measured as well. */
#define MIN_TIME_FOR_THREADS 50e-6

/* Several threads have to be this much faster than one, and twice as many this much faster than half of them. */
#define MIN_GAIN_ONE 1.25
#define MIN_GAIN_TWICE 1.1

/* A shorter time is measured twice. */
#define MIN_TIME_TO_MEASURE 1e-3

/* The pattern of a dense Jacobian takes memory. */
#define MAX_DENSE_STATES 2000

typedef struct {
    jmi_ode_problem_t* problem;
    int n;
    int n_groups;
    int* group_ptr;     /* Where each group of columns starts in group_col. */
    int* group_col;
    int* col_ptr;       /* The pattern of the Jacobian and the diagonal, as compressed columns. */
    int* row_ind;
    int* diagonal;      /* Where the diagonal elements are in row_ind. */
    double* jacobian;
    double* matrix;     /* I - gamma*jacobian */
    double* increment;  /* The perturbation of each state. */
    double* states;     /* Where the Jacobian is evaluated. */
    const double* derivatives;
    int is_saved;       /* If each evaluation has to start from the state of the model that was saved. */
    int n_threads;      /* For the next Jacobian. 0 before the first one. */
    int is_measuring;   /* If the best number of threads still has to be found. */
    int is_repeated;
    double time_last;
    double time_one;    /* With one thread, estimated from an evaluation or two. */
    double time_best;   /* With n_best threads, or 0 before the first measurement. */
    int n_best;
    jmi_threads_t* threads;
    double* thread_work;
    CVodeMem cv_mem;    /* This and the next two are the arguments of evaluate_jacobian. */
    N_Vector y;
    N_Vector work;
    int first_group;    /* The groups before this are done already. */
    char* group_failed;
    long int step_of_jacobian;
    long int n_jacobians;
    jmi_sparse_lu_t* lu;
    DlsMat dense;       /* Used instead of lu if it is not NULL. */
    long int* dense_pivots;
} jacobian_t;

static void jacobian_delete(jacobian_t* J) {
    if (J == NULL) return;
    free(J->group_ptr);
    free(J->group_col);
    free(J->col_ptr);
    free(J->row_ind);
    free(J->diagonal);
    free(J->jacobian);
    free(J->matrix);
    free(J->increment);
    free(J->states);
    jmi_threads_delete(J->threads);
    free(J->thread_work);
    free(J->group_failed);
    jmi_sparse_lu_delete(J->lu);
    if (J->dense != NULL) DestroyMat(J->dense);
    if (J->dense_pivots != NULL) DestroyArray(J->dense_pivots);
    free(J);
}

/* Copy the pattern and add the diagonal. */
static int copy_pattern(jacobian_t* J, const jmi_ode_sparsity_t* sparsity) {
    int n = J->n, j, p, nnz = 0;

    J->col_ptr = (int*)calloc(n + 1, sizeof(int));
    if (sparsity == NULL || sparsity->col_ptr == NULL) {
        /* All elements. */
        J->row_ind = (int*)calloc((size_t)n * n, sizeof(int));
        J->diagonal = (int*)calloc(n, sizeof(int));
        if (J->col_ptr == NULL || J->row_ind == NULL || J->diagonal == NULL) return -1;
        for (j = 0; j < n; j++) {
            for (p = 0; p < n; p++) J->row_ind[nnz++] = p;
            J->diagonal[j] = j * n + j;
            J->col_ptr[j + 1] = nnz;
        }
        return 0;
    }
    J->row_ind = (int*)calloc(sparsity->col_ptr[n] + n, sizeof(int));
    J->diagonal = (int*)calloc(n, sizeof(int));
    if (J->col_ptr == NULL || J->row_ind == NULL || J->diagonal == NULL) return -1;
    for (j = 0; j < n; j++) {
        J->diagonal[j] = -1;
        for (p = sparsity->col_ptr[j]; p < sparsity->col_ptr[j + 1]; p++) {
            if (sparsity->row_ind[p] == j) J->diagonal[j] = nnz;
            J->row_ind[nnz++] = sparsity->row_ind[p];
        }
        if (J->diagonal[j] < 0) {
            J->diagonal[j] = nnz;
            J->row_ind[nnz++] = j;
        }
        J->col_ptr[j + 1] = nnz;
    }
    return 0;
}

/* Put each column in the first group that has no other column with an element in the same row.
 * A. R. Curtis, M. J. D. Powell, J. K. Reid, "On the estimation of sparse Jacobian matrices",
 * IMA J. Appl. Math. 13 (1974). */
static int make_groups(jacobian_t* J) {
    int n = J->n, i, j, g, p, q, ret = -1;
    int nnz = J->col_ptr[n];
    int* row_ptr = (int*)calloc(n + 2, sizeof(int));
    int* col_ind = (int*)calloc(nnz, sizeof(int));
    int* group = (int*)calloc(n, sizeof(int));
    int* used = (int*)calloc(n, sizeof(int));

    J->group_ptr = (int*)calloc(n + 2, sizeof(int));
    J->group_col = (int*)calloc(n, sizeof(int));
    if (row_ptr == NULL || col_ind == NULL || group == NULL || used == NULL ||
        J->group_ptr == NULL || J->group_col == NULL) goto done;

    /* The same pattern by rows. */
    for (p = 0; p < nnz; p++) row_ptr[J->row_ind[p] + 2]++;
    for (i = 0; i < n; i++) row_ptr[i + 2] += row_ptr[i + 1];
    for (j = 0; j < n; j++) {
        for (p = J->col_ptr[j]; p < J->col_ptr[j + 1]; p++) {
            col_ind[row_ptr[J->row_ind[p] + 1]++] = j;
        }
    }

    J->n_groups = 0;
    for (j = 0; j < n; j++) {
        for (p = J->col_ptr[j]; p < J->col_ptr[j + 1]; p++) {
            i = J->row_ind[p];
            for (q = row_ptr[i]; q < row_ptr[i + 1] && col_ind[q] < j; q++) {
                used[group[col_ind[q]]] = j + 1;
            }
        }
        for (g = 0; used[g] == j + 1; g++);
        group[j] = g;
        if (g == J->n_groups) J->n_groups++;
    }

    for (j = 0; j < n; j++) J->group_ptr[group[j] + 2]++;
    for (g = 0; g < J->n_groups; g++) J->group_ptr[g + 2] += J->group_ptr[g + 1];
    for (j = 0; j < n; j++) J->group_col[J->group_ptr[group[j] + 1]++] = j;
    ret = 0;

done:
    free(row_ptr);
    free(col_ind);
    free(group);
    free(used);
    return ret;
}

/* Change the states of the columns first to last - 1 of group_col, all at once. sign is 1 or -1. */
static void perturb(const jacobian_t* J, int first, int last, int sign, double* x) {
    int q;
    for (q = first; q < last; q++) x[J->group_col[q]] += sign * J->increment[J->group_col[q]];
}

/* Compute these columns from the derivatives f, and restore x. */
static void finish_columns(jacobian_t* J, int first, int last, int sign, double* x, const double* f) {
    int p, q;
    for (q = first; q < last; q++) {
        int j = J->group_col[q];
        double factor = 1.0 / J->increment[j];
        x[j] = J->states[j];
        if (f == NULL) continue;
        for (p = J->col_ptr[j]; p < J->col_ptr[j + 1]; p++) {
            double change = f[J->row_ind[p]] - J->derivatives[J->row_ind[p]];
            J->jacobian[p] = (sign > 0 ? change : -change) * factor;
        }
    }
}

/* Evaluate these columns in the calling thread. */
static int evaluate_columns(CVodeMem cv_mem, jacobian_t* J, int first, int last, int sign, N_Vector y,
                            N_Vector work) {
    int ret;
    if (J->is_saved) J->problem->parallel->restore(J->problem->parallel->data);
    perturb(J, first, last, sign, NV_DATA_S(y));
    ret = cv_mem->cv_f(cv_mem->cv_tn, y, work, cv_mem->cv_user_data);
    finish_columns(J, first, last, sign, NV_DATA_S(y), ret == 0 ? NV_DATA_S(work) : NULL);
    return ret;
}

/* Evaluate the columns of a group in the calling thread. A state can be at the limit of what the model accepts. Then
 * the evaluation fails, and the state has to be changed in the other direction, as in CVODE's own dense solver (this
 * is one of the changes in our copy of it). Others in the group may need the first direction, so do each on its own. */
static int evaluate_group(CVodeMem cv_mem, jacobian_t* J, int g, N_Vector y, N_Vector work) {
    int first = J->group_ptr[g], last = J->group_ptr[g + 1], q;
    int ret = evaluate_columns(cv_mem, J, first, last, 1, y, work);

    if (ret == 0) return 0;
    for (q = first; q < last; q++) {
        if (last - first > 1) ret = evaluate_columns(cv_mem, J, q, q + 1, 1, y, work);
        if (ret != 0) ret = evaluate_columns(cv_mem, J, q, q + 1, -1, y, work);
        if (ret != 0) return ret;
    }
    return 0;
}

/* The part of the Jacobian that a thread does. The calling thread uses the model itself, and the others copies of it.
 * All evaluations start from the same state, so it does not matter for the result which thread does them. */
static void evaluate_part(void* data, int thread) {
    jacobian_t* J = (jacobian_t*)data;
    const jmi_ode_parallel_t* parallel = J->problem->parallel;
    double* x = J->thread_work + 2 * (size_t)J->n * thread;
    double* f = x + J->n;
    int g, first, last, failed;

    if (thread > 0) memcpy(x, J->states, J->n * sizeof(double));
    for (g = J->first_group; g < J->n_groups; g++) {
        if ((J->n_groups - 1 - g) % J->n_threads != thread) continue;
        first = J->group_ptr[g];
        last = J->group_ptr[g + 1];
        if (thread == 0) {
            failed = evaluate_columns(J->cv_mem, J, first, last, 1, J->y, J->work) != 0;
        } else {
            perturb(J, first, last, 1, x);
            failed = parallel->rhs_func(parallel->data, thread - 1, x, f) != 0;
            finish_columns(J, first, last, 1, x, failed ? NULL : f);
        }
        J->group_failed[g] = (char)failed;
    }
}

/* Evaluate the Jacobian with J->n_threads threads. The groups that fail have to be done again. */
static int evaluate_in_parallel(jacobian_t* J) {
    const jmi_ode_parallel_t* parallel = J->problem->parallel;

    if (J->threads == NULL) {
        J->threads = jmi_threads_new(J->n_threads);
        if (J->threads == NULL) return -1;
        J->thread_work = (double*)calloc(2 * (size_t)J->n * jmi_threads_count(J->threads), sizeof(double));
        J->group_failed = (char*)calloc(J->n_groups, sizeof(char));
    }
    /* The system may have refused to create some. */
    if (jmi_threads_count(J->threads) < J->n_threads) J->n_threads = jmi_threads_count(J->threads);
    if (J->thread_work == NULL || J->group_failed == NULL || J->n_threads < 2) return -1;
    /* The copies get the state that the model has now. */
    if (J->is_saved) parallel->restore(parallel->data);
    if (parallel->prepare(parallel->data, J->n_threads - 1) != J->n_threads - 1) return -1;
    if (jmi_threads_run(J->threads, J->n_threads, evaluate_part, J) != 0) return -1;
    return 0;
}

/* Find out how many threads can be used. */
static void init_threads(jacobian_t* J) {
    const jmi_ode_parallel_t* parallel = J->problem->parallel;

    J->n_best = 1;
    if (parallel == NULL || J->n_groups < 2) return;
    J->n_best = parallel->n_threads > 0 ? parallel->n_threads : jmi_threads_available();
    if (J->n_best > J->n_groups) J->n_best = J->n_groups;
    if (parallel->n_threads > 0 || J->n_best == 1) return;
    J->is_measuring = 1;
}

/* Take the time of a Jacobian with J->n_threads threads into account, and choose the number for the next one. All of
 * them first, then half of them, and so on, until that is slower. */
static void measured(jacobian_t* J, double time) {
    if (J->is_repeated && J->time_last < time) time = J->time_last;
    J->time_last = time;
    J->is_repeated = !J->is_repeated && time < MIN_TIME_TO_MEASURE;
    if (J->is_repeated) return;

    if (J->time_best == 0 || time < MIN_GAIN_TWICE * J->time_best) {
        J->n_best = J->n_threads;
        J->time_best = time;
        J->n_threads /= 2;
    } else {
        J->n_threads = 1;
    }
    if (J->n_threads < 2) {
        J->is_measuring = 0;
        if (J->time_best * MIN_GAIN_ONE > J->time_one) J->n_best = 1;
        J->n_threads = J->n_best;
        if (J->n_best == 1) {
            jmi_threads_delete(J->threads);
            J->threads = NULL;
        }
    }
}

/* Evaluate all groups. */
static int evaluate_groups(CVodeMem cv_mem, jacobian_t* J, N_Vector y, N_Vector work, int can_use_threads) {
    int g, ret, in_parallel, is_first = J->n_threads == 0;
    double start = 0;

    J->first_group = 0;
    if (is_first) {
        init_threads(J);
        /* The first Jacobian is not measured, because it also creates the threads. */
        for (g = 0; J->is_measuring && g < 2; g++) {
            double time = jmi_threads_clock();
            ret = evaluate_group(cv_mem, J, g, y, work);
            if (ret != 0) return ret;
            time = (jmi_threads_clock() - time) * J->n_groups;
            if (g == 0 || time < J->time_one) J->time_one = time;
            J->first_group = g + 1;
        }
        if (J->is_measuring && J->time_one < MIN_TIME_FOR_THREADS) {
            J->is_measuring = 0;
            J->n_best = 1;
        }
        J->n_threads = J->n_best;
    }

    if (J->is_measuring) start = jmi_threads_clock();
    in_parallel = can_use_threads && J->n_threads > 1 && evaluate_in_parallel(J) == 0;
    for (g = J->first_group; g < J->n_groups; g++) {
        /* Also if it failed in another thread, for the messages, and to be sure. */
        if (in_parallel && !J->group_failed[g]) continue;
        ret = evaluate_group(cv_mem, J, g, y, work);
        if (ret != 0) return ret;
    }
    if (J->is_measuring && !is_first) measured(J, jmi_threads_clock() - start);
    return 0;
}

static int evaluate_jacobian(CVodeMem cv_mem, jacobian_t* J, N_Vector y, N_Vector fy, N_Vector work) {
    const jmi_ode_parallel_t* parallel = J->problem->parallel;
    double* x = NV_DATA_S(y);
    double* weight = NV_DATA_S(cv_mem->cv_ewt);
    double root = sqrt(cv_mem->cv_uround);
    double norm = N_VWrmsNorm(fy, cv_mem->cv_ewt);
    double smallest = norm != 0 ?
        MIN_INCREMENT_FACTOR * fabs(cv_mem->cv_h) * cv_mem->cv_uround * J->n * norm : 1.0;
    int j, ret, can_use_threads = parallel != NULL;

    memcpy(J->states, x, J->n * sizeof(double));
    J->derivatives = NV_DATA_S(fy);
    J->cv_mem = cv_mem;
    J->y = y;
    J->work = work;
    for (j = 0; j < J->n; j++) {
        double inc = root * fabs(x[j]);
        J->increment[j] = inc < smallest / weight[j] ? smallest / weight[j] : inc;
    }

    J->is_saved = 0;
    if (parallel != NULL && parallel->save != NULL) {
        J->is_saved = parallel->save(parallel->data) == 0;
        can_use_threads = J->is_saved;
    }
    ret = evaluate_groups(cv_mem, J, y, work, can_use_threads);
    /* The next step starts from the same state too, and not from the last perturbation. */
    if (J->is_saved) parallel->restore(parallel->data);
    return ret;
}

static int jacobian_init(CVodeMem cv_mem) {
    jacobian_t* J = (jacobian_t*)cv_mem->cv_lmem;
    J->step_of_jacobian = 0;
    J->n_jacobians = 0;
    return 0;
}

static int jacobian_setup(CVodeMem cv_mem, int convfail, N_Vector y, N_Vector fy,
                          booleantype* is_current, N_Vector work, N_Vector unused2, N_Vector unused3) {
    jacobian_t* J = (jacobian_t*)cv_mem->cv_lmem;
    double gamma = cv_mem->cv_gamma;
    double change = fabs(gamma / cv_mem->cv_gammap - 1);
    int j, p, ret;

    *is_current = cv_mem->cv_nst == 0 || cv_mem->cv_nst > J->step_of_jacobian + MAX_STEPS_WITH_JACOBIAN ||
        (convfail == CV_FAIL_BAD_J && change < MAX_GAMMA_CHANGE) || convfail == CV_FAIL_OTHER;
    if (*is_current) {
        J->step_of_jacobian = cv_mem->cv_nst;
        J->n_jacobians++;
        ret = evaluate_jacobian(cv_mem, J, y, fy, work);
        if (ret != 0) return ret;
    }

    if (J->dense != NULL) {
        SetToZero(J->dense);
        for (j = 0; j < J->n; j++) {
            for (p = J->col_ptr[j]; p < J->col_ptr[j + 1]; p++) {
                DENSE_ELEM(J->dense, J->row_ind[p], j) = -gamma * J->jacobian[p];
            }
        }
        AddIdentity(J->dense);
        return DenseGETRF(J->dense, J->dense_pivots) > 0 ? 1 : 0;
    }
    for (p = 0; p < J->col_ptr[J->n]; p++) J->matrix[p] = -gamma * J->jacobian[p];
    for (j = 0; j < J->n; j++) J->matrix[J->diagonal[j]] += 1.0;
    return jmi_sparse_lu_factorize(J->lu, J->matrix);
}

static int jacobian_solve(CVodeMem cv_mem, N_Vector b, N_Vector weight, N_Vector y, N_Vector fy) {
    jacobian_t* J = (jacobian_t*)cv_mem->cv_lmem;

    if (J->dense != NULL) {
        DenseGETRS(J->dense, J->dense_pivots, NV_DATA_S(b));
    } else {
        jmi_sparse_lu_solve(J->lu, NV_DATA_S(b));
    }
    /* The factorisation is for an older value of gamma. */
    if (cv_mem->cv_lmm == CV_BDF && cv_mem->cv_gamrat != 1.0) {
        N_VScale(2.0 / (1.0 + cv_mem->cv_gamrat), b, b);
    }
    return 0;
}

static int jacobian_free(CVodeMem cv_mem) {
    jacobian_delete((jacobian_t*)cv_mem->cv_lmem);
    cv_mem->cv_lmem = NULL;
    return 0;
}

int jmi_ode_jacobian_attach(void* cvode_mem, jmi_ode_problem_t* problem,
                            jmi_ode_linear_solver_t linear_solver) {
    CVodeMem cv_mem = (CVodeMem)cvode_mem;
    const jmi_ode_sparsity_t* sparsity = problem->sparsity;
    int n = (int)problem->sizes.states;
    double dense_operations = (double)n * n * n / 3;
    int is_known = sparsity != NULL && sparsity->col_ptr != NULL;
    jacobian_t* J;

    if (linear_solver == JMI_ODE_LINEAR_SOLVER_DENSE || n == 0) return 0;
    /* Without the structure, CVODE's own solver does the same as this, but with one thread. */
    if (!is_known && (problem->parallel == NULL || n > MAX_DENSE_STATES)) return 0;
    J = (jacobian_t*)calloc(1, sizeof(jacobian_t));
    if (J == NULL) return -1;
    J->n = n;
    J->problem = problem;
    if (copy_pattern(J, sparsity) || make_groups(J)) goto failed;
    J->jacobian = (double*)calloc(J->col_ptr[n], sizeof(double));
    J->matrix = (double*)calloc(J->col_ptr[n], sizeof(double));
    J->increment = (double*)calloc(n, sizeof(double));
    J->states = (double*)calloc(n, sizeof(double));
    if (is_known) J->lu = jmi_sparse_lu_new(n, J->col_ptr, J->row_ind);
    if (J->jacobian == NULL || J->matrix == NULL || J->increment == NULL || J->states == NULL ||
        (is_known && J->lu == NULL)) goto failed;

    if (!is_known || (linear_solver != JMI_ODE_LINEAR_SOLVER_SPARSE &&
        SPARSE_OPERATION_COST * jmi_sparse_lu_operations(J->lu) > dense_operations)) {
        if (J->n_groups == n && problem->parallel == NULL) {
            jacobian_delete(J);
            return 0;
        }
        jmi_sparse_lu_delete(J->lu);
        J->lu = NULL;
        J->dense = NewDenseMat(n, n);
        J->dense_pivots = NewLintArray(n);
        if (J->dense == NULL || J->dense_pivots == NULL) goto failed;
    }

    jmi_log_node(problem->log, logInfo, "OdeJacobian", "The Jacobian of the <states: %d> has <elements: %d> "
                 "and takes <evaluations: %d>. The linear solver is <solver: %s>.",
                 n, J->col_ptr[n], J->n_groups, J->dense != NULL ? "dense" : "sparse");

    if (cv_mem->cv_lfree != NULL) cv_mem->cv_lfree(cv_mem);
    cv_mem->cv_linit = jacobian_init;
    cv_mem->cv_lsetup = jacobian_setup;
    cv_mem->cv_lsolve = jacobian_solve;
    cv_mem->cv_lfree = jacobian_free;
    cv_mem->cv_lmem = J;
    cv_mem->cv_setupNonNull = TRUE;
    return 1;

failed:
    jacobian_delete(J);
    return -1;
}

#endif

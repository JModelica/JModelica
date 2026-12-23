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
    double* increment;  /* The reciprocal of the perturbation of each state. */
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
    jmi_sparse_lu_delete(J->lu);
    if (J->dense != NULL) DestroyMat(J->dense);
    if (J->dense_pivots != NULL) DestroyArray(J->dense_pivots);
    free(J);
}

/* Copy the pattern and add the diagonal. */
static int copy_pattern(jacobian_t* J, const jmi_ode_sparsity_t* sparsity) {
    int n = J->n, j, p, nnz = 0;

    J->col_ptr = (int*)calloc(n + 1, sizeof(int));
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

static int evaluate_jacobian(CVodeMem cv_mem, jacobian_t* J, N_Vector y, N_Vector fy, N_Vector work) {
    double* x = NV_DATA_S(y);
    double* f0 = NV_DATA_S(fy);
    double* f = NV_DATA_S(work);
    double* weight = NV_DATA_S(cv_mem->cv_ewt);
    double root = sqrt(cv_mem->cv_uround);
    double norm = N_VWrmsNorm(fy, cv_mem->cv_ewt);
    double smallest = norm != 0 ?
        MIN_INCREMENT_FACTOR * fabs(cv_mem->cv_h) * cv_mem->cv_uround * J->n * norm : 1.0;
    int g, p, q, ret = 0;

    for (g = 0; g < J->n_groups && ret == 0; g++) {
        double* saved = J->matrix; /* Is computed after this, and has room for a value for each state. */
        for (q = J->group_ptr[g]; q < J->group_ptr[g + 1]; q++) {
            int j = J->group_col[q];
            double inc = root * fabs(x[j]);
            if (inc < smallest / weight[j]) inc = smallest / weight[j];
            saved[j] = x[j];
            x[j] += inc;
            J->increment[j] = 1.0 / inc;
        }
        ret = cv_mem->cv_f(cv_mem->cv_tn, y, work, cv_mem->cv_user_data);
        for (q = J->group_ptr[g]; q < J->group_ptr[g + 1]; q++) {
            int j = J->group_col[q];
            x[j] = saved[j];
            if (ret == 0) {
                for (p = J->col_ptr[j]; p < J->col_ptr[j + 1]; p++) {
                    J->jacobian[p] = (f[J->row_ind[p]] - f0[J->row_ind[p]]) * J->increment[j];
                }
            }
        }
    }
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
    jacobian_t* J;

    if (linear_solver == JMI_ODE_LINEAR_SOLVER_DENSE || n == 0 || sparsity == NULL || sparsity->col_ptr == NULL) {
        return 0;
    }
    J = (jacobian_t*)calloc(1, sizeof(jacobian_t));
    if (J == NULL) return -1;
    J->n = n;
    J->problem = problem;
    if (copy_pattern(J, sparsity) || make_groups(J)) goto failed;
    J->jacobian = (double*)calloc(J->col_ptr[n], sizeof(double));
    J->matrix = (double*)calloc(J->col_ptr[n], sizeof(double));
    J->increment = (double*)calloc(n, sizeof(double));
    J->lu = jmi_sparse_lu_new(n, J->col_ptr, J->row_ind);
    if (J->jacobian == NULL || J->matrix == NULL || J->increment == NULL || J->lu == NULL) goto failed;

    if (linear_solver != JMI_ODE_LINEAR_SOLVER_SPARSE &&
        SPARSE_OPERATION_COST * jmi_sparse_lu_operations(J->lu) > dense_operations) {
        if (J->n_groups == n) {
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

/*
    Copyright (C) 2017 Modelon AB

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

/*
 * jmi_ode_solver_test.c tests of the ODE solver and of the sparse LU factorisation it uses.
 */

#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <math.h>

#include "jmi_ode_problem.h"
#include "jmi_ode_solver.h"
#include "jmi_sparse_lu.h"
#include "jmi_threads.h"

#define ABS_MACRO(X) ((X) > 0 ? (X): -(X))

static void assert_true(int should_be_true, char* message) {
    if (!should_be_true) {
        fprintf(stderr, "%s\n", message);
        exit(EXIT_FAILURE);
    }
}


static void emit_log(jmi_callbacks_t* c, jmi_log_category_t category, jmi_log_category_t severest_category, char* message) {
    printf("[%s] %s", jmi_callback_log_category_to_string(category), message);
}

static int is_log_category_emitted (jmi_callbacks_t* c, jmi_log_category_t category) {
    return 1;
}

static void jmi_free_default_callbacks(jmi_callbacks_t* cb) {
    free(cb);
}

static jmi_callbacks_t* jmi_get_default_callbacks(void) {
    jmi_callbacks_t* cb = (jmi_callbacks_t*)calloc(1, sizeof(jmi_callbacks_t));
    
    cb->log_options.logging_on_flag = 1;
    cb->log_options.log_level = 5;
    cb->log_options.copy_log_to_file_flag = 1;
    cb->emit_log = emit_log;
    cb->is_log_category_emitted = is_log_category_emitted;

    cb->allocate_memory = calloc;
    cb->free_memory = free;
    cb->model_name = "test";
    cb->instance_name = "test_instance"; 
    return cb;
}

jmi_real_t k = -5.0;

int simple_rhs(jmi_real_t t, jmi_real_t* y, jmi_real_t* rhs, jmi_ode_sizes_t sizes, void* problme_data) {
    assert_true(sizes.states == 1, "assuming 1 state");
    
    rhs[0] = k * y[0];
    return 0;
}

static void test_ode_solver_basic(void) {
    jmi_ode_sizes_t sizes;
    jmi_ode_callbacks_t ode_callbacks = jmi_ode_problem_default_callbacks();
    jmi_ode_solver_options_t ode_options = jmi_ode_solver_default_options();
    jmi_ode_problem_t* ode_problem;
    jmi_ode_solver_t* ode_solver;
    jmi_log_t* log;
    jmi_callbacks_t* cb;
    jmi_ode_status_t ret;
    
    /* Setup callbacks and log */
    cb = jmi_get_default_callbacks();
    log = jmi_log_init(cb);
    
    /* Setup ode problem */
    ode_callbacks.rhs_func = simple_rhs;
    sizes.states = 1;
    sizes.event_indicators = 0;
    ode_problem = jmi_new_ode_problem(cb, NULL, ode_callbacks, sizes, log);
    /* Setup initial conditons and nominals */
    ode_problem->time = 0.0;         /* t_0 := 0.0 */
    ode_problem->states[0] = 1.0;    /* x_0 := 1.0 */
    ode_problem->nominals[0] = 1.0;
    
    /* Setup solver and solve ode */
    ode_solver = jmi_new_ode_solver(ode_problem, ode_options);
    ret = jmi_ode_solver_solve(ode_solver, 1.0);
    assert_true(ret == JMI_ODE_OK, "solver expected to return ok");
    /* Should be true: x = e^-5 */
    assert_true(ABS_MACRO(ode_problem->states[0] - 0.006737946999085) < 1e-4,
        "solver did not return correct value");
    
    /* Cleanup */
    jmi_free_ode_solver(ode_solver);
    jmi_free_ode_problem(ode_problem);
    jmi_log_delete(log);
    jmi_free_default_callbacks(cb);
}

/* ---------------------------------------- The sparse LU factorisation ---------------------------------------- */

#define MAX_N 60

static double random_number(void) {
    static unsigned int seed = 1;
    seed = seed * 1103515245u + 12345u;
    return (double)((seed >> 16) & 0x7fff) / 0x8000;
}

static void assert_solves(jmi_sparse_lu_t* lu, int n, const int* col_ptr, const int* row_ind, const double* values) {
    double x[MAX_N], b[MAX_N];
    int j, p;

    memset(b, 0, sizeof(b));
    for (j = 0; j < n; j++) {
        x[j] = 1 + random_number();
        for (p = col_ptr[j]; p < col_ptr[j + 1]; p++) b[row_ind[p]] += values[p] * x[j];
    }
    jmi_sparse_lu_solve(lu, b);
    for (j = 0; j < n; j++) assert_true(ABS_MACRO(b[j] - x[j]) < 1e-9, "wrong solution of a sparse system");
}

/* A random matrix that is regular because one element of each row and column is larger than the sum of the
 * others in its column. If 'shift' is not zero, these are not on the diagonal. */
static void random_values(int n, int shift, const int* col_ptr, const int* row_ind, double* values) {
    int j, p;
    for (j = 0; j < n; j++) {
        for (p = col_ptr[j]; p < col_ptr[j + 1]; p++) {
            values[p] = row_ind[p] == (j + shift) % n ? n + random_number() : 2 * random_number() - 1;
        }
    }
}

static void test_sparse_lu(void) {
    int col_ptr[MAX_N + 1], row_ind[MAX_N * MAX_N];
    double values[MAX_N * MAX_N];
    int n, i, j, k, p, shift;

    for (k = 0; k < 400; k++) {
        double density = random_number() * random_number();
        jmi_sparse_lu_t* lu;

        n = 1 + (int)(random_number() * MAX_N);
        shift = k % 3 == 0 ? 0 : (int)(random_number() * n);
        col_ptr[0] = 0;
        for (j = 0; j < n; j++) {
            p = col_ptr[j];
            for (i = 0; i < n; i++) {
                if (i == j || i == (j + shift) % n || random_number() < density) row_ind[p++] = i;
            }
            col_ptr[j + 1] = p;
        }
        lu = jmi_sparse_lu_new(n, col_ptr, row_ind);
        assert_true(lu != NULL, "failed to create the sparse solver");

        random_values(n, shift, col_ptr, row_ind, values);
        assert_true(jmi_sparse_lu_factorize(lu, values) == 0, "failed to factorise");
        assert_solves(lu, n, col_ptr, row_ind, values);

        /* Close to the last one, so with the same pivots. */
        for (p = 0; p < col_ptr[n]; p++) values[p] *= 1 + 0.01 * random_number();
        assert_true(jmi_sparse_lu_factorize(lu, values) == 0, "failed to factorise again");
        assert_solves(lu, n, col_ptr, row_ind, values);

        /* Needs other pivots. */
        random_values(n, 0, col_ptr, row_ind, values);
        assert_true(jmi_sparse_lu_factorize(lu, values) == 0, "failed to factorise with new pivots");
        assert_solves(lu, n, col_ptr, row_ind, values);

        /* Fails, and works again after that. */
        values[col_ptr[n / 2]] = sqrt(-1.0);
        assert_true(jmi_sparse_lu_factorize(lu, values) > 0, "factorised a matrix with a NaN");
        for (p = col_ptr[n / 2]; p < col_ptr[n / 2 + 1]; p++) values[p] = 0;
        assert_true(jmi_sparse_lu_factorize(lu, values) > 0, "factorised a singular matrix");
        random_values(n, shift, col_ptr, row_ind, values);
        assert_true(jmi_sparse_lu_factorize(lu, values) == 0, "failed to factorise after a failure");
        assert_solves(lu, n, col_ptr, row_ind, values);

        jmi_sparse_lu_delete(lu);
    }
}

/* Two equal rows, which is not visible in the pattern. */
static void test_sparse_lu_singular(void) {
    int col_ptr[] = { 0, 2, 4 };
    int row_ind[] = { 0, 1, 0, 1 };
    double values[] = { 1, 1, 2, 2 };
    jmi_sparse_lu_t* lu = jmi_sparse_lu_new(2, col_ptr, row_ind);
    assert_true(jmi_sparse_lu_factorize(lu, values) > 0, "factorised a singular matrix");
    jmi_sparse_lu_delete(lu);
}

/* ------------------------------- The sparse Jacobian of the CVode solver ------------------------------- */

#define N_CELLS 80

static jmi_callbacks_t* get_quiet_callbacks(void) {
    jmi_callbacks_t* cb = jmi_get_default_callbacks();
    cb->log_options.log_level = 0;
    cb->log_options.logging_on_flag = 0;
    cb->log_options.copy_log_to_file_flag = 0;
    return cb;
}

/* Where the iterations of the model start: with the solution of the last evaluation in the same thread. The first one is
 * for the thread that calls the solver. */
static int has_memory;
static double memory[N_CELLS + 1][N_CELLS];
static double saved_memory[N_CELLS];

static int n_rhs;
static double last_time;     /* Of the last evaluation. That is not the time of the problem, which is the last step. */

/* Heat conduction with a reaction. Fails for values that the solution does not have. */
static int chain(jmi_real_t t, const jmi_real_t* y, jmi_real_t* rhs, double* w) {
    int i;
    for (i = 0; i < N_CELLS; i++) {
        double left = i > 0 ? y[i - 1] : 1 + sin(t);
        double right = i < N_CELLS - 1 ? y[i + 1] : 0;
        if (y[i] < -1) return 1;
        rhs[i] = 2000 * (left - 2 * y[i] + right) - y[i] * y[i] * y[i];
        if (has_memory) {
            /* Solve w + w^3 = y, not very accurately. */
            double residual = w[i] + w[i] * w[i] * w[i] - y[i];
            while (ABS_MACRO(residual) > 1e-7) {
                w[i] -= residual / (1 + 3 * w[i] * w[i]);
                residual = w[i] + w[i] * w[i] * w[i] - y[i];
            }
            rhs[i] -= w[i];
        }
    }
    return 0;
}

/* All states depend on the first one, so that the matrix fills up without a good order. */
static int arrow(jmi_real_t t, const jmi_real_t* y, jmi_real_t* rhs) {
    int i;
    rhs[0] = -y[0];
    for (i = 1; i < N_CELLS; i++) {
        rhs[0] += (y[i] - y[0]) / N_CELLS;
        rhs[i] = 100 * i * (y[0] - y[i]);
    }
    return 0;
}

static int chain_rhs(jmi_real_t t, jmi_real_t* y, jmi_real_t* rhs, jmi_ode_sizes_t sizes, void* problem_data) {
    n_rhs++;
    last_time = t;
    return chain(t, y, rhs, memory[0]);
}

static int arrow_rhs(jmi_real_t t, jmi_real_t* y, jmi_real_t* rhs, jmi_ode_sizes_t sizes, void* problem_data) {
    n_rhs++;
    last_time = t;
    return arrow(t, y, rhs);
}

#define MAX_THREADS 7

typedef struct {
    int is_chain;
    int refuses;                /* If nothing can be evaluated in threads. */
    int fails;                  /* If some evaluations fail. */
    int saves;                  /* If the evaluations for a Jacobian all start from the same memory. */
    int n_rhs[N_CELLS];         /* Of each thread. There are not more than groups of states. */
    double time;
} threads_data_t;

static int prepare_threads(void* data, int n) {
    threads_data_t* d = (threads_data_t*)data;
    assert_true(n <= N_CELLS, "too many threads");
    d->time = last_time;
    return d->refuses ? 0 : n;
}

static int save_memory(void* data) {
    memcpy(saved_memory, memory[0], sizeof(saved_memory));
    return 0;
}

static void restore_memory(void* data) {
    memcpy(memory[0], saved_memory, sizeof(saved_memory));
}

static int thread_rhs(void* data, int i, const jmi_real_t* y, jmi_real_t* rhs) {
    threads_data_t* d = (threads_data_t*)data;
    if (d->saves) memcpy(memory[i + 1], saved_memory, sizeof(saved_memory));
    if (d->n_rhs[i]++ % 3 == 1 && d->fails) {
        rhs[0] = 1e10;
        return 1;
    }
    return d->is_chain ? chain(d->time, y, rhs, memory[i + 1]) : arrow(d->time, y, rhs);
}

/* What the next problem uses. */
static int n_threads = 1;
static threads_data_t threads_data;

static void add_element(int* n_elements, jmi_int_t* row_ind, int row) {
    if (row >= 0 && row < N_CELLS) row_ind[(*n_elements)++] = row;
}

static void solve_sparse_problem(int is_chain, int with_sparsity, jmi_ode_linear_solver_t linear_solver, double* result) {
    jmi_ode_sizes_t sizes;
    jmi_ode_callbacks_t ode_callbacks = jmi_ode_problem_default_callbacks();
    jmi_ode_solver_options_t ode_options = jmi_ode_solver_default_options();
    jmi_callbacks_t* cb = get_quiet_callbacks();
    jmi_log_t* log = jmi_log_init(cb);
    jmi_int_t col_ptr[N_CELLS + 1], row_ind[3 * N_CELLS];
    jmi_ode_sparsity_t sparsity;
    jmi_ode_parallel_t parallel;
    jmi_ode_problem_t* ode_problem;
    jmi_ode_solver_t* ode_solver;
    int i, step, n_elements = 0;

    col_ptr[0] = 0;
    for (i = 0; i < N_CELLS; i++) {
        if (is_chain) {
            add_element(&n_elements, row_ind, i - 1);
            add_element(&n_elements, row_ind, i);
            add_element(&n_elements, row_ind, i + 1);
        } else if (i == 0) {
            int row;
            for (row = 0; row < N_CELLS; row++) add_element(&n_elements, row_ind, row);
        } else {
            add_element(&n_elements, row_ind, 0);
            add_element(&n_elements, row_ind, i);
        }
        col_ptr[i + 1] = n_elements;
    }
    sparsity.col_ptr = with_sparsity ? col_ptr : NULL;
    sparsity.row_ind = row_ind;

    ode_callbacks.rhs_func = is_chain ? chain_rhs : arrow_rhs;
    sizes.states = N_CELLS;
    sizes.event_indicators = 0;
    ode_problem = jmi_new_ode_problem(cb, NULL, ode_callbacks, sizes, log);
    ode_problem->sparsity = &sparsity;
    memset(&parallel, 0, sizeof(parallel));
    memset(threads_data.n_rhs, 0, sizeof(threads_data.n_rhs));
    threads_data.is_chain = is_chain;
    parallel.data = &threads_data;
    parallel.n_threads = n_threads;
    parallel.prepare = prepare_threads;
    parallel.rhs_func = thread_rhs;
    if (threads_data.saves) {
        parallel.save = save_memory;
        parallel.restore = restore_memory;
    }
    memset(memory, 0, sizeof(memory));
    if (n_threads != 1 || has_memory) ode_problem->parallel = &parallel;
    ode_problem->time = 0.0;
    for (i = 0; i < N_CELLS; i++) {
        ode_problem->states[i] = is_chain ? 0.0 : 1.0 + i;
        ode_problem->nominals[i] = 1.0;
    }
    ode_options.cvode_options.rel_tol = 1e-8;
    ode_options.cvode_options.linear_solver = linear_solver;
    ode_solver = jmi_new_ode_solver(ode_problem, ode_options);
    assert_true(ode_solver != NULL, "failed to create the solver");

    n_rhs = 0;
    for (step = 1; step <= 5; step++) {
        assert_true(jmi_ode_solver_solve(ode_solver, 0.2 * step) == JMI_ODE_OK, "solver expected to return ok");
    }
    memcpy(result, ode_problem->states, N_CELLS * sizeof(double));

    jmi_free_ode_solver(ode_solver);
    jmi_free_ode_problem(ode_problem);
    jmi_log_delete(log);
    jmi_free_default_callbacks(cb);
}

static void test_sparse_jacobian(int is_chain) {
    double dense[N_CELLS], sparse[N_CELLS];
    int n_rhs_dense, i, k;

    solve_sparse_problem(is_chain, 1, JMI_ODE_LINEAR_SOLVER_DENSE, dense);
    n_rhs_dense = n_rhs;
    for (k = 0; k < 3; k++) {
        /* The last one does not know the structure, and uses the dense solver. */
        solve_sparse_problem(is_chain, k < 2, k == 0 ? JMI_ODE_LINEAR_SOLVER_AUTO : JMI_ODE_LINEAR_SOLVER_SPARSE, sparse);
        for (i = 0; i < N_CELLS; i++) {
            assert_true(ABS_MACRO(sparse[i] - dense[i]) < 1e-6 * (1 + ABS_MACRO(dense[i])),
                "the solution with a sparse Jacobian is not the same");
        }
        printf("\n%d evaluations with a dense Jacobian, %d with option %d\n", n_rhs_dense, n_rhs, k);
        if (k < 2 && is_chain) {
            assert_true(4 * n_rhs < 3 * n_rhs_dense, "the sparse Jacobian does not need fewer evaluations");
        }
        if (k == 2) assert_true(n_rhs == n_rhs_dense, "expected the dense solver for an unknown structure");
    }
}

/* ---------------------------------------- The threads ---------------------------------------- */

static void count_job(void* data, int thread) {
    ((int*)data)[thread]++;
}

static void test_threads(void) {
    int counts[MAX_THREADS], n, i, k;

    assert_true(jmi_threads_available() >= 1, "expected a processor");
    for (n = 1; n <= MAX_THREADS; n++) {
        jmi_threads_t* threads = jmi_threads_new(n);

        assert_true(threads != NULL && jmi_threads_count(threads) == n, "failed to create the threads");
        memset(counts, 0, sizeof(counts));
        /* Fewer than there are, and all of them. */
        for (k = 0; k < 1000; k++) {
            assert_true(jmi_threads_run(threads, 1 + k % n, count_job, counts) == 0, "failed to run a job");
        }
        for (i = 0, k = 0; i < n; i++) {
            int expected = 0;
            for (k = 0; k < 1000; k++) expected += i < 1 + k % n;
            assert_true(counts[i] == expected, "a thread did not run each job once");
        }
        jmi_threads_delete(threads);
    }
}

/* The same steps and results, to the last bit, as with one thread. */
static void test_parallel_jacobian(int is_chain, int with_sparsity) {
    static const int numbers[] = { 2, 3, MAX_THREADS, 0 };
    double serial[N_CELLS], result[N_CELLS];
    int n_rhs_serial, k, i;
    /* CVODE's own dense Jacobian does not use the same increments to the last bit, so compare with a
     * parallel one that refuses to use the threads. */
    n_threads = 2;
    threads_data.refuses = 1;
    solve_sparse_problem(is_chain, with_sparsity, JMI_ODE_LINEAR_SOLVER_AUTO, serial);
    threads_data.refuses = 0;
    n_rhs_serial = n_rhs;
    for (k = 0; k < 8; k++) {
        int n_in_threads = 0;
        n_threads = numbers[k % 4];
        threads_data.fails = k >= 4;
        solve_sparse_problem(is_chain, with_sparsity, JMI_ODE_LINEAR_SOLVER_AUTO, result);
        assert_true(memcmp(serial, result, sizeof(result)) == 0, "the solution with threads is not the same");
        for (i = 0; i < N_CELLS; i++) n_in_threads += threads_data.n_rhs[i];
        printf("%d evaluations, and %d in %d threads\n", n_rhs, n_in_threads, n_threads);
        if (n_threads > 0) {
            assert_true(n_in_threads > 0, "the threads did nothing");
            assert_true(k % 4 == 0 || threads_data.n_rhs[1] > 0, "the third thread did nothing");
            if (!threads_data.fails) {
                assert_true(n_rhs + n_in_threads == n_rhs_serial, "expected the same number of evaluations");
            }
        }
    }
    threads_data.fails = 0;
    n_threads = 1;
}

/* The solution must not depend on the number of threads either if an evaluation depends on the one before it. */
static void test_model_with_memory(void) {
    static const int numbers[] = { 2, 3, MAX_THREADS, 0, 3 };
    double serial[N_CELLS], result[N_CELLS];
    int with_sparsity, k;

    has_memory = 1;
    for (with_sparsity = 0; with_sparsity <= 1; with_sparsity++) {
        threads_data.saves = 1;
        n_threads = 1;
        solve_sparse_problem(1, with_sparsity, JMI_ODE_LINEAR_SOLVER_AUTO, serial);
        for (k = 0; k < 5; k++) {
            n_threads = numbers[k];
            threads_data.fails = k == 4;
            solve_sparse_problem(1, with_sparsity, JMI_ODE_LINEAR_SOLVER_AUTO, result);
            assert_true(memcmp(serial, result, sizeof(result)) == 0, "the solution depends on the number of threads");
        }
        threads_data.fails = 0;

        /* Otherwise this does not test anything. */
        threads_data.saves = 0;
        n_threads = 1;
        solve_sparse_problem(1, with_sparsity, JMI_ODE_LINEAR_SOLVER_AUTO, serial);
        n_threads = 3;
        solve_sparse_problem(1, with_sparsity, JMI_ODE_LINEAR_SOLVER_AUTO, result);
        assert_true(memcmp(serial, result, sizeof(result)) != 0, "the model does not depend on its memory");
    }
    has_memory = 0;
    n_threads = 1;
}

/* Works at the start only, so that no step is short enough. */
static int failing_rhs(jmi_real_t t, jmi_real_t* y, jmi_real_t* rhs, jmi_ode_sizes_t sizes, void* problem_data) {
    rhs[0] = -y[0];
    rhs[1] = -y[1];
    return t > 0 ? 1 : 0;
}

/* The first state is at the largest value that is possible, and the second one at the smallest. */
static int limited_rhs(jmi_real_t t, jmi_real_t* y, jmi_real_t* rhs, jmi_ode_sizes_t sizes, void* problem_data) {
    rhs[0] = 1 - y[0];
    rhs[1] = 1 - y[1];
    rhs[2] = -100 * y[2];
    return y[0] > 1 || y[1] < 1 ? 1 : 0;
}

static int prepare_limited(void* data, int n) {
    return n;
}

static int limited_thread_rhs(void* data, int i, const jmi_real_t* y, jmi_real_t* rhs) {
    jmi_ode_sizes_t sizes;
    jmi_real_t states[3];
    memcpy(states, y, sizeof(states));
    memset(&sizes, 0, sizeof(sizes));
    return limited_rhs(0, states, rhs, sizes, NULL);
}

/* No derivative depends on another state. The result may be NULL. */
static jmi_ode_status_t solve_small(jmi_rhs_func_t rhs_func, int n, int with_sparsity, int with_threads,
                                    jmi_ode_linear_solver_t linear_solver, double* result) {
    jmi_int_t col_ptr[] = { 0, 1, 2, 3 }, row_ind[] = { 0, 1, 2 };
    jmi_ode_parallel_t parallel;
    jmi_ode_sparsity_t sparsity;
    jmi_ode_sizes_t sizes;
    jmi_ode_callbacks_t ode_callbacks = jmi_ode_problem_default_callbacks();
    jmi_ode_solver_options_t ode_options = jmi_ode_solver_default_options();
    jmi_callbacks_t* cb = get_quiet_callbacks();
    jmi_log_t* log = jmi_log_init(cb);
    jmi_ode_problem_t* ode_problem;
    jmi_ode_solver_t* ode_solver;
    jmi_ode_status_t ret;
    int i;

    sparsity.col_ptr = with_sparsity ? col_ptr : NULL;
    sparsity.row_ind = row_ind;
    ode_callbacks.rhs_func = rhs_func;
    sizes.states = n;
    sizes.event_indicators = 0;
    ode_problem = jmi_new_ode_problem(cb, NULL, ode_callbacks, sizes, log);
    ode_problem->sparsity = &sparsity;
    memset(&parallel, 0, sizeof(parallel));
    parallel.n_threads = 2;
    parallel.prepare = prepare_limited;
    parallel.rhs_func = limited_thread_rhs;
    if (with_threads) ode_problem->parallel = &parallel;
    for (i = 0; i < n; i++) ode_problem->states[i] = ode_problem->nominals[i] = 1.0;
    ode_options.cvode_options.linear_solver = linear_solver;
    ode_solver = jmi_new_ode_solver(ode_problem, ode_options);
    ret = jmi_ode_solver_solve(ode_solver, 1.0);
    if (result != NULL) memcpy(result, ode_problem->states, n * sizeof(double));
    jmi_free_ode_solver(ode_solver);
    jmi_free_ode_problem(ode_problem);
    jmi_log_delete(log);
    jmi_free_default_callbacks(cb);
    return ret;
}

static jmi_ode_status_t solve_failing(jmi_ode_linear_solver_t linear_solver) {
    return solve_small(failing_rhs, 2, 1, 0, linear_solver, NULL);
}

/* The Jacobian needs a change of the first state in one direction, and of the second state in the other. */
static void test_limited_states(void) {
    double dense[3], result[3];
    int k, i;

    assert_true(solve_small(limited_rhs, 3, 1, 0, JMI_ODE_LINEAR_SOLVER_DENSE, dense) == JMI_ODE_OK,
                "CVODE's own solver failed at the limit of a state");
    for (k = 0; k < 4; k++) {
        /* All states are in one group if the structure is known, and else each is in its own. */
        jmi_ode_linear_solver_t linear_solver = k < 2 ? JMI_ODE_LINEAR_SOLVER_SPARSE : JMI_ODE_LINEAR_SOLVER_AUTO;
        assert_true(solve_small(limited_rhs, 3, k < 2, k % 2, linear_solver, result) == JMI_ODE_OK,
                    "failed at the limit of a state");
        for (i = 0; i < 3; i++) {
            assert_true(ABS_MACRO(result[i] - dense[i]) < 1e-6, "expected another result at the limit of a state");
        }
    }
}

static void test_failing_rhs(void) {
    jmi_ode_status_t dense = solve_failing(JMI_ODE_LINEAR_SOLVER_DENSE);
    assert_true(dense != JMI_ODE_OK, "expected a failure");
    assert_true(solve_failing(JMI_ODE_LINEAR_SOLVER_SPARSE) == dense, "expected the same failure with the sparse solver");
    assert_true(solve_failing(JMI_ODE_LINEAR_SOLVER_AUTO) == dense, "expected the same failure with the automatic choice");
}

int main(void) {
    test_ode_solver_basic();
    test_sparse_lu();
    test_sparse_lu_singular();
    test_sparse_jacobian(1);
    test_sparse_jacobian(0);
    test_failing_rhs();
    test_limited_states();
    test_threads();
    test_parallel_jacobian(1, 1);
    test_parallel_jacobian(0, 1);
    test_parallel_jacobian(1, 0);
    test_model_with_memory();

    return EXIT_SUCCESS;
}

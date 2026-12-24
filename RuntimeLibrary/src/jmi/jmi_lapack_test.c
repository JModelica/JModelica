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

/*
 * jmi_lapack_test.c tests that several threads can use BLAS and LAPACK at the same time.
 *
 * Old versions of LAPACK keep data between calls, and some compilers give large local arrays a fixed place in
 * memory, which all threads share. The matrices are large enough for the algorithms that work with blocks, because
 * those have such arrays.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "jmi_threads.h"

/* The last arguments are the lengths of the strings, which Fortran compilers add. */
extern void dgesv_(int* n, int* nrhs, double* a, int* lda, int* ipiv, double* b, int* ldb, int* info);
extern void dgbsv_(int* n, int* kl, int* ku, int* nrhs, double* ab, int* ldab, int* ipiv, double* b, int* ldb,
                   int* info);
extern void dgesvd_(const char* jobu, const char* jobvt, int* m, int* n, double* a, int* lda, double* s, double* u,
                    int* ldu, double* vt, int* ldvt, double* work, int* lwork, int* info, size_t, size_t);
extern void dgelss_(int* m, int* n, int* nrhs, double* a, int* lda, double* b, int* ldb, double* s, double* rcond,
                    int* rank, double* work, int* lwork, int* info);
extern void dgeev_(const char* jobvl, const char* jobvr, int* n, double* a, int* lda, double* wr, double* wi,
                   double* vl, int* ldvl, double* vr, int* ldvr, double* work, int* lwork, int* info, size_t, size_t);

#define N 160               /* More than 128, from where dgehrd works with blocks. */
#define BANDS 70            /* More than 64, the same for dgbtrf. */
#define LDAB (3 * BANDS + 1)
#define LWORK (80 * N)
#define N_THREADS 4
#define N_REPEATS 15
#define N_ROUTINES 5

static const char* const names[N_ROUTINES] = { "dgesv", "dgbsv", "dgesvd", "dgelss", "dgeev" };

typedef struct {
    int routine;
    double expected[N_THREADS][2 * N];
    int n_wrong[N_THREADS];
} test_t;

/* Solve a problem that depends on the seed. */
static void solve(int routine, unsigned int seed, double* result) {
    int n = N, kl = BANDS, ku = BANDS, nrhs = 1, ldab = LDAB, lwork = LWORK, ld = 1, rank, info = 0, i, j;
    double rcond = 1e-12, unused = 0;
    double* a = (double*)calloc((size_t)LDAB * N, sizeof(double));  /* LDAB is more than N. */
    double* s = (double*)calloc(N, sizeof(double));
    double* work = (double*)calloc(LWORK, sizeof(double));
    int* ipiv = (int*)calloc(N, sizeof(int));

    if (a == NULL || s == NULL || work == NULL || ipiv == NULL) exit(EXIT_FAILURE);
    memset(result, 0, 2 * N * sizeof(double));
    for (i = 0; i < (routine == 1 ? LDAB * N : N * N); i++) {
        seed = seed * 1103515245u + 12345u;
        a[i] = (double)((seed >> 16) & 0x7fff) / 0x8000 - 0.5;
    }
    for (j = 0; j < N; j++) {
        if (routine == 1) a[j * LDAB + kl + ku] += N;
        if (routine < 2 || routine == 3) result[j] = 1 + j % 7;
    }
    switch (routine) {
    case 0: dgesv_(&n, &nrhs, a, &n, ipiv, result, &n, &info); break;
    case 1: dgbsv_(&n, &kl, &ku, &nrhs, a, &ldab, ipiv, result, &n, &info); break;
    case 2: dgesvd_("N", "N", &n, &n, a, &n, result, &unused, &ld, &unused, &ld, work, &lwork, &info, 1, 1); break;
    case 3: dgelss_(&n, &n, &nrhs, a, &n, result, &n, s, &rcond, &rank, work, &lwork, &info); break;
    case 4: dgeev_("N", "N", &n, a, &n, result, result + N, &unused, &ld, &unused, &ld, work, &lwork, &info, 1, 1);
    }
    if (info != 0) result[0] = 1e300;
    free(a);
    free(s);
    free(work);
    free(ipiv);
}

static void job(void* data, int thread) {
    test_t* test = (test_t*)data;
    double result[2 * N];
    int k;

    for (k = 0; k < N_REPEATS; k++) {
        solve(test->routine, 1 + thread, result);
        if (memcmp(result, test->expected[thread], sizeof(result)) != 0) test->n_wrong[thread]++;
    }
}

int main(void) {
    static test_t test;
    jmi_threads_t* threads = jmi_threads_new(N_THREADS);
    int i, n_wrong = 0;

    if (threads == NULL || jmi_threads_count(threads) != N_THREADS) {
        fprintf(stderr, "failed to create the threads\n");
        return EXIT_FAILURE;
    }
    for (test.routine = 0; test.routine < N_ROUTINES; test.routine++) {
        int wrong = 0;
        memset(test.n_wrong, 0, sizeof(test.n_wrong));
        for (i = 0; i < N_THREADS; i++) {
            solve(test.routine, 1 + i, test.expected[i]);
            if (test.expected[i][0] == 1e300) {
                fprintf(stderr, "%s failed\n", names[test.routine]);
                return EXIT_FAILURE;
            }
        }
        jmi_threads_run(threads, N_THREADS, job, &test);
        for (i = 0; i < N_THREADS; i++) wrong += test.n_wrong[i];
        printf("%s: %d of %d results in threads are not the same\n", names[test.routine], wrong,
               N_THREADS * N_REPEATS);
        n_wrong += wrong;
    }
    jmi_threads_delete(threads);
    return n_wrong == 0 ? EXIT_SUCCESS : EXIT_FAILURE;
}
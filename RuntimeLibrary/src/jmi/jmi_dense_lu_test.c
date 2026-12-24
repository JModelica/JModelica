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
 * jmi_dense_lu_test.c compares jmi_dense_lu with the reference LAPACK, bit for bit, with each kind of vector
 * instructions that this processor has. With the argument "time" it measures how long both take.
 */

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "jmi_dense_lu.h"
#include "jmi_threads.h"

/* The last argument of dgetrs is the length of the string, which Fortran compilers add. */
extern void dgetrf_(int* m, int* n, double* a, int* lda, int* ipiv, int* info);
extern void dgetrs_(const char* trans, int* n, int* nrhs, double* a, int* lda, int* ipiv, double* b, int* ldb,
                    int* info, size_t);

static const char* const names[] = { "baseline", "avx2", "avx512" };

enum { DENSE, SPARSE, INTEGERS, SINGULAR, TINY, NOT_FINITE, N_KINDS };

static unsigned int seed = 1;

static double random_number(void) {
    seed = seed * 1103515245u + 12345u;
    return (double)((seed >> 16) & 0x7fff) / 0x8000 - 0.5;
}

static void make_matrix(int kind, int n, double* a, double* b) {
    int i, j;

    for (i = 0; i < n * n; i++) {
        a[i] = random_number();
        switch (kind) {
        case SPARSE: if (random_number() < 0.4) a[i] = random_number() < 0 ? 0.0 : -0.0; break;
        case INTEGERS: a[i] = floor(5 * a[i]); break;       /* The same pivot several times, exact zeros. */
        case TINY: a[i] *= 1e-307; break;                   /* Pivots without an inverse. */
        }
    }
    for (i = 0; i < n; i++) b[i] = kind == SPARSE && i % 3 != 0 ? -0.0 : random_number();
    if (kind == SPARSE) for (i = 0; i < n; i++) a[i + i * n] += 1;
    if (kind == SINGULAR) {
        j = n / 2;
        for (i = 0; i < n; i++) a[i + j * n] = 0;
        for (i = 0; i < n; i++) a[i + (n - 1) * n] = a[i];
    }
    if (kind == NOT_FINITE) {
        a[(n / 3) * n + n / 2] = NAN;
        a[(n / 2) * n + n / 3] = INFINITY;
    }
}

/* The sign of a NaN is not defined. */
static int is_same(int n, const double* a, const double* b) {
    int i;

    for (i = 0; i < n; i++) {
        if (memcmp(a + i, b + i, sizeof(double)) != 0 && !(isnan(a[i]) && isnan(b[i]))) return 0;
    }
    return 1;
}

static int compare(int kind, int n) {
    size_t size = (size_t)n * n * sizeof(double);
    double* a = (double*)malloc(size);
    double* expected = (double*)malloc(size);
    double* b = (double*)malloc(n * sizeof(double));
    double* expected_b = (double*)malloc(n * sizeof(double));
    int* pivots = (int*)calloc(n, sizeof(int));
    int* expected_pivots = (int*)calloc(n, sizeof(int));
    int info, expected_info, ret, one = 1, ok;

    if (!a || !expected || !b || !expected_b || !pivots || !expected_pivots) exit(EXIT_FAILURE);
    make_matrix(kind, n, a, b);
    memcpy(expected, a, size);
    memcpy(expected_b, b, n * sizeof(double));

    dgetrf_(&n, &n, expected, &n, expected_pivots, &expected_info);
    info = jmi_dense_lu_factorize(n, a, pivots);
    ok = info == expected_info && memcmp(pivots, expected_pivots, n * sizeof(int)) == 0 &&
        is_same(n * n, a, expected);
    if (!ok) printf("the factors of matrix %d with %d rows are not the same\n", kind, n);

    dgetrs_("N", &n, &one, expected, &n, expected_pivots, expected_b, &n, &ret, 1);
    jmi_dense_lu_solve(n, a, pivots, b);
    if (ok && !is_same(n, b, expected_b)) {
        printf("the solution for matrix %d with %d rows is not the same\n", kind, n);
        ok = 0;
    }
    free(a);
    free(expected);
    free(b);
    free(expected_b);
    free(pivots);
    free(expected_pivots);
    return ok;
}

#define N_VARIANTS 4    /* LAPACK, and those of jmi_simd_t. */
#define N_RUNS 60

/* The best time of several runs, in microseconds. The variants take turns, because other programs can make the
 * processor slower for a while. */
static void measure(int n_variants, int n, double* time_factorize, double* time_solve) {
    size_t size = (size_t)n * n * sizeof(double);
    int repeats = 1 + (int)(2e6 / ((double)n * n * n + 200.0 * n)), run, variant, k, info, one = 1;
    double* a = (double*)malloc(size);
    double* lu = (double*)malloc(size);
    double* b = (double*)malloc(n * sizeof(double));
    double* x = (double*)malloc(n * sizeof(double));
    int* pivots = (int*)calloc(n, sizeof(int));

    if (!a || !lu || !b || !x || !pivots) exit(EXIT_FAILURE);
    make_matrix(DENSE, n, a, b);
    for (variant = 0; variant < n_variants; variant++) time_factorize[variant] = time_solve[variant] = 1e300;
    for (run = 0; run < N_RUNS; run++) {
        for (variant = 0; variant < n_variants; variant++) {
            double start, time;
            if (variant > 0) jmi_simd_set((jmi_simd_t)(variant - 1));
            start = jmi_threads_clock();
            for (k = 0; k < repeats; k++) {
                memcpy(lu, a, size);
                if (variant == 0) dgetrf_(&n, &n, lu, &n, pivots, &info);
                else jmi_dense_lu_factorize(n, lu, pivots);
            }
            time = (jmi_threads_clock() - start) / repeats * 1e6;
            if (time < time_factorize[variant]) time_factorize[variant] = time;
            start = jmi_threads_clock();
            for (k = 0; k < 10 * repeats; k++) {
                memcpy(x, b, n * sizeof(double));
                if (variant == 0) dgetrs_("N", &n, &one, lu, &n, pivots, x, &n, &info, 1);
                else jmi_dense_lu_solve(n, lu, pivots, x);
            }
            time = (jmi_threads_clock() - start) / (10 * repeats) * 1e6;
            if (time < time_solve[variant]) time_solve[variant] = time;
        }
    }
    free(a);
    free(lu);
    free(b);
    free(x);
    free(pivots);
}
int main(int argc, char** argv) {
    static const int large[] = { 100, 127, 128, 129, 192, 193, 200, 257, 320 };
    static const int timed[] = { 2, 4, 8, 12, 16, 24, 32, 48, 64, 96, 128, 200, 300, 500, 512, 1000 };
    int simd, kind, n, i, n_wrong = 0;

    if (argc > 1 && strcmp(argv[1], "time") == 0) {
        int n_variants = jmi_simd_get() + 2, variant;
        printf("microseconds to factorise and to solve:\n   n              LAPACK");
        for (variant = 1; variant < n_variants; variant++) printf("%20s", names[variant - 1]);
        printf("\n");
        for (i = 0; i < (int)(sizeof(timed) / sizeof(timed[0])); i++) {
            double factorize[N_VARIANTS], solve[N_VARIANTS];
            measure(n_variants, timed[i], factorize, solve);
            printf("%4d", timed[i]);
            for (variant = 0; variant < n_variants; variant++) {
                printf("%11.3f %8.3f", factorize[variant], solve[variant]);
            }
            printf("\n");
            fflush(stdout);
        }
        return EXIT_SUCCESS;
    }

    for (simd = JMI_SIMD_BASELINE; simd <= JMI_SIMD_AVX512; simd++) {
        int n_tests = 0, wrong = 0;
        if (jmi_simd_set((jmi_simd_t)simd) != 0) {
            printf("%s: not on this processor\n", names[simd]);
            continue;
        }
        for (kind = 0; kind < N_KINDS; kind++) {
            for (n = 1; n <= 80; n++, n_tests++) wrong += !compare(kind, n);
            for (i = 0; i < (int)(sizeof(large) / sizeof(large[0])); i++, n_tests++) wrong += !compare(kind, large[i]);
        }
        printf("%s: %d of %d are not the same as with LAPACK\n", names[simd], wrong, n_tests);
        n_wrong += wrong;
    }
    return n_wrong == 0 ? EXIT_SUCCESS : EXIT_FAILURE;
}

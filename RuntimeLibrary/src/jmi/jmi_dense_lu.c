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

#include "jmi_dense_lu.h"

#include <float.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#if defined(__GNUC__) && (defined(__x86_64__) || defined(__i386__))
#define HAVE_X86_VARIANTS
#include <cpuid.h>
#include <immintrin.h>
#elif defined(__SSE2__)
#include <emmintrin.h>
#elif defined(__aarch64__) && defined(__ARM_NEON)
#include <arm_neon.h>
#endif

/* The number of columns that are subtracted at once. */
#define GROUP 8

/* The matrix is factorised in blocks of this many columns. The rows below a block are updated this many at a time,
 * with a copy of this part of the block, which stays in the cache. */
#define BLOCK 64
#define ROWS 64

/* A matrix with at most this many rows is factorised without blocks. */
#define SMALL 24

#ifdef __GNUC__
#define NOT_INLINE __attribute__((noinline))
#else
#define NOT_INLINE
#endif

/* Do y -= factors[p] * columns[p] for each p from 0 to count - 1, in this order. All have m elements. */
typedef void (*subtract_t)(int m, int count, const double* const* columns, const double* factors, double* y);

/* Four vectors at a time, because an operation takes about four cycles, but a new one can start in each. */
#define SUBTRACT_VECTORS(VECTOR, WIDTH, LOAD, STORE, FILL, SUB, MUL)            \
    for (; i + 4 * WIDTH <= m; i += 4 * WIDTH) {                                \
        VECTOR y0 = LOAD(y + i);                                                \
        VECTOR y1 = LOAD(y + i + WIDTH);                                        \
        VECTOR y2 = LOAD(y + i + 2 * WIDTH);                                    \
        VECTOR y3 = LOAD(y + i + 3 * WIDTH);                                    \
        for (p = 0; p < count; p++) {                                           \
            const double* column = columns[p] + i;                              \
            VECTOR factor = FILL(factors[p]);                                   \
            y0 = SUB(y0, MUL(factor, LOAD(column)));                            \
            y1 = SUB(y1, MUL(factor, LOAD(column + WIDTH)));                    \
            y2 = SUB(y2, MUL(factor, LOAD(column + 2 * WIDTH)));                \
            y3 = SUB(y3, MUL(factor, LOAD(column + 3 * WIDTH)));                \
        }                                                                       \
        STORE(y + i, y0);                                                       \
        STORE(y + i + WIDTH, y1);                                               \
        STORE(y + i + 2 * WIDTH, y2);                                           \
        STORE(y + i + 3 * WIDTH, y3);                                           \
    }                                                                           \
    for (; i + WIDTH <= m; i += WIDTH) {                                        \
        VECTOR y0 = LOAD(y + i);                                                \
        for (p = 0; p < count; p++) {                                           \
            y0 = SUB(y0, MUL(FILL(factors[p]), LOAD(columns[p] + i)));          \
        }                                                                       \
        STORE(y + i, y0);                                                       \
    }

static void subtract_baseline(int m, int count, const double* const* columns, const double* factors, double* y) {
    int i = 0, p;

#if defined(__SSE2__)
    SUBTRACT_VECTORS(__m128d, 2, _mm_loadu_pd, _mm_storeu_pd, _mm_set1_pd, _mm_sub_pd, _mm_mul_pd)
#elif defined(__aarch64__) && defined(__ARM_NEON)
    SUBTRACT_VECTORS(float64x2_t, 2, vld1q_f64, vst1q_f64, vdupq_n_f64, vsubq_f64, vmulq_f64)
#endif
    for (; i < m; i++) {
        double sum = y[i];
        for (p = 0; p < count; p++) sum -= factors[p] * columns[p][i];
        y[i] = sum;
    }
}

#ifdef HAVE_X86_VARIANTS
__attribute__((target("avx2")))
static void subtract_avx2(int m, int count, const double* const* columns, const double* factors, double* y) {
    int i = 0, p;

    SUBTRACT_VECTORS(__m256d, 4, _mm256_loadu_pd, _mm256_storeu_pd, _mm256_set1_pd, _mm256_sub_pd, _mm256_mul_pd)
    if (i + 2 <= m) {
        __m128d y0 = _mm_loadu_pd(y + i);
        for (p = 0; p < count; p++) {
            y0 = _mm_sub_pd(y0, _mm_mul_pd(_mm_set1_pd(factors[p]), _mm_loadu_pd(columns[p] + i)));
        }
        _mm_storeu_pd(y + i, y0);
        i += 2;
    }
    if (i < m) {
        double sum = y[i];
        for (p = 0; p < count; p++) sum -= factors[p] * columns[p][i];
        y[i] = sum;
    }
}

__attribute__((target("avx512f")))
static void subtract_avx512(int m, int count, const double* const* columns, const double* factors, double* y) {
    int i = 0, p;

    SUBTRACT_VECTORS(__m512d, 8, _mm512_loadu_pd, _mm512_storeu_pd, _mm512_set1_pd, _mm512_sub_pd, _mm512_mul_pd)
    if (i < m) {
        __mmask8 rest = (__mmask8)((1u << (m - i)) - 1);
        __m512d y0 = _mm512_maskz_loadu_pd(rest, y + i);
        for (p = 0; p < count; p++) {
            y0 = _mm512_sub_pd(y0, _mm512_mul_pd(_mm512_set1_pd(factors[p]),
                                                 _mm512_maskz_loadu_pd(rest, columns[p] + i)));
        }
        _mm512_mask_storeu_pd(y + i, rest, y0);
    }
}
#endif

/* Not __builtin_cpu_supports, because it needs a part of the compiler's library that is not always linked. */
static jmi_simd_t simd_of_processor(void) {
#ifdef HAVE_X86_VARIANTS
    unsigned int a, b, c, d, state, unused;

    if (__get_cpuid_max(0, NULL) < 7) return JMI_SIMD_BASELINE;
    __cpuid(1, a, b, c, d);
    if ((c & bit_OSXSAVE) == 0 || (c & bit_AVX) == 0) return JMI_SIMD_BASELINE;
    /* xgetbv: which registers the system saves when it switches to another process. */
    __asm__ __volatile__ (".byte 0x0f, 0x01, 0xd0" : "=a"(state), "=d"(unused) : "c"(0));
    if ((state & 0x06) != 0x06) return JMI_SIMD_BASELINE;
    __cpuid_count(7, 0, a, b, c, d);
    if ((b & bit_AVX2) == 0) return JMI_SIMD_BASELINE;
    if ((b & bit_AVX512F) != 0 && (state & 0xe6) == 0xe6) return JMI_SIMD_AVX512;
    return JMI_SIMD_AVX2;
#else
    return JMI_SIMD_BASELINE;
#endif
}

/* One more than the value of jmi_simd_t, or 0 if it is not known yet. Several threads may find it at the same
 * time, but all find the same. */
static volatile int simd_in_use = 0;

jmi_simd_t jmi_simd_get(void) {
    int in_use = simd_in_use;

    if (in_use == 0) {
        const char* limit = getenv("JMODELICA_SIMD");
        jmi_simd_t simd = simd_of_processor();
        if (limit != NULL) {
            if (strcmp(limit, "baseline") == 0) {
                simd = JMI_SIMD_BASELINE;
            } else if (strcmp(limit, "avx2") == 0 && simd > JMI_SIMD_AVX2) {
                simd = JMI_SIMD_AVX2;
            }
        }
        in_use = simd + 1;
        simd_in_use = in_use;
    }
    return (jmi_simd_t)(in_use - 1);
}

int jmi_simd_set(jmi_simd_t simd) {
    if (simd > simd_of_processor()) return -1;
    simd_in_use = simd + 1;
    return 0;
}

static subtract_t get_subtract(void) {
#ifdef HAVE_X86_VARIANTS
    switch (jmi_simd_get()) {
    case JMI_SIMD_AVX512: return subtract_avx512;
    case JMI_SIMD_AVX2: return subtract_avx2;
    default: break;
    }
#endif
    return subtract_baseline;
}

/* Subtract n columns with m elements from y: each column of lower, which are stride apart, times its factor. As in
 * LAPACK, nothing is done for a factor that is zero, which many are in a sparse matrix. */
static void subtract_columns(subtract_t subtract, int m, int n, const double* lower, int stride,
                             const double* factors, double* y) {
    const double* used_columns[GROUP];
    double used_factors[GROUP];
    int count = 0, k;

    for (k = 0; k < n; k++) {
        if (factors[k] == 0) continue;
        used_columns[count] = lower + (size_t)k * stride;
        used_factors[count++] = factors[k];
        if (count == GROUP) {
            subtract(m, count, used_columns, used_factors, y);
            count = 0;
        }
    }
    if (count > 0) subtract(m, count, used_columns, used_factors, y);
}
/* Solve with the rows and columns first to last - 1 of L, and update y up to row end - 1. */
static void solve_lower(subtract_t subtract, int n, const double* a, int first, int last, int end, double* y) {
    int i, k, k_end;

    for (; first < last; first = k_end) {
        k_end = last - first > GROUP ? first + GROUP : last;
        for (k = first; k < k_end; k++) {
            const double* column = a + (size_t)k * n;
            double factor = y[k];
            if (factor == 0) continue;
            for (i = k + 1; i < k_end; i++) y[i] -= factor * column[i];
        }
        if (k_end < end) {
            subtract_columns(subtract, end - k_end, k_end - first, a + (size_t)first * n + k_end, n, y + first,
                             y + k_end);
        }
    }
}

static void interchange(const int* pivots, int first, int last, double* y) {
    int k;

    for (k = first; k < last; k++) {
        int pivot = pivots[k] - 1;
        if (pivot != k) {
            double temp = y[k];
            y[k] = y[pivot];
            y[pivot] = temp;
        }
    }
}

/* The row of the largest element in column j, from row j. */
static int find_pivot(int n, int j, const double* column) {
    double largest = fabs(column[j]);
    int pivot = j, i;

    for (i = j + 1; i < n; i++) {
        if (!(fabs(column[i]) <= largest)) {    /* Also a NaN, as in the reference BLAS. */
            largest = fabs(column[i]);
            pivot = i;
        }
    }
    return pivot;
}

/* Divide the elements below the diagonal by the one on it. */
static void divide(int n, int j, double* column) {
    double diagonal = column[j];
    int i;

    if (fabs(diagonal) >= DBL_MIN) {
        double inverse = 1.0 / diagonal;
        for (i = j + 1; i < n; i++) column[i] *= inverse;
    } else {
        for (i = j + 1; i < n; i++) column[i] /= diagonal;
    }
}
/* Factorise the columns first to last - 1, from row first. */
static int factorize_block(subtract_t subtract, int n, double* a, int* pivots, int first, int last) {
    int info = 0, j, k;

    for (j = first; j < last; j++) {
        double* column = a + (size_t)j * n;
        int pivot;

        interchange(pivots, first, j, column);
        solve_lower(subtract, n, a, first, j, n, column);

        pivot = find_pivot(n, j, column);
        pivots[j] = pivot + 1;
        if (column[pivot] == 0) {
            if (info == 0) info = j + 1;
            continue;
        }
        if (pivot != j) {
            for (k = first; k <= j; k++) {
                double* other = a + (size_t)k * n;
                double temp = other[j];
                other[j] = other[pivot];
                other[pivot] = temp;
            }
        }
        divide(n, j, column);
    }
    return info;
}
/* Update the columns to the right of a block. This is a function of its own, because its large array would make
 * the others slower, and small matrices do not need it. */
NOT_INLINE
static void update_right(subtract_t subtract, int n, double* a, const int* pivots, int first, int last) {
    double part[ROWS * BLOCK];
    int begin, end, j;

    for (j = last; j < n; j++) {
        double* column = a + (size_t)j * n;
        interchange(pivots, first, last, column);
        solve_lower(subtract, n, a, first, last, last, column);
    }
    for (begin = last; begin < n; begin = end) {
        end = n - begin > ROWS ? begin + ROWS : n;
        for (j = first; j < last; j++) {
            memcpy(part + (size_t)(j - first) * ROWS, a + (size_t)j * n + begin, (end - begin) * sizeof(double));
        }
        for (j = last; j < n; j++) {
            double* column = a + (size_t)j * n;
            subtract_columns(subtract, end - begin, last - first, part, ROWS, column + first, column + begin);
        }
    }
}

/* Factorise a small matrix, for which the calls above would take most of the time: subtract each column from the
 * ones to the right as soon as it is known. The operations on an element are the same. */
static int factorize_small(int n, double* a, int* pivots) {
    int info = 0, i, j, k;

    for (j = 0; j < n; j++) {
        double* column = a + (size_t)j * n;
        int pivot = find_pivot(n, j, column);
        double diagonal = column[pivot];

        pivots[j] = pivot + 1;
        if (diagonal != 0) {
            if (pivot != j) {
                double* row = a;
                for (k = 0; k < n; k++, row += n) {
                    double temp = row[j];
                    row[j] = row[pivot];
                    row[pivot] = temp;
                }
            }
            divide(n, j, column);
        } else if (info == 0) {
            info = j + 1;
        }
        for (k = j + 1; k < n; k++) {
            double* y = a + (size_t)k * n;
            double factor = y[j];
            if (factor == 0) continue;
            i = j + 1;
#if defined(__SSE2__)
            {
                __m128d factors = _mm_set1_pd(factor);
                for (; i + 2 <= n; i += 2) {
                    _mm_storeu_pd(y + i, _mm_sub_pd(_mm_loadu_pd(y + i),
                                                    _mm_mul_pd(factors, _mm_loadu_pd(column + i))));
                }
            }
#endif
            for (; i < n; i++) y[i] -= factor * column[i];
        }
    }
    return info;
}
int jmi_dense_lu_factorize(int n, double* a, int* pivots) {
    subtract_t subtract = get_subtract();
    int info = 0, first, last, j;

    if (n <= SMALL) return factorize_small(n, a, pivots);
    for (first = 0; first < n; first = last) {
        int info_block;
        last = n - first > BLOCK ? first + BLOCK : n;
        info_block = factorize_block(subtract, n, a, pivots, first, last);
        if (info == 0) info = info_block;

        if (last < n) update_right(subtract, n, a, pivots, first, last);
    }
    /* The interchanges of the later blocks, in the columns of the earlier ones. */
    for (first = 0; first + BLOCK < n; first += BLOCK) {
        for (j = first; j < first + BLOCK; j++) {
            interchange(pivots, first + BLOCK, n, a + (size_t)j * n);
        }
    }
    return info;
}

void jmi_dense_lu_solve(int n, const double* a, const int* pivots, double* b) {
    subtract_t subtract = get_subtract();
    const double* columns[GROUP];
    double factors[GROUP];
    int first, last, i, k;

    interchange(pivots, 0, n, b);
    solve_lower(subtract, n, a, 0, n, n, b);

    for (last = n; last > 0; last = first) {
        int count = 0;
        first = last > GROUP ? last - GROUP : 0;
        for (k = last - 1; k >= first; k--) {
            const double* column = a + (size_t)k * n;
            if (b[k] == 0) continue;
            b[k] /= column[k];
            for (i = first; i < k; i++) b[i] -= b[k] * column[i];
            columns[count] = column;
            factors[count++] = b[k];
        }
        if (first > 0 && count > 0) subtract(first, count, columns, factors, b);
    }
}

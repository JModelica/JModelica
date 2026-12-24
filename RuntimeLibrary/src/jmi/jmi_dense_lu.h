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

/** \file jmi_dense_lu.h
 *  \brief LU factorisation of dense matrices, with the vector instructions of the processor.
 *
 * The results are the same, bit for bit, as those of dgetrf and dgetrs of the reference LAPACK, on every
 * processor: each element goes through the same operations in the same order, and no multiply-add is fused.
 */

#ifndef _JMI_DENSE_LU_H
#define _JMI_DENSE_LU_H

/** \brief The instructions that the functions below can use. */
typedef enum {
    JMI_SIMD_BASELINE = 0,  /**< \brief Those that every processor of this architecture has. */
    JMI_SIMD_AVX2 = 1,
    JMI_SIMD_AVX512 = 2
} jmi_simd_t;

/**
 * \brief The instructions in use: the best ones that the processor and the system support.
 *
 * The environment variable JMODELICA_SIMD can limit them, with the value baseline, avx2 or avx512.
 */
jmi_simd_t jmi_simd_get(void);

/** \brief Use other instructions, for tests. Returns 0, or -1 if the processor does not have them. */
int jmi_simd_set(jmi_simd_t simd);

/**
 * \brief Replace the n by n matrix a, stored by columns, by its factors L and U, with partial pivoting.
 *
 * @param pivots The row that each row was interchanged with, counted from 1 as in LAPACK.
 * @return 0, or the number of the first column, counted from 1, that has a zero on the diagonal of U.
 */
int jmi_dense_lu_factorize(int n, double* a, int* pivots);

/** \brief Solve a system with the result of jmi_dense_lu_factorize. b becomes the solution. */
void jmi_dense_lu_solve(int n, const double* a, const int* pivots, double* b);

#endif

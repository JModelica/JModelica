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

/** \file jmi_sparse_lu.h
 *  \brief LU factorisation of a square sparse matrix.
 *
 * Meant for a matrix that is factorised many times with the same pattern: the order of the
 * columns is chosen once from the pattern, and the order of the rows is kept from one
 * factorisation to the next for as long as the pivots are good enough.
 */

#ifndef _JMI_SPARSE_LU_H
#define _JMI_SPARSE_LU_H

typedef struct jmi_sparse_lu_t jmi_sparse_lu_t;

/**
 * \brief Create a solver for matrices with the given pattern, and choose the column order.
 *
 * @param n The number of rows and columns.
 * @param col_ptr Where each column starts in row_ind, n + 1 values.
 * @param row_ind The rows of the elements, each of them once in a column.
 * @return NULL if there is not enough memory.
 */
jmi_sparse_lu_t* jmi_sparse_lu_new(int n, const int* col_ptr, const int* row_ind);

/**
 * \brief The multiplications in a factorisation, estimated from the pattern.
 *
 * Exact for a matrix with a symmetric pattern and pivots on the diagonal.
 */
double jmi_sparse_lu_operations(const jmi_sparse_lu_t* lu);

/**
 * \brief Factorise a matrix.
 *
 * @param values The elements, in the order of row_ind.
 * @return 0, a positive number if the matrix is singular or has elements that are not finite,
 *         or a negative number if there is not enough memory.
 */
int jmi_sparse_lu_factorize(jmi_sparse_lu_t* lu, const double* values);

/**
 * \brief Solve A*x = b with the last factorisation, which has to have succeeded.
 *
 * @param b The right-hand side, which is overwritten with the solution.
 */
void jmi_sparse_lu_solve(jmi_sparse_lu_t* lu, double* b);

void jmi_sparse_lu_delete(jmi_sparse_lu_t* lu);

#endif

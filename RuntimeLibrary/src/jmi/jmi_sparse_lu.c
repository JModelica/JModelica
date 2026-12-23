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
 * The method is that of J. R. Gilbert and T. Peierls, "Sparse partial pivoting in time
 * proportional to arithmetic operations", SIAM J. Sci. Stat. Comput. 9 (1988): column by
 * column, where a depth-first search finds the elements of a column before they are computed.
 * The columns are put in the order of a minimum degree elimination of A + A'.
 */

#include <stdlib.h>
#include <string.h>
#include <math.h>

#include "jmi_sparse_lu.h"

/* The diagonal element is the pivot if it is not smaller than this, relative to the largest
 * element of the column. Any other pivot adds elements that the column order did not count on. */
#define DIAGONAL_PIVOT_TOL 0.1

/* The rows get a new order if a pivot is smaller than this in the old one. */
#define KEEP_PIVOT_TOL 1e-3

typedef struct {
    int* ptr;      /* Where each column starts. */
    int* ind;
    double* val;
    int size;      /* The number of elements that there is memory for. */
} factor_t;

struct jmi_sparse_lu_t {
    int n;
    int* col_ptr;
    int* row_ind;
    int* col_order;     /* The column of A in each step. */
    double operations;
    int has_pivots;
    int* pivot_row;     /* The row of A of each step. */
    int* pivot_step;    /* The step of each row of A, or -1. */
    double* pivot;
    factor_t L;         /* Rows of A. The diagonal is 1 and not stored. */
    factor_t U;         /* Steps, in an order in which they can be applied. Without the diagonal. */
    double* x;          /* Zero between the calls. */
    int* mark;
    int* stack;         /* 3*n */
};

static int* new_ints(int n) {
    return (int*)calloc(n > 0 ? n : 1, sizeof(int));
}

/* ---------------------------------------- Column order ---------------------------------------- */

typedef struct {
    int len;
    int size;
    int* node;
} neighbours_t;

static int add_neighbour(neighbours_t* a, int node) {
    if (a->len == a->size) {
        int size = 2 * a->size + 8;
        int* mem = (int*)realloc(a->node, size * sizeof(int));
        if (mem == NULL) return -1;
        a->node = mem;
        a->size = size;
    }
    a->node[a->len++] = node;
    return 0;
}

/* Doubly linked lists of the nodes with the same degree. */
typedef struct {
    int* head;
    int* next;
    int* prev;
} degree_lists_t;

static void list_add(degree_lists_t* d, int degree, int i) {
    d->next[i] = d->head[degree];
    d->prev[i] = -1;
    if (d->head[degree] >= 0) d->prev[d->head[degree]] = i;
    d->head[degree] = i;
}

static void list_remove(degree_lists_t* d, int degree, int i) {
    if (d->prev[i] >= 0) d->next[d->prev[i]] = d->next[i];
    else d->head[degree] = d->next[i];
    if (d->next[i] >= 0) d->prev[d->next[i]] = d->prev[i];
}

/* Eliminate the node with the fewest neighbours, connect these with each other, and repeat. */
static int minimum_degree(jmi_sparse_lu_t* lu) {
    int n = lu->n, i, j, k, p, stamp = 0, smallest = 0, ret = -1;
    neighbours_t* adj = (neighbours_t*)calloc(n + 1, sizeof(neighbours_t));
    int* mark = new_ints(n);
    int* work = new_ints(3 * n);
    degree_lists_t d;

    if (adj == NULL || mark == NULL || work == NULL) goto done;
    d.head = work;
    d.next = work + n;
    d.prev = work + 2 * n;

    for (j = 0; j < n; j++) {
        for (p = lu->col_ptr[j]; p < lu->col_ptr[j + 1]; p++) {
            i = lu->row_ind[p];
            if (i != j && (add_neighbour(&adj[i], j) || add_neighbour(&adj[j], i))) goto done;
        }
    }
    for (i = 0; i < n; i++) d.head[i] = -1;
    for (i = n - 1; i >= 0; i--) {
        /* An element and its mirror image give the same neighbour twice. */
        int len = 0;
        stamp++;
        for (p = 0; p < adj[i].len; p++) {
            if (mark[adj[i].node[p]] != stamp) {
                mark[adj[i].node[p]] = stamp;
                adj[i].node[len++] = adj[i].node[p];
            }
        }
        adj[i].len = len;
        list_add(&d, len, i);
    }

    lu->operations = 0;
    for (k = 0; k < n; k++) {
        int pivot, degree;
        while (d.head[smallest] < 0) smallest++;
        pivot = d.head[smallest];
        degree = adj[pivot].len;
        lu->operations += (double)degree * degree + degree;
        lu->col_order[k] = pivot;
        list_remove(&d, degree, pivot);

        if (degree == n - k - 1) {
            /* All that is left is connected with each other: the order does not matter any more. */
            for (p = 0; p < degree; p++) {
                double left = degree - p - 1;
                lu->col_order[k + 1 + p] = adj[pivot].node[p];
                lu->operations += left * left + left;
            }
            break;
        }

        for (p = 0; p < degree; p++) {
            int len = 0, q;
            i = adj[pivot].node[p];
            list_remove(&d, adj[i].len, i);
            stamp++;
            mark[i] = stamp;
            for (q = 0; q < adj[i].len; q++) {
                int node = adj[i].node[q];
                if (node != pivot) {
                    mark[node] = stamp;
                    adj[i].node[len++] = node;
                }
            }
            adj[i].len = len;
            for (q = 0; q < degree; q++) {
                if (mark[adj[pivot].node[q]] != stamp && add_neighbour(&adj[i], adj[pivot].node[q])) {
                    goto done;
                }
            }
            list_add(&d, adj[i].len, i);
            if (adj[i].len < smallest) smallest = adj[i].len;
        }
        free(adj[pivot].node);
        adj[pivot].node = NULL;
    }
    ret = 0;

done:
    if (adj != NULL) {
        for (i = 0; i < n; i++) free(adj[i].node);
    }
    free(adj);
    free(mark);
    free(work);
    return ret;
}

/* ---------------------------------------- Factorisation --------------------------------------- */

static int factor_reserve(factor_t* f, int needed) {
    if (needed > f->size) {
        int size = needed + needed / 2 + 16;
        int* ind;
        double* val;
        ind = (int*)realloc(f->ind, size * sizeof(int));
        if (ind == NULL) return -1;
        f->ind = ind;
        val = (double*)realloc(f->val, size * sizeof(double));
        if (val == NULL) return -1;
        f->val = val;
        f->size = size;
    }
    return 0;
}

/* Find the rows with elements in a column of L\A. They are in the last elements of lu->stack
 * before 'n', in an order in which the columns of L can be applied. Returns the first one. */
static int reach(jmi_sparse_lu_t* lu, int col, int stamp) {
    int n = lu->n, top = n, p;
    int* found = lu->stack;
    int* path = lu->stack + n;
    int* next = lu->stack + 2 * n;
    const factor_t* L = &lu->L;

    for (p = lu->col_ptr[col]; p < lu->col_ptr[col + 1]; p++) {
        int depth = 0;
        if (lu->mark[lu->row_ind[p]] == stamp) continue;
        path[0] = lu->row_ind[p];
        lu->mark[path[0]] = stamp;
        next[0] = lu->pivot_step[path[0]] < 0 ? 0 : L->ptr[lu->pivot_step[path[0]]];
        while (depth >= 0) {
            int row = path[depth];
            int step = lu->pivot_step[row];
            int end = step < 0 ? 0 : L->ptr[step + 1];
            while (next[depth] < end && lu->mark[L->ind[next[depth]]] == stamp) next[depth]++;
            if (next[depth] < end) {
                int child = L->ind[next[depth]++];
                depth++;
                path[depth] = child;
                lu->mark[child] = stamp;
                next[depth] = lu->pivot_step[child] < 0 ? 0 : L->ptr[lu->pivot_step[child]];
            } else {
                found[--top] = row;
                depth--;
            }
        }
    }
    return top;
}

/* Factorise and choose the pivots. */
static int factorize_new_pivots(jmi_sparse_lu_t* lu, const double* values) {
    int n = lu->n, i, k, p, q, top, n_l = 0, n_u = 0;
    factor_t* L = &lu->L;
    factor_t* U = &lu->U;
    double* x = lu->x;

    lu->has_pivots = 0;
    for (i = 0; i < n; i++) {
        lu->pivot_step[i] = -1;
        lu->mark[i] = -1;
    }
    for (k = 0; k < n; k++) {
        int col = lu->col_order[k], row = -1;
        double largest = 0;

        L->ptr[k] = n_l;
        U->ptr[k] = n_u;
        if (factor_reserve(L, n_l + n) || factor_reserve(U, n_u + n)) return -1;

        top = reach(lu, col, k);
        for (p = lu->col_ptr[col]; p < lu->col_ptr[col + 1]; p++) {
            x[lu->row_ind[p]] = values[p];
        }
        for (p = top; p < n; p++) {
            int step = lu->pivot_step[lu->stack[p]];
            double u = x[lu->stack[p]];
            if (step < 0) {
                /* Once it is not a number, it stays that. */
                if (largest == largest && !(fabs(u) <= largest)) {
                    largest = fabs(u);
                    row = lu->stack[p];
                }
                continue;
            }
            if (!(u - u == 0)) largest = u - u;
            U->ind[n_u] = step;
            U->val[n_u++] = u;
            for (q = L->ptr[step]; q < L->ptr[step + 1]; q++) {
                x[L->ind[q]] -= L->val[q] * u;
            }
        }
        if (row < 0 || !(largest - largest == 0)) {
            for (p = top; p < n; p++) x[lu->stack[p]] = 0;
            return k + 1;
        }
        if (lu->pivot_step[col] < 0 && lu->mark[col] == k && fabs(x[col]) >= DIAGONAL_PIVOT_TOL * largest) {
            row = col;
        }
        lu->pivot[k] = x[row];
        lu->pivot_row[k] = row;
        for (p = top; p < n; p++) {
            i = lu->stack[p];
            if (lu->pivot_step[i] < 0 && i != row) {
                L->ind[n_l] = i;
                L->val[n_l++] = x[i] / lu->pivot[k];
            }
            x[i] = 0;
        }
        lu->pivot_step[row] = k;
        L->ptr[k + 1] = n_l;
        U->ptr[k + 1] = n_u;
    }
    lu->has_pivots = 1;
    return 0;
}

/* Factorise with the pivots and the pattern of the last time. Returns 1 if they are not good. */
static int factorize_same_pivots(jmi_sparse_lu_t* lu, const double* values) {
    int n = lu->n, k, p, q;
    const factor_t* L = &lu->L;
    const factor_t* U = &lu->U;
    double* x = lu->x;

    for (k = 0; k < n; k++) {
        int col = lu->col_order[k];
        double largest = 0, pivot;
        int finite = 1;

        for (p = lu->col_ptr[col]; p < lu->col_ptr[col + 1]; p++) {
            x[lu->row_ind[p]] = values[p];
        }
        for (p = U->ptr[k]; p < U->ptr[k + 1]; p++) {
            int step = U->ind[p];
            double u = x[lu->pivot_row[step]];
            x[lu->pivot_row[step]] = 0;
            U->val[p] = u;
            if (!(u - u == 0)) finite = 0;
            for (q = L->ptr[step]; q < L->ptr[step + 1]; q++) {
                x[L->ind[q]] -= L->val[q] * u;
            }
        }
        pivot = x[lu->pivot_row[k]];
        x[lu->pivot_row[k]] = 0;
        lu->pivot[k] = pivot;
        for (p = L->ptr[k]; p < L->ptr[k + 1]; p++) {
            double value = x[L->ind[p]];
            x[L->ind[p]] = 0;
            if (largest == largest && !(fabs(value) <= largest)) largest = fabs(value);
            L->val[p] = value / pivot;
        }
        if (!(fabs(pivot) >= KEEP_PIVOT_TOL * largest) || pivot == 0 || !(pivot - pivot == 0) || !finite) {
            return 1;
        }
    }
    return 0;
}

int jmi_sparse_lu_factorize(jmi_sparse_lu_t* lu, const double* values) {
    if (lu->has_pivots && factorize_same_pivots(lu, values) == 0) {
        return 0;
    }
    return factorize_new_pivots(lu, values);
}

void jmi_sparse_lu_solve(jmi_sparse_lu_t* lu, double* b) {
    int n = lu->n, k, p;
    const factor_t* L = &lu->L;
    const factor_t* U = &lu->U;
    double* y = lu->x;

    for (k = 0; k < n; k++) {
        double value = b[lu->pivot_row[k]];
        y[k] = value;
        if (value != 0) {
            for (p = L->ptr[k]; p < L->ptr[k + 1]; p++) {
                b[L->ind[p]] -= L->val[p] * value;
            }
        }
    }
    for (k = n - 1; k >= 0; k--) {
        double value = y[k] / lu->pivot[k];
        y[k] = 0;
        b[lu->col_order[k]] = value;
        for (p = U->ptr[k]; p < U->ptr[k + 1]; p++) {
            y[U->ind[p]] -= U->val[p] * value;
        }
    }
}

double jmi_sparse_lu_operations(const jmi_sparse_lu_t* lu) {
    return lu->operations;
}

jmi_sparse_lu_t* jmi_sparse_lu_new(int n, const int* col_ptr, const int* row_ind) {
    jmi_sparse_lu_t* lu = (jmi_sparse_lu_t*)calloc(1, sizeof(jmi_sparse_lu_t));

    if (lu == NULL) return NULL;
    lu->n = n;
    lu->col_ptr = new_ints(n + 1);
    lu->row_ind = new_ints(col_ptr[n]);
    lu->col_order = new_ints(n);
    lu->pivot_row = new_ints(n);
    lu->pivot_step = new_ints(n);
    lu->mark = new_ints(n);
    lu->stack = new_ints(3 * n);
    lu->L.ptr = new_ints(n + 1);
    lu->U.ptr = new_ints(n + 1);
    lu->pivot = (double*)calloc(n + 1, sizeof(double));
    lu->x = (double*)calloc(n + 1, sizeof(double));
    if (lu->col_ptr == NULL || lu->row_ind == NULL || lu->col_order == NULL || lu->pivot_row == NULL ||
        lu->pivot_step == NULL || lu->mark == NULL || lu->stack == NULL || lu->L.ptr == NULL ||
        lu->U.ptr == NULL || lu->pivot == NULL || lu->x == NULL) {
        jmi_sparse_lu_delete(lu);
        return NULL;
    }
    memcpy(lu->col_ptr, col_ptr, (n + 1) * sizeof(int));
    memcpy(lu->row_ind, row_ind, col_ptr[n] * sizeof(int));
    if (minimum_degree(lu)) {
        jmi_sparse_lu_delete(lu);
        return NULL;
    }
    return lu;
}

void jmi_sparse_lu_delete(jmi_sparse_lu_t* lu) {
    if (lu == NULL) return;
    free(lu->col_ptr);
    free(lu->row_ind);
    free(lu->col_order);
    free(lu->pivot_row);
    free(lu->pivot_step);
    free(lu->mark);
    free(lu->stack);
    free(lu->pivot);
    free(lu->x);
    free(lu->L.ptr);
    free(lu->L.ind);
    free(lu->L.val);
    free(lu->U.ptr);
    free(lu->U.ind);
    free(lu->U.val);
    free(lu);
}

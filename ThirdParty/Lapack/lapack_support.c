/*
 * C replacements for the few BLAS/LAPACK routines that would otherwise tie the
 * libraries to the Fortran runtime or to compiler flags.
 *
 *   xerbla_   The Fortran version prints with WRITE, which pulls in all of
 *             libgfortran's I/O. As in the vendored xerbla.f, it reports the
 *             error and returns; it must not stop the process, because that
 *             process is whatever tool loaded the FMU.
 *
 *   dlamch_   The Fortran version discovers the machine parameters at run time,
 *             in loops that an optimising compiler may evaluate at a different
 *             precision than the rest of the program. LAPACK itself replaced it
 *             with constants in 3.3. These are the same constants.
 *
 *   _gfortran_concat_string
 *             What gfortran emits for `SIDE // TRANS`. It is the only Fortran
 *             runtime function left, and defining it here means an FMU can be
 *             linked on a machine that has no gfortran.
 */

#include <float.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>

void xerbla_(const char *srname, const int *info, size_t srname_len) {
    fprintf(stderr, " ** On entry to %.*s parameter number %2d had an illegal value\n",
            (int) srname_len, srname, *info);
}

double dlamch_(const char *cmach, size_t cmach_len) {
    /* Rounding is to nearest, so the relative machine epsilon is half of ulp. */
    const double eps = DBL_EPSILON * 0.5;
    double sfmin = DBL_MIN;
    const double small = 1.0 / DBL_MAX;

    (void) cmach_len;
    /* Avoid 1/sfmin overflowing. */
    if (small >= sfmin) {
        sfmin = small * (1.0 + eps);
    }

    switch (*cmach) {
    case 'E': case 'e': return eps;
    case 'S': case 's': return sfmin;
    case 'B': case 'b': return FLT_RADIX;
    case 'P': case 'p': return eps * FLT_RADIX;
    case 'N': case 'n': return DBL_MANT_DIG;
    case 'R': case 'r': return 1.0;
    case 'M': case 'm': return DBL_MIN_EXP;
    case 'U': case 'u': return DBL_MIN;
    case 'L': case 'l': return DBL_MAX_EXP;
    case 'O': case 'o': return DBL_MAX;
    default:            return 0.0;
    }
}

/* Forces A + B to be stored, so the sum is rounded to double precision. */
double dlamc3_(const double *a, const double *b) {
    volatile double sum = *a + *b;
    return sum;
}

void _gfortran_concat_string(size_t dest_len, char *dest,
                             size_t len1, const char *s1,
                             size_t len2, const char *s2) {
    if (len1 >= dest_len) {
        memcpy(dest, s1, dest_len);
        return;
    }
    memcpy(dest, s1, len1);
    dest += len1;
    dest_len -= len1;

    if (len2 >= dest_len) {
        memcpy(dest, s2, dest_len);
        return;
    }
    memcpy(dest, s2, len2);
    memset(dest + len2, ' ', dest_len - len2);
}

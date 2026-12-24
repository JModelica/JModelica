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
/** \file jmi_threads.h
 *  \brief Threads that wait for work.
 */

#ifndef _JMI_THREADS_H
#define _JMI_THREADS_H

typedef struct jmi_threads_t jmi_threads_t;

typedef void (*jmi_threads_job_t)(void* data, int thread);

/**
 * \brief How many threads can run at the same time, as far as the user and the system allow it.
 *
 * It is the number of processors that this process may use, or the value of the environment variable
 * JMODELICA_NUM_THREADS, or else of OMP_NUM_THREADS, if that is less.
 */
int jmi_threads_available(void);

/**
 * \brief Create n - 1 threads, which wait without using a processor.
 *
 * There may be fewer, see jmi_threads_count. Returns NULL if there is no memory.
 */
jmi_threads_t* jmi_threads_new(int n);

/** \brief The number of threads that can run a job, with the one that calls jmi_threads_run. */
int jmi_threads_count(const jmi_threads_t* threads);

/**
 * \brief Call job(data, i) for each i from 0 to n - 1 at the same time, and wait until all are done.
 *
 * The calling thread does the one with i = 0. The job runs with the floating-point environment of the
 * calling thread. n may not be more than jmi_threads_count.
 *
 * @return 0, or -1 if nothing was done because the threads do not exist in this process, which is a
 *         fork of the one that created them.
 */
int jmi_threads_run(jmi_threads_t* threads, int n, jmi_threads_job_t job, void* data);

void jmi_threads_delete(jmi_threads_t* threads);

/** \brief The time in seconds since some moment, for measuring how long something takes. */
double jmi_threads_clock(void);

#endif

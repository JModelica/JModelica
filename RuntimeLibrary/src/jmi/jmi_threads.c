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
/* For sched_getaffinity(). */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif

#include <stdio.h>
#include <stdlib.h>
#include <fenv.h>

#ifdef _WIN32
/* For condition variables, which are there since Windows Vista. */
#if !defined(_WIN32_WINNT) || _WIN32_WINNT < 0x0600
#undef _WIN32_WINNT
#define _WIN32_WINNT 0x0600
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <pthread.h>
#include <signal.h>
#include <time.h>
#include <unistd.h>
#ifdef __linux__
#include <sched.h>
#endif
#endif

#include "jmi_threads.h"

/* As much as the main thread usually has. The default for other threads is 512 kB on macOS. */
#define STACK_SIZE (8 * 1024 * 1024)

#define MAX_THREADS 1024

#ifdef _WIN32
typedef CRITICAL_SECTION mutex_t;
typedef CONDITION_VARIABLE condition_t;
typedef HANDLE handle_t;
#define mutex_init(m)           InitializeCriticalSection(m)
#define mutex_destroy(m)        DeleteCriticalSection(m)
#define mutex_lock(m)           EnterCriticalSection(m)
#define mutex_unlock(m)         LeaveCriticalSection(m)
#define condition_init(c)       InitializeConditionVariable(c)
#define condition_destroy(c)
#define condition_wait(c, m)    SleepConditionVariableCS(c, m, INFINITE)
#define condition_signal(c)     WakeConditionVariable(c)
#else
typedef pthread_mutex_t mutex_t;
typedef pthread_cond_t condition_t;
typedef pthread_t handle_t;
#define mutex_init(m)           pthread_mutex_init(m, NULL)
#define mutex_destroy(m)        pthread_mutex_destroy(m)
#define mutex_lock(m)           pthread_mutex_lock(m)
#define mutex_unlock(m)         pthread_mutex_unlock(m)
#define condition_init(c)       pthread_cond_init(c, NULL)
#define condition_destroy(c)    pthread_cond_destroy(c)
#define condition_wait(c, m)    pthread_cond_wait(c, m)
#define condition_signal(c)     pthread_cond_signal(c)
#endif

typedef struct {
    jmi_threads_t* threads;
    int index;
    int has_job;
    condition_t wake;
    handle_t handle;
} worker_t;

struct jmi_threads_t {
    int n;                  /* With the calling thread. */
    worker_t* workers;      /* The first is not used. */
    mutex_t mutex;          /* For everything below, and has_job. */
    condition_t done;
    int n_busy;
    int stop;
    jmi_threads_job_t job;
    void* data;
    fenv_t environment;
#ifndef _WIN32
    pid_t process;
#endif
};

static void work(worker_t* worker) {
    jmi_threads_t* threads = worker->threads;

    mutex_lock(&threads->mutex);
    for (;;) {
        while (!worker->has_job && !threads->stop) condition_wait(&worker->wake, &threads->mutex);
        if (threads->stop) break;
        worker->has_job = 0;
        fesetenv(&threads->environment);
        mutex_unlock(&threads->mutex);
        threads->job(threads->data, worker->index);
        mutex_lock(&threads->mutex);
        if (--threads->n_busy == 0) condition_signal(&threads->done);
    }
    mutex_unlock(&threads->mutex);
}

#ifdef _WIN32

static DWORD WINAPI worker_main(LPVOID worker) {
    work((worker_t*)worker);
    return 0;
}

static int start(worker_t* worker) {
    worker->handle = CreateThread(NULL, STACK_SIZE, worker_main, worker, STACK_SIZE_PARAM_IS_A_RESERVATION, NULL);
    return worker->handle == NULL ? -1 : 0;
}

static void join(worker_t* worker) {
    WaitForSingleObject(worker->handle, INFINITE);
    CloseHandle(worker->handle);
}

static int processors(void) {
    DWORD_PTR process, system;
    int n = 0;
    if (!GetProcessAffinityMask(GetCurrentProcess(), &process, &system)) return 1;
    for (; process != 0; process &= process - 1) n++;
    return n;
}

double jmi_threads_clock(void) {
    LARGE_INTEGER count, frequency;
    QueryPerformanceCounter(&count);
    QueryPerformanceFrequency(&frequency);
    return (double)count.QuadPart / (double)frequency.QuadPart;
}

#else

static void* worker_main(void* worker) {
    work((worker_t*)worker);
    return NULL;
}

static int start(worker_t* worker) {
    pthread_attr_t attributes;
    sigset_t all, old;
    int ret;

    if (pthread_attr_init(&attributes) != 0) return -1;
    pthread_attr_setstacksize(&attributes, STACK_SIZE);
    /* The signals of the host are for its own threads. */
    sigfillset(&all);
    pthread_sigmask(SIG_SETMASK, &all, &old);
    ret = pthread_create(&worker->handle, &attributes, worker_main, worker);
    pthread_sigmask(SIG_SETMASK, &old, NULL);
    pthread_attr_destroy(&attributes);
    return ret == 0 ? 0 : -1;
}

static void join(worker_t* worker) {
    pthread_join(worker->handle, NULL);
}

static int processors(void) {
    long n = sysconf(_SC_NPROCESSORS_ONLN);
#ifdef __linux__
    cpu_set_t set;
    FILE* file;
    if (sched_getaffinity(0, sizeof(set), &set) == 0) n = CPU_COUNT(&set);
    /* The limit of a container. */
    file = fopen("/sys/fs/cgroup/cpu.max", "r");
    if (file != NULL) {
        double quota, period;
        if (fscanf(file, "%lf %lf", &quota, &period) == 2 && period > 0 && quota / period < n) {
            n = (long)(quota / period);
        }
        fclose(file);
    }
#endif
    return n < 1 ? 1 : (int)n;
}

double jmi_threads_clock(void) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (double)now.tv_sec + 1e-9 * (double)now.tv_nsec;
}

#endif

int jmi_threads_available(void) {
    int n = processors();
    const char* limit = getenv("JMODELICA_NUM_THREADS");
    if (limit == NULL) limit = getenv("OMP_NUM_THREADS");
    if (limit != NULL && atoi(limit) > 0 && atoi(limit) < n) n = atoi(limit);
    return n < MAX_THREADS ? n : MAX_THREADS;
}

jmi_threads_t* jmi_threads_new(int n) {
    int i;
    jmi_threads_t* threads = (jmi_threads_t*)calloc(1, sizeof(jmi_threads_t));

    if (threads == NULL) return NULL;
    if (n < 1) n = 1;
    if (n > MAX_THREADS) n = MAX_THREADS;
    threads->workers = (worker_t*)calloc(n, sizeof(worker_t));
    if (threads->workers == NULL) {
        free(threads);
        return NULL;
    }
    mutex_init(&threads->mutex);
    condition_init(&threads->done);
#ifndef _WIN32
    threads->process = getpid();
#endif
    threads->n = 1;
    for (i = 1; i < n; i++) {
        worker_t* worker = &threads->workers[i];
        worker->threads = threads;
        worker->index = i;
        condition_init(&worker->wake);
        if (start(worker) != 0) {
            condition_destroy(&worker->wake);
            break;
        }
        threads->n = i + 1;
    }
    return threads;
}

int jmi_threads_count(const jmi_threads_t* threads) {
    return threads->n;
}

int jmi_threads_run(jmi_threads_t* threads, int n, jmi_threads_job_t job, void* data) {
    int i;

#ifndef _WIN32
    if (threads->process != getpid()) return -1;
#endif
    if (n > 1) {
        mutex_lock(&threads->mutex);
        threads->job = job;
        threads->data = data;
        threads->n_busy = n - 1;
        fegetenv(&threads->environment);
        for (i = 1; i < n; i++) {
            threads->workers[i].has_job = 1;
            condition_signal(&threads->workers[i].wake);
        }
        mutex_unlock(&threads->mutex);
    }
    job(data, 0);
    if (n > 1) {
        mutex_lock(&threads->mutex);
        while (threads->n_busy > 0) condition_wait(&threads->done, &threads->mutex);
        mutex_unlock(&threads->mutex);
    }
    return 0;
}

void jmi_threads_delete(jmi_threads_t* threads) {
    int i;

    if (threads == NULL) return;
#ifndef _WIN32
    /* In a fork there is nothing to wait for, and the state of the mutex is unknown. */
    if (threads->process == getpid())
#endif
    {
        mutex_lock(&threads->mutex);
        threads->stop = 1;
        for (i = 1; i < threads->n; i++) condition_signal(&threads->workers[i].wake);
        mutex_unlock(&threads->mutex);
        for (i = 1; i < threads->n; i++) {
            join(&threads->workers[i]);
            condition_destroy(&threads->workers[i].wake);
        }
        condition_destroy(&threads->done);
        mutex_destroy(&threads->mutex);
    }
    free(threads->workers);
    free(threads);
}

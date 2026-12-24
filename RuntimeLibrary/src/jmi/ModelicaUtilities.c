/*
    Copyright (C) 2009 Modelon AB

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

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include "ModelicaUtilities.h"
#include "jmi_global.h"

#define BUF_SIZE 1024
#define BUF_OVERRUN_TAG "..."

/* Write a message to a buffer of BUF_SIZE, with dots at the end if it does not fit. */
static void format_message(char* buf, const char* format, va_list args)
{
    int n = vsnprintf(buf, BUF_SIZE, format, args);
    if (n < 0 || n >= BUF_SIZE)
        strcpy(buf + BUF_SIZE - sizeof(BUF_OVERRUN_TAG), BUF_OVERRUN_TAG);
}

void ModelicaMessage(const char* string)
{
    /* TODO: This is an informative message, not a warning, but is rather important. Change once log level is made separate from message category. */
    jmi_global_log(1, "ModelicaMessage", "<msg:%s>", string);
}

void ModelicaFormatMessage(const char* format, ...)
{
    va_list args;
    va_start(args, format);
    ModelicaVFormatMessage(format, args);
    va_end(args);
}

void ModelicaVFormatMessage(const char* format, va_list args)
{
    char buf[BUF_SIZE];
    format_message(buf, format, args);
    ModelicaMessage(buf);
}

void ModelicaWarning(const char* string)
{
    jmi_global_log(1, "ModelicaWarning", "<msg:%s>", string);
}

void ModelicaFormatWarning(const char* format, ...)
{
    va_list args;
    va_start(args, format);
    ModelicaVFormatWarning(format, args);
    va_end(args);
}

void ModelicaVFormatWarning(const char* format, va_list args)
{
    char buf[BUF_SIZE];
    format_message(buf, format, args);
    ModelicaWarning(buf);
}

void ModelicaError(const char* string)
{
    jmi_global_log(1, "ModelicaError", "<msg:%s>", string);
    jmi_throw();
    jmi_global_log(1, "Error", "<msg:%s>", "Could not throw an exception from ModelicaError");
    /* The caller is compiled for a function that does not return. */
    abort();
}

void ModelicaFormatError(const char* format, ...)
{
    va_list args;
    va_start(args, format);
    ModelicaVFormatError(format, args);
    /* No va_end(), because this does not return. */
}

void ModelicaVFormatError(const char* format, va_list args)
{
    char buf[BUF_SIZE];
    format_message(buf, format, args);
    ModelicaError(buf);
}

char* ModelicaAllocateString(size_t len)
{
    char* c = ModelicaAllocateStringWithErrorReturn(len);
    if (c == NULL) {
        ModelicaFormatError("Could not allocate memory for string with length %lu.", (unsigned long) len);
    }
    return c;
}

char* ModelicaAllocateStringWithErrorReturn(size_t len)
{
    char* res = (char*) jmi_global_calloc(len + 1, sizeof(char));
    return res;
}

char* ModelicaDuplicateString(const char* str)
{
    return strcpy(ModelicaAllocateString(strlen(str)), str);
}

char* ModelicaDuplicateStringWithErrorReturn(const char* str)
{
    char* res = ModelicaAllocateStringWithErrorReturn(strlen(str));
    return res == NULL ? NULL : strcpy(res, str);
}

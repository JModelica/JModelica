/*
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
 * jmi_log_test.c tests of the log file, whose name contains the name that the simulator gives to the instance.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "jmi_log.h"

static int nbr_messages = 0;

static void assert_true(int should_be_true, const char* message) {
    if (!should_be_true) {
        fprintf(stderr, "%s\n", message);
        exit(EXIT_FAILURE);
    }
}

static void emit_log(jmi_callbacks_t* c, jmi_log_category_t category, jmi_log_category_t severest_category, char* message) {
    nbr_messages++;
}

static int is_log_category_emitted(jmi_callbacks_t* c, jmi_log_category_t category) {
    return 1;
}

/* Writes one message, and returns whether the log is still copied to a file after that. */
static int log_with_instance_name(const char* instance_name) {
    jmi_callbacks_t cb;
    jmi_log_t* log;
    int copied;

    memset(&cb, 0, sizeof cb);
    cb.log_options.logging_on_flag = 1;
    cb.log_options.log_level = 5;
    cb.log_options.copy_log_to_file_flag = 1;
    cb.emit_log = emit_log;
    cb.is_log_category_emitted = is_log_category_emitted;
    cb.allocate_memory = calloc;
    cb.free_memory = free;
    cb.model_name = "jmi_log_test";
    cb.instance_name = instance_name;

    log = jmi_log_init(&cb);
    nbr_messages = 0;
    jmi_log_node(log, logWarning, "Test", "<text:%s>", "\xC3\xA9 100%s");
    assert_true(nbr_messages > 0, "The message is missing");
    copied = cb.log_options.copy_log_to_file_flag;
    jmi_log_delete(log);
    return copied;
}

static void assert_file(const char* name) {
    FILE* file = fopen(name, "r");
    assert_true(file != NULL, name);
    fclose(file);
    remove(name);
}

int main(void) {
    static char long_name[100000];

    assert_true(log_with_instance_name("instance"), "There is no log file for an instance with a name");
    assert_file("jmi_log_test_instance.xml");
    assert_true(log_with_instance_name(""), "There is no log file for an instance with an empty name");
    assert_file("jmi_log_test_runtime_log.xml");
    assert_true(log_with_instance_name(NULL), "There is no log file for an instance without a name");
    assert_file("jmi_log_test_runtime_log.xml");

    /* No file system allows a file name of this length. The simulation has to go on without the file. */
    memset(long_name, 'a', sizeof long_name - 1);
    assert_true(!log_with_instance_name(long_name), "A log file has a name of 100000 characters");
    return EXIT_SUCCESS;
}

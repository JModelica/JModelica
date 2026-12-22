#!/usr/bin/env python
# -*- coding: utf-8 -*-

#    Copyright (C) 2014 Modelon AB
#
#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation, version 3 of the License.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.
#
#    You should have received a copy of the GNU General Public License
#    along with this program.  If not, see <http://www.gnu.org/licenses/>.
"""
Internal module, finds the JModelica installation to use.
"""

import os
import shutil


def find_home():
    """
    Find the directory of the JModelica installation. In order of preference:
    JMODELICA_HOME, the installation inside this package, and the one that the
    jmodelica command on the PATH belongs to.
    """
    chosen = os.environ.get('JMODELICA_HOME')
    if chosen:
        if not _is_home(chosen):
            raise EnvironmentError("JMODELICA_HOME is set to '%s', which is not a "
                                   "JModelica installation." % chosen)
        return os.path.abspath(chosen)

    inside = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'home')
    if _is_home(inside):
        return inside

    command = shutil.which('jmodelica')
    if command:
        home = os.path.dirname(os.path.dirname(os.path.realpath(command)))
        if _is_home(home):
            return home

    raise EnvironmentError("JModelica not found. Set JMODELICA_HOME to the directory "
                           "where you unpacked it.")


def _is_home(path):
    return os.path.isfile(os.path.join(path, 'lib', 'Compiler.jar'))

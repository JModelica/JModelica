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
The modules algorithm_drivers, core and io, under the name that they have in
JModelica.org. They are those of PyFMI, which must be installed, and not copies:
pymodelica.common.io.VariableNotFoundError is what a result from PyFMI raises.
"""

import sys

try:
    from pyfmi.common import algorithm_drivers, core, io
except ImportError as e:
    raise ImportError("pymodelica.common needs PyFMI: conda install -c conda-forge pyfmi") from e

__all__ = ['algorithm_drivers', 'core', 'io']

# For "import pymodelica.common.io" and "from pymodelica.common.io import ...".
for _name in __all__:
    sys.modules[__name__ + '.' + _name] = globals()[_name]

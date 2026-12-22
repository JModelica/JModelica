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
The JModelica.org Python package for working with simulation and optimization of
FMUs <http:/www.jmodelica.org/>

What works is pyjmi.log, pyjmi.optimization.dfo, and with PyFMI also pyjmi.ukf and
pyjmi.common. The rest needs Optimica and CasADi, and does not work on Python 3 yet:
https://github.com/JModelica/JModelica/issues/24
"""

import os

# Expose load_fmu from pymodelica which handles loading
from pymodelica import load_fmu, __version__

__all__ = ['load_fmu', 'get_files_path']

_OPTIMICA = ('OptimizationProblem', 'transfer_to_casadi_interface',
             'transfer_optimization_problem', 'transfer_model', 'CasadiModel')

def __getattr__(name):
    # Say what the matter is to a script that was written for JModelica.org 2.14.
    if name in _OPTIMICA:
        raise ImportError("pyjmi.%s needs Optimica and CasADi, which JModelica does not "
                          "support on Python 3 yet: "
                          "https://github.com/JModelica/JModelica/issues/24" % name)
    raise AttributeError("module 'pyjmi' has no attribute %r" % name)

def get_files_path():
    """Get the absolute path to the example files directory. They are in the
    source code of JModelica, and not in the package that pip installs."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'examples', 'files')

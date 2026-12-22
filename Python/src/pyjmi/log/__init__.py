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
The JModelica Python log analysis toolkit. 

An FMU from JModelica logs what its solvers do as XML, one piece per log
message. How much depends on its parameter _log_level: 4 is information, 5 adds
the iterations of the nonlinear solvers, and 6 is everything. To get a log with
PyFMI and find the equation solves in it::

    model = load_fmu(fmu, log_file_name='log.txt', log_level=5)
    model.set('_log_level', 5)
    model.simulate()

    for solve in gather_solves(parse_jmi_log('log.txt')):
        for block_solve in solve.block_solves:
            print(solve.t, block_solve.block, len(block_solve.iterations))

With FMI 2.0, do not call model.set_debug_logging(True): PyFMI then lowers its
own log level to warnings, and the solver messages are not among those.
"""

from .parser import parse_xml_log, parse_jmi_log, extract_jmi_log
from .jmi_log import gather_solves
from .prettyprinter import prettyprint, prettyprint_to_file

__all__ = ['parse_xml_log', 'parse_jmi_log', 'extract_jmi_log', 'gather_solves',
           'prettyprint', 'prettyprint_to_file']

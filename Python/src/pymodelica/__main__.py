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
The jmodelica command, for an installation with pip.
"""

import os
import subprocess
import sys

from .home import find_home


def main():
    launcher = 'jmodelica.bat' if sys.platform == 'win32' else 'jmodelica'
    command = [os.path.join(find_home(), 'bin', launcher)] + sys.argv[1:]
    return subprocess.call(command)


if __name__ == '__main__':
    sys.exit(main())

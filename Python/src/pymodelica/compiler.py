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
Module containing convenience functions for compiling models.
"""

import os
import shutil
import sys
from subprocess import Popen, PIPE
import subprocess

from .compiler_logging import CompilerLogHandler
from .compiler_exceptions import JError
from .compiler_exceptions import IllegalCompilerArgumentError
from .compiler_exceptions import IllegalLogStringError
from .home import find_home


def compile_fmu(class_name, file_name=[], compiler='auto', target='me', version='2.0',
                platform='auto', compiler_options={}, compile_to='.',
                compiler_log_level='warning', separate_process=True, jvm_args=''):
    """
    Compile a Modelica model to an FMU.

    A model class name must be passed, all other arguments have default values.
    The different scenarios are:

    * Only class_name is passed:
        - Class is assumed to be in MODELICAPATH.

    * class_name and file_name is passed:
        - file_name can be a single path as a string or a list of paths
          (strings). The paths can be file or library paths.
        - Default compiler setting is 'auto' which means that the appropriate
          compiler will be selected based on model file ending, i.e.
          ModelicaCompiler if a .mo file and OptimicaCompiler if a .mop file is
          found in file_name list.

    The compiler target is 'me' by default which means that the shared
    file contains the FMI for Model Exchange API. Setting this parameter to
    'cs' will generate an FMU containing the FMI for Co-Simulation API.

    Parameters::

        class_name --
            The name of the model class.

        file_name --
            A path (string) or paths (list of strings) to model files and/or
            libraries.
            Default: Empty list.

        compiler --
            The compiler used to compile the model. The different options are:
              - 'auto': the compiler is selected automatically depending on
                 file ending
              - 'modelica': the ModelicaCompiler is used
              - 'optimica': the OptimicaCompiler is used
            Default: 'auto'

        target --
            Compiler target. Possible values are 'me', 'cs' or 'me+cs'.
            Default: 'me'

        version --
            The FMI version. Valid options are '1.0' and '2.0'.
            Default: '2.0'

        platform --
            Set platform, controls whether a 32 or 64 bit FMU is generated. This
            option is only available for Windows.
            Valid options are:
              - 'auto': platform is selected automatically. This is the only
                valid option for linux and darwin.
              - 'win32': generate a 32 bit FMU
              - 'win64': generate a 64 bit FMU
            Default: 'auto'

        compiler_options --
            Options for the compiler.
            Default: Empty dict.

        compile_to --
            Specify target file or directory. If file, any intermediate directories
            will be created if they don't exist. Furthermore, the Modelica model will
            be renamed to this name. If directory, the path given must exist and the model
            will keep its original name.
            Default: Current directory.

        compiler_log_level --
            Set the logging for the compiler. Takes a comma separated list with
            log outputs. Log outputs start with a flag :'warning'/'w',
            'error'/'e', 'verbose'/'v', 'info'/'i' or 'debug'/'d'. The log can
            be written to file by appended flag with a colon and file name.
            Default: 'warning'

        separate_process --
            Run the compilation of the model in a separate process.
            Uses the Java runtime that comes with JModelica, unless the
            environment variable SEPARATE_PROCESS_JVM names another one. False
            is not supported at the moment.
            Default: True

        jvm_args --
            String of arguments to be passed to the JVM when compiling in a
            separate process.
            Default: Empty string


    Returns::

        A compilation result, represents the name of the FMU which has been
        created and a list of warnings that was raised.

    """
    if (target != "me" and target != "cs" and target != "me+cs"):
        raise IllegalCompilerArgumentError("Unknown target '" + target + "'. Use 'me', 'cs' or 'me+cs' to compile an FMU.")
    return _compile_unit(class_name, file_name, compiler, target, version,
                platform, compiler_options, compile_to, compiler_log_level,
                separate_process, jvm_args)

def compile_fmux(class_name, file_name=[], compiler='auto', compiler_options={},
                 compile_to='.', compiler_log_level='warning', separate_process=True,
                 jvm_args=''):
    """
    Compile a Modelica model to an FMUX.

    A model class name must be passed, all other arguments have default values.
    The different scenarios are:

    * Only class_name is passed:
        - Class is assumed to be in MODELICAPATH.

    * class_name and file_name is passed:
        - file_name can be a single path as a string or a list of paths
          (strings). The paths can be to files or libraries


    Parameters::

        class_name --
            The name of the model class.

        file_name --
            A path (string) or paths (list of strings) to model files and/or
            libraries.
            Default: Empty list.

        compiler --
            The compiler used to compile the model.
            Default: 'auto'

        compiler_options --
            Options for the compiler.
            Default: Empty dict.

        compile_to --
            Specify target file or directory. If file, any intermediate directories
            will be created if they don't exist. Furthermore, the Modelica model will
            be renamed to this name. If directory, the path given must exist and the model
            will keep its original name.
            Default: Current directory.

        compiler_log_level --
            Set the logging for the compiler. Takes a comma separated list with
            log outputs. Log outputs start with a flag :'warning'/'w',
            'error'/'e', 'verbose'/'v', 'info'/'i' or 'debug'/'d'. The log can
            be written to file by appended flag with a colon and file name.
            Default: 'warning'

        separate_process --
            Run the compilation of the model in a separate process.
            Uses the Java runtime that comes with JModelica, unless the
            environment variable SEPARATE_PROCESS_JVM names another one. False
            is not supported at the moment.
            Default: True

        jvm_args --
            String of arguments to be passed to the JVM when compiling in a
            separate process.
            Default: Empty string

    Returns::

        A compilation result, represents the name of the FMUX which has been
        created and a list of warnings that was raised.

    """
    return _compile_unit(class_name, file_name, compiler, 'fmux', None, 'auto',
                compiler_options, compile_to, compiler_log_level,
                separate_process, jvm_args)

def _compile_unit(class_name, file_name, compiler, target, version,
                platform, compiler_options, compile_to, compiler_log_level,
                separate_process, jvm_args):
    """
    Helper function for compile_fmu and compile_fmux.
    """
    if not separate_process:
        raise NotImplementedError("Compiling inside the Python process is not "
            "supported at the moment. Leave out separate_process=False.")
    return compile_separate_process(class_name, file_name, compiler, target, version, platform,
                                    compiler_options, compile_to, compiler_log_level, jvm_args)

def compile_separate_process(class_name, file_name=[], compiler='auto', target='me', version='1.0',
                             platform='auto', compiler_options={}, compile_to='.',
                             compiler_log_level='warning', jvm_args=''):
    """
    Compile model in separate process.
    See _get_separate_JVM for which Java is used.

    Parameters::

        class_name --
            The name of the model class.

        file_name --
            A path (string) or paths (list of strings) to model files and/or
            libraries. Supports only be .mo files.
            Default: Empty list.

        compiler --
            The compiler used to compile the model. The different options are:
              - 'auto': the compiler is selected automatically depending on
                 file ending
              - 'modelica': the ModelicaCompiler is used
              - 'optimica': the OptimicaCompiler is used
            Default: 'auto'

        target --
            Compiler target. Valid options are 'me', 'cs' or 'fmux'.
            Default: 'me'
            
        version --
            The FMI version. Valid options are '1.0' and '2.0'.

        platform --
            Set platform, controls whether a 32 or 64 bit FMU is generated. This
            option is only available for Windows.
            Valid options are:
              - 'auto': platform is selected automatically. This is the only
                valid option for linux and darwin.
              - 'win32': generate a 32 bit FMU
              - 'win64': generate a 64 bit FMU
            Default: 'auto'

        compiler_options --
            Options for the compiler.
            Default: Empty dict.

        compile_to --
            Specify target file or directory. If file, any intermediate directories
            will be created if they don't exist. Furthermore, the Modelica model will
            be renamed to this name. If directory, the path given must exist and the model
            will keep its original name.
            Default: Current directory.

        compiler_log_level --
            Set the logging for the compiler. Takes a comma separated list with
            log outputs. Log outputs start with a flag :'warning'/'w',
            'error'/'e', 'verbose'/'v', 'info'/'i' or 'debug'/'d'. The log can
            be written to file by appended flag with a colon and file name.
            Default: 'warning'

        jvm_args --
            String of arguments to be passed to the JVM when compiling in a
            separate process.
            Default: Empty string

    Returns::
        A CompilerResult object with the name of the generated unit (or 'None' if no unit was generated)
        and a list of warnings given by the compiler.
    """
    home = find_home()
    env = _environment(home)

    if isinstance(file_name, (str, os.PathLike)):
        file_name = [file_name]
    file_name = [os.fspath(f) for f in file_name]

    if _which_compiler(file_name, compiler) == 'OPTIMICA':
        raise IllegalCompilerArgumentError("The Optimica compiler is not "
            "included in this version of JModelica yet.")

    # The stack is for deeply nested models. What the user asks for comes last,
    # so that it takes precedence.
    cmd = [_get_separate_JVM(home), '-Xss32m']
    cmd += env.get('JMODELICA_JAVA_OPTS', '').split() + jvm_args.split()
    cmd += ['-cp', os.path.join(home, 'lib', '*'),
            'org.jmodelica.modelica.compiler.ModelicaCompiler']
    cmd.append('-log=' + _gen_log_level(compiler_log_level))
    if compiler_options:
        cmd.append('-opt=' + _gen_compiler_options(compiler_options))
    cmd.append('-target=' + target)
    if version is not None:
        cmd.append('-version=' + str(version))
    if platform != 'auto':
        cmd.append('-platform=' + platform)
    cmd.append('-out=' + os.fspath(compile_to))
    cmd.append(','.join(file_name))
    cmd.append(class_name)

    if sys.platform == 'win32':
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    else:
        si = None
    process = Popen(cmd, env=env, stderr=PIPE, encoding='utf-8', errors='replace',
                    startupinfo=si)
    log = CompilerLogHandler()
    log.start(process.stderr)
    try:
        process.wait()
    finally:
        # Raises an exception if the log has errors.
        result = log.end()
        process.stderr.close()
    if process.returncode != 0:
        raise JError("The compiler failed without an error message (exit code %d)."
                     % process.returncode)
    return result

def _environment(home):
    """
    Helper function. The environment variables for the compiler process, as the
    jmodelica command sets them.
    """
    env = dict(os.environ)
    env['JMODELICA_HOME'] = home
    path = [os.path.join(home, 'ThirdParty', 'MSL')]
    if env.get('MODELICAPATH'):
        path.append(env['MODELICAPATH'])
    env['MODELICAPATH'] = os.pathsep.join(path)

    if sys.platform == 'win32':
        # The C compiler that comes with JModelica. It finds its DLLs through PATH.
        shipped = os.path.join(home, 'ucrt64')
        if not env.get('MINGW_HOME') and os.path.isdir(shipped):
            env['MINGW_HOME'] = shipped
        if env.get('MINGW_HOME'):
            env['PATH'] = os.path.join(env['MINGW_HOME'], 'bin') + os.pathsep + env.get('PATH', '')
    return env

def _gen_compiler_options(compiler_options):
    """
    Helper function. Takes compiler options dict and generates a string with
    options so the Java compiler understands it.
    """
    def to_string(value):
        if isinstance(value, bool):
            return 'true' if value else 'false'
        if isinstance(value, (list, tuple)):
            return os.pathsep.join(str(v) for v in value)
        return str(value)

    # opt1:val1,opt2:val2
    return ','.join('%s:%s' % (k, to_string(v)) for k, v in compiler_options.items())

def _gen_log_level(log_string):
    """
    Helper function. Takes log level as accepted by Python and generates a string
    which is understood by the Java compiler.
    """
    if "|stderr" in log_string:
        raise IllegalLogStringError("Piping compiler log to stderr is not allowed in separate process.")
    if len(log_string) == 0:
        log_string = 'w'
    log_string += ",w|xml|stderr"
    return log_string

def _get_separate_JVM(home):
    """
    Helper function for getting the path to the Java to compile with. In order of
    preference: SEPARATE_PROCESS_JVM, which can be the directory of a Java
    installation or the java executable itself, the runtime that comes with
    JModelica, JAVA_HOME, and the java on the PATH.
    """
    exe = 'java.exe' if sys.platform == 'win32' else 'java'

    chosen = os.environ.get('SEPARATE_PROCESS_JVM')
    if chosen:
        for java in (chosen, os.path.join(chosen, 'bin', exe)):
            if os.path.isfile(java):
                return java
        raise JError("SEPARATE_PROCESS_JVM is set to '%s', where there is no Java." % chosen)

    candidates = [os.path.join(home, 'runtime', 'bin', exe)]
    if os.environ.get('JAVA_HOME'):
        candidates.append(os.path.join(os.environ['JAVA_HOME'], 'bin', exe))
    for java in candidates:
        if os.path.isfile(java):
            return java
    java = shutil.which('java')
    if java is None:
        raise JError("No Java found. Set JAVA_HOME to the directory of a Java installation.")
    return java

def _which_compiler(files, selection_mode='auto'):
    # if selection_mode is 'auto' - detect file suffix
    if selection_mode == 'auto':
        comp = 'MODELICA'
        for f in files:
            basename, ext = os.path.splitext(f)
            if ext == '.mop':
                comp = 'OPTIMICA'
                break
    else:
        if selection_mode.lower() == 'modelica':
            comp = 'MODELICA'
        elif selection_mode.lower() == 'optimica':
            comp = 'OPTIMICA'
        else:
            raise IllegalCompilerArgumentError("Unknown compiler '" + selection_mode + "'. Use 'auto', 'modelica' or 'optimica'.")

    return comp

def load_fmu(fmu, **options):
    """
    Load an FMU with PyFMI, which must be installed. Takes the same options as
    pyfmi.load_fmu.
    """
    try:
        import pyfmi
    except ImportError as e:
        raise ImportError("load_fmu needs PyFMI: conda install -c conda-forge pyfmi") from e
    return pyfmi.load_fmu(fmu, **options)

class CompilerResult(str):
    """
    This class is returned after a successful compilation. The class extends
    the native python string class, so it is possible to manipulate this object
    as an string. The string equals the name of the generated object. It is also
    possible to retreive warnings that was given during compilation.
    """
    def __new__(cls, fmuName, warnings):
        """
        Creates a new result object.

        Parameters:
            fmuName --
                The name of the generated fmu.

            warnings --
                A list of compilation warnings.
        """
        obj = str.__new__(cls, fmuName)
        obj.warnings = warnings
        return obj

    def get_warnings(self):
        """
        Returns the list of warnings.
        """
        return self.warnings


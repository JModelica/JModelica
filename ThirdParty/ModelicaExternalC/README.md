# External C sources of the Modelica Standard Library 4.1.0

`C-Sources` is `Modelica/Resources/C-Sources` of the [Modelica Standard Library](https://github.com/modelica/ModelicaStandardLibrary), tag v4.1.0, without changes. `LICENSE` (BSD 3-Clause) is from there too. `C-Sources/zlib` has its own licence, in its `README`.

The runtime library is built from these files, for all versions of the Modelica Standard Library: they have all functions that 3.2.2, in `ThirdParty/MSL`, calls, with the same arguments, and those that 4.1.0 added. `ThirdParty/MSL` still has the C sources that it came with, but nothing compiles them.

To update, replace the directory by that of a newer version. `RuntimeLibrary/src/jmi/ModelicaUtilities.c` has to define every function in `ModelicaUtilities.h`.

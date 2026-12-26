# External C sources of the Modelica Standard Library 4.1.0

The runtime library is built from `Modelica/Resources/C-Sources` of the [Modelica Standard Library](https://github.com/modelica/ModelicaStandardLibrary), tag v4.1.0, without changes. `ThirdParty/CMakeLists.txt` downloads the release archive into the build directory and installs its `LICENSE` (BSD 3-Clause) with the libraries. `C-Sources/zlib` has its own licence, in its `README`.

The library is built from these files for all versions of the Modelica Standard Library: they have all functions that 3.2.2, in `ThirdParty/MSL`, calls, with the same arguments, and those that 4.1.0 added. `ThirdParty/MSL` still has the C sources that it came with, but nothing compiles them.

To update, name the archive of a newer version and its SHA-256 in `ThirdParty/CMakeLists.txt`, and publish it in [third-party-archives](https://github.com/JModelica/third-party-archives). `RuntimeLibrary/src/jmi/ModelicaUtilities.c` has to define every function in `ModelicaUtilities.h`.

package BundleTests
  "Models with known solutions, one for each part of the runtime a bundle has to ship"

  model Decay "CVODE. x(t) = exp(-t)"
    Real x(start = 1, fixed = true);
  equation
    der(x) = -x;
  end Decay;

  model NonlinearLoop "KINSOL. The residual of a two-equation nonlinear system stays zero"
    Real x(start = 0, fixed = true);
    Real y(start = 0.5);
    Real z(start = 0.5);
    output Real residual;
  equation
    der(x) = 1;
    y + exp(z) = 2 + x;
    z + y * y * y = 1 + sin(x);
    residual = abs(y + exp(z) - 2 - time) + abs(z + y ^ 3 - 1 - sin(time));
  end NonlinearLoop;

  model LinearSystem "LAPACK, through Modelica.Math. A * u = b has the solution {1, 2, 3}"
    parameter Real A[3, 3] = [4, 1, 0; 1, 3, 1; 0, 1, 2];
    Real u[3];
    output Real error;
  equation
    u = Modelica.Math.Matrices.solve(A, {6, 10, 8 + 0 * time});
    error = abs(u[1] - 1) + abs(u[2] - 2) + abs(u[3] - 3);
  end LinearSystem;

  model SparseLoop "Sparse Jacobian, for a linear loop that solves more than 100 variables. Every x is 1"
    parameter Integer n = 250;
    Real a = 0.5 + 0.1 * sin(time);
    Real x[n];
    output Real error;
  equation
    x[1] = a * x[n] + 1 - a;
    for i in 2:n loop
      x[i] = a * x[i - 1] + 1 - a;
    end for;
    error = max(abs(x[i] - 1) for i in 1:n);
  end SparseLoop;

  model HeatRod "Sparse Jacobian of the integrator. The first mode of the rod decays by itself"
    parameter Integer n = 200;
    parameter Real k = n ^ 2;
    final parameter Real pi = 2 * asin(1);
    final parameter Real rate = 4 * k * sin(pi / (2 * (n + 1))) ^ 2;
    Real T[n](start = {sin(pi * i / (n + 1)) for i in 1:n}, each fixed = true);
    discrete Real half(start = -1, fixed = true) "Time at which the middle has cooled down by half";
    output Real error;
  equation
    der(T[1]) = k * (T[2] - 2 * T[1]);
    for i in 2:n - 1 loop
      der(T[i]) = k * (T[i - 1] - 2 * T[i] + T[i + 1]);
    end for;
    der(T[n]) = k * (T[n - 1] - 2 * T[n]);
    when T[100] < 0.5 * sin(pi * 100 / (n + 1)) then
      half = rate * time;
    end when;
    error = max(abs(T[i] - sin(pi * i / (n + 1)) * exp(-rate * time)) for i in 1:n);
  end HeatRod;

  model NonlinearStates "KINSOL in each evaluation for CVODE's Jacobian. The solution is z = x, x = exp(-a * t)"
    parameter Integer n = 20;
    parameter Real a[n] = {i / 10 for i in 1:n};
    Real x[n](each start = 1, each fixed = true);
    Real z[n](each start = 0.5);
    output Real error = max(abs(x - exp(-a * time)));
  equation
    for i in 1:n loop
      z[i] + 0.1 * z[i]^3 + sum(z) / n = x[i] + 0.1 * x[i]^3 + sum(x) / n;
      der(x[i]) = -a[i] * z[i];
    end for;
  end NonlinearStates;

  model Diodes "Diodes that share a resistor. The solver needs a new Jacobian for the loop at some steps, but not at all"
    constant Real pi = 3.14159265358979;
    parameter Integer n = 4;
    Real u[n](each start = 0, each fixed = true) "Of a capacitor of 1e-5 F, with 100 Ohm in parallel";
    Real v[n](each start = 0) "Of the diode";
    Real i[n];
  equation
    for k in 1:n loop
      i[k] = 1e-14 * (exp(v[k] / 0.05) - 1) + 1e-5 * v[k];
      10 * sin(2 * pi * 1000 * k * time) - u[k] = v[k] + i[k] + 10 * sum(i);
      1e-5 * der(u[k]) = i[k] - u[k] / 100;
    end for;
  end Diodes;

  model DynamicStates "A pendulum in Cartesian coordinates. Its state has to change between x and y"
    parameter Real L = 1;
    parameter Real g = 9.81;
    Real x(start = 0.8, fixed = true);
    Real y(start = -0.6);
    Real vx(start = 0, fixed = true);
    Real vy;
    Real lambda;
  equation
    der(x) = vx;
    der(y) = vy;
    der(vx) = lambda * x;
    der(vy) = lambda * y - g;
    x ^ 2 + y ^ 2 = L ^ 2;
  end DynamicStates;

  model Bounce "State events. The first impact is at sqrt(2 * h / g) = 0.4515 s"
    parameter Real g = 9.81;
    Real h(start = 1, fixed = true);
    Real v(start = 0, fixed = true);
    discrete Real firstImpact(start = -1, fixed = true);
  equation
    der(h) = v;
    der(v) = -g;
    when h < 0 then
      reinit(v, -0.5 * pre(v));
      firstImpact = if pre(firstImpact) < 0 then time else pre(firstImpact);
    end when;
  end Bounce;

  model Clocks "Clocked partitions. At the k-th tick, counted from 0, x = 0.9 ^ k and f = 1 - 0.9 ^ k"
    Real x(start = 1, fixed = true);
    Real u;
    Real f(start = 0);
    Real df "The derivative of f, from index reduction";
    Real fd;
    Integer n(start = 0);
    discrete Real slow;
  equation
    u = -sample(x, Clock(1, 10));
    der(x) = hold(u);
    when Clock(Clock(1, 10), solverMethod = "ExplicitEuler") then
      der(f) = sample(1.0) - f;
      fd = 2 * f;
      der(fd) = df;
    end when;
    when Clock(1, 10) then
      n = previous(n) + 1;
    end when;
    slow = subSample(n, 4);
  end Clocks;

  model ClockedLoop "x = 1.5 with a = 2. With a = 0 the first equation does not give x, and x ^ 3 = 0.375"
    parameter Real a = 2;
    Real x(start = 1);
    Real y;
    Real s;
    Real held;
  equation
    s = sample(1.0, Clock(1, 10));
    y = 0.5 * s - a * x;
    x ^ 3 + y = 0.875 * s;
    held = hold(x);
  end ClockedLoop;

  model MergedLoop "Only x and y are in the loop. At the tick, x = u and y = 1 / u"
    discrete Real u;
    discrete Real x(start = 1);
    discrete Real y(start = 0.5);
  equation
    when sample(0, 1) then
      u = time + 1;
      x = y ^ 3 + u - 1 / u ^ 3;
      y = 1 / u + u ^ 2 - x ^ 2;
    end when;
  end MergedLoop;
  model LimitedStates "The states x stay at 1. The derivatives are not a number for more than 1"
    parameter Integer n = 9;
    Real x[n](each start = 1, each fixed = true);
    Real z(start = 2, fixed = true);
    Real s = sum(x) / n;
  equation
    for i in 1:n loop
      der(x[i]) = 0.1 * (s - 1) + i * (1 - x[i]) + (1 - x[i]) ^ 1.5;
    end for;
    der(z) = 50 * (s - z);
  end LimitedStates;
  model InitialPre "At the start u = 3, x = 6 and y = 7. From 0.5 on, u = 4, x = 14 and y = 22"
    discrete Real u(start = 3, fixed = true);
    discrete Real x(start = 1);
    discrete Real y(start = 2);
  initial equation
    pre(x) = 2 * u;
    pre(y) = x + 1;
  equation
    when time >= 0.5 then
      u = pre(u) + 1;
      x = pre(x) + 2 * u;
      y = pre(y) + x + 1;
    end when;
  end InitialPre;
  model Table "ModelicaStandardTables. Linear interpolation of t^2 between 0, 1 and 2"
    Modelica.Blocks.Sources.CombiTimeTable table(table = [0, 0; 1, 1; 2, 4]);
    output Real y;
  equation
    y = table.y[1];
  end Table;

  model Table4 "The functions for tables that the Modelica Standard Library has since version 4"
    class ExternalTable
      extends ExternalObject;
      function constructor
        input Real table[:, 2];
        input Integer columns[:] = {2};
        output ExternalTable result;
        external "C" result = ModelicaStandardTables_CombiTable1D_init3("NoName", "NoName", table,
            size(table, 1), size(table, 2), columns, size(columns, 1), 1, 2, 0, ",", 0)
          annotation (Include="#include \"ModelicaStandardTables.h\"",
            Library={"ModelicaStandardTables", "ModelicaIO", "ModelicaMatIO", "zlib"});
      end constructor;
      function destructor
        input ExternalTable table;
        external "C" ModelicaStandardTables_CombiTable1D_close(table)
          annotation (Include="#include \"ModelicaStandardTables.h\"",
            Library={"ModelicaStandardTables", "ModelicaIO", "ModelicaMatIO", "zlib"});
      end destructor;
    end ExternalTable;

    function value
      input ExternalTable table;
      input Real u;
      output Real y;
      external "C" y = ModelicaStandardTables_CombiTable1D_getValue(table, 1, u)
        annotation (Include="#include \"ModelicaStandardTables.h\"",
          Library={"ModelicaStandardTables", "ModelicaIO", "ModelicaMatIO", "zlib"});
    end value;

    function lastAbscissa
      input ExternalTable table;
      output Real u;
      external "C" u = ModelicaStandardTables_CombiTable1D_maximumAbscissa(table)
        annotation (Include="#include \"ModelicaStandardTables.h\"",
          Library={"ModelicaStandardTables", "ModelicaIO", "ModelicaMatIO", "zlib"});
    end lastAbscissa;

    ExternalTable table = ExternalTable([0, 0; 1, 1; 2, 4]);
    output Real y;
    output Real last;
  equation
    y = value(table, time);
    last = lastAbscissa(table);
  end Table4;

  model Messages "Messages with percent signs, and longer than the buffers in the runtime"
    function send
      input Integer n "Number of characters of the second message";
      output Real y;
      external "C" y = send_messages(n) annotation (Include="
#include <stdlib.h>
#include <string.h>
#include \"ModelicaUtilities.h\"
static double send_messages(int n) {
    char* text = (char*)malloc(n + 1);
    memset(text, 'a', n);
    text[n] = 0;
    ModelicaMessage(\"Load 100%s of 5%d\");
    ModelicaMessage(text);
    free(text);
    return 1;
}");
    end send;
    parameter Integer n = 100000;
    Real x(start = 0, fixed = true);
    discrete Real y(start = 0, fixed = true);
  equation
    der(x) = 1;
    when initial() then
      y = send(n);
    end when;
  end Messages;
end BundleTests;

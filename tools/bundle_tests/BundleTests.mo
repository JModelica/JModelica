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

  model Table "ModelicaStandardTables. Linear interpolation of t^2 between 0, 1 and 2"
    Modelica.Blocks.Sources.CombiTimeTable table(table = [0, 0; 1, 1; 2, 4]);
    output Real y;
  equation
    y = table.y[1];
  end Table;
end BundleTests;

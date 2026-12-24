/*
    This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, version 3 of the License.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with this program.  If not, see <http://www.gnu.org/licenses/>.
*/

/* 
 * These classes have the names of built-in functions and types, and are not in a package. That is allowed,
 * since the built-in ones are in a scope outside of all others.
 */
function hold
    input Real u;
    output Real y;
algorithm
    y := 7 * u;
end hold;

function interval
    input Real a;
    input Real b;
    output Real y;
algorithm
    y := b - a;
end interval;

function sample
    input Real u;
    output Real y;
algorithm
    y := 3 * u;
end sample;

function edge
    input Real u;
    output Real y;
algorithm
    y := 5 * u;
end edge;

function min
    input Real u[:];
    output Real y;
algorithm
    y := u[1];
end min;

block Clock
    parameter Real offset = 1;
    output Real y;
equation
    y = offset + time;
end Clock;


package BuiltInNameTests


model TopLevel1
    Real a = hold(time);
    Real b = interval(1, time);
    Real c = sample(time) + abs(time);
    Real d = edge(time);
    Real e = min({time, 1});
    Clock f(offset = 3);

annotation(__JModelica(UnitTesting(tests={
    FlatteningTestCase(
        name="TopLevel1",
        description="Classes at the top level with the names of built-in functions",
        flatModel="
fclass BuiltInNameTests.TopLevel1
 Real a = hold(time);
 Real b = interval(1, time);
 Real c = sample(time) + abs(time);
 Real d = edge(time);
 Real e = min({time, 1});
 parameter Real f.offset = 3 /* 3 */;
 Real f.y;
equation
 f.y = f.offset + time;

public
 function hold
  input Real u;
  output Real y;
 algorithm
  y := 7 * u;
  return;
 end hold;

 function interval
  input Real a;
  input Real b;
  output Real y;
 algorithm
  y := b - a;
  return;
 end interval;

 function sample
  input Real u;
  output Real y;
 algorithm
  y := 3 * u;
  return;
 end sample;

 function edge
  input Real u;
  output Real y;
 algorithm
  y := 5 * u;
  return;
 end edge;

 function min
  input Real[:] u;
  output Real y;
 algorithm
  y := u[1];
  return;
 end min;

end BuiltInNameTests.TopLevel1;
")})));
end TopLevel1;


end BuiltInNameTests;

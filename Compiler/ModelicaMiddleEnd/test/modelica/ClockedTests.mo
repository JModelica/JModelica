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

within ;
package ClockedTests

package Events

model Previous1
    Integer n(start=0);
equation
    when Clock(1, 10) then
        n = previous(n) + 1;
    end when;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_Previous1",
        description="When clause with a clock",
        flatModel="
fclass ClockedTests.Events.Previous1
 discrete Integer n(start = 0,fixed = true);
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Integer _sampleItr_1;
initial equation
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / 0.1);
 pre(n) = 0;
equation
 n = if _clock_2_tick and not pre(_clock_2_tick) then pre(n) + 1 else pre(n);
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.Previous1;
")})));
end Previous1;


model SampleHold1
    Real x(start=1, fixed=true);
    Real xd;
    Real u;
equation
    xd = sample(x, Clock(0.1));
    u = hold(xd);
    der(x) = -u;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_SampleHold1",
        description="Sample a continuous-time variable and hold the result",
        flatModel="
fclass ClockedTests.Events.SampleHold1
 Real x(start = 1,fixed = true);
 discrete Real xd(fixed = true);
 Real u;
 discrete Boolean _clock_1_tick;
 initial parameter Real _clock_2_start_time(fixed = false);
 discrete Integer _sampleItr_1;
initial equation
 _clock_2_start_time = time;
 pre(_clock_1_tick) = false;
 _sampleItr_1 = if time < _clock_2_start_time then 0 else ceil((time - _clock_2_start_time) / 0.1);
 x = 1;
 pre(xd) = 0.0;
equation
 xd = if _clock_1_tick and not pre(_clock_1_tick) then pre(x) else pre(xd);
 der(x) = - u;
 u = xd;
 _clock_1_tick = not initial() and time >= _clock_2_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_1_tick and not pre(_clock_1_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_2_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.SampleHold1;
")})));
end SampleHold1;


model ArraySample1
    Real x[2] = {time, 2 * time};
    Real y[2](each start=0);
equation
    y = previous(y) + sample(x, Clock(1, 10));

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_ArraySample1",
        description="Clocked operators with array arguments",
        flatModel="
fclass ClockedTests.Events.ArraySample1
 Real x[1];
 Real x[2];
 discrete Real y[1](start = 0,fixed = true);
 discrete Real y[2](start = 0,fixed = true);
 discrete Boolean _clock_1_tick;
 initial parameter Real _clock_2_start_time(fixed = false);
 discrete Integer _sampleItr_1;
initial equation
 _clock_2_start_time = time;
 pre(_clock_1_tick) = false;
 _sampleItr_1 = if time < _clock_2_start_time then 0 else ceil((time - _clock_2_start_time) / 0.1);
 pre(y[1]) = 0;
 pre(y[2]) = 0;
equation
 y[1] = if _clock_1_tick and not pre(_clock_1_tick) then pre(y[1]) + pre(x[1]) else pre(y[1]);
 y[2] = if _clock_1_tick and not pre(_clock_1_tick) then pre(y[2]) + pre(x[2]) else pre(y[2]);
 x[1] = time;
 x[2] = 2 * x[1];
 _clock_1_tick = not initial() and time >= _clock_2_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_1_tick and not pre(_clock_1_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_2_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.ArraySample1;
")})));
end ArraySample1;


model RealParameter1
    parameter Real T = 0.1;
    Real y;
equation
    y = sample(time, Clock(T));

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_RealParameter1",
        description="An interval that is not known until the simulation starts",
        flatModel="
fclass ClockedTests.Events.RealParameter1
 parameter Real T = 0.1 /* 0.1 */;
 discrete Real y(fixed = true);
 Real _clock_1_arg;
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Integer _sampleItr_1;
initial equation
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / T);
 pre(y) = 0.0;
equation
 y = if _clock_2_tick and not pre(_clock_2_tick) then pre(_clock_1_arg) else pre(y);
 _clock_1_arg = time;
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * T;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * T, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.RealParameter1;
")})));
end RealParameter1;


model Rates1
    Real x;
    Real y;
    Real z;
equation
    x = sample(time, Clock(1, 10));
    y = subSample(x, 3);
    z = shiftSample(superSample(x, 2), 1, 2);

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_Rates1",
        description="Sub-clocks, with a base clock that is faster than all of them",
        flatModel="
fclass ClockedTests.Events.Rates1
 discrete Real x(fixed = true);
 discrete Real y(fixed = true);
 discrete Real z(fixed = true);
 Real _clock_1_arg;
 discrete Real _clock_2_arg(fixed = true);
 discrete Boolean _clock_3_tick;
 initial parameter Real _clock_4_start_time(fixed = false);
 discrete Integer _clock_5_count(start = -1,fixed = true);
 discrete Boolean _clock_6_tick;
 discrete Integer _clock_7_count(start = -1,fixed = true);
 discrete Boolean _clock_8_tick;
 discrete Integer _clock_9_count(start = -1,fixed = true);
 discrete Boolean _clock_10_tick;
 discrete Integer _clock_11_count(start = -2,fixed = true);
 discrete Boolean _clock_12_tick;
 discrete Integer _sampleItr_1;
initial equation
 _clock_4_start_time = time;
 pre(_clock_3_tick) = false;
 _sampleItr_1 = if time < _clock_4_start_time then 0 else ceil((time - _clock_4_start_time) / 0.025);
 pre(x) = 0.0;
 pre(y) = 0.0;
 pre(z) = 0.0;
 pre(_clock_2_arg) = 0.0;
 pre(_clock_5_count) = -1;
 pre(_clock_7_count) = -1;
 pre(_clock_9_count) = -1;
 pre(_clock_11_count) = -2;
 pre(_clock_6_tick) = false;
 pre(_clock_8_tick) = false;
 pre(_clock_10_tick) = false;
 pre(_clock_12_tick) = false;
equation
 _clock_5_count = if _clock_3_tick and not pre(_clock_3_tick) then if pre(_clock_5_count) + 1 >= 4 then 0 else pre(_clock_5_count) + 1 else pre(_clock_5_count);
 _clock_6_tick = _clock_3_tick and _clock_5_count == 0;
 _clock_7_count = if _clock_3_tick and not pre(_clock_3_tick) then if pre(_clock_7_count) + 1 >= 12 then 0 else pre(_clock_7_count) + 1 else pre(_clock_7_count);
 _clock_8_tick = _clock_3_tick and _clock_7_count == 0;
 _clock_9_count = if _clock_3_tick and not pre(_clock_3_tick) then if pre(_clock_9_count) + 1 >= 2 then 0 else pre(_clock_9_count) + 1 else pre(_clock_9_count);
 _clock_10_tick = _clock_3_tick and _clock_9_count == 0;
 _clock_11_count = if _clock_3_tick and not pre(_clock_3_tick) then if pre(_clock_11_count) + 1 >= 2 then 0 else pre(_clock_11_count) + 1 else pre(_clock_11_count);
 _clock_12_tick = _clock_3_tick and _clock_11_count == 0;
 x = if _clock_6_tick and not pre(_clock_6_tick) then pre(_clock_1_arg) else pre(x);
 y = if _clock_8_tick and not pre(_clock_8_tick) then x else pre(y);
 z = if _clock_12_tick and not pre(_clock_12_tick) then _clock_2_arg else pre(z);
 _clock_1_arg = time;
 _clock_2_arg = if _clock_10_tick and not pre(_clock_10_tick) then x else pre(_clock_2_arg);
 _clock_3_tick = not initial() and time >= _clock_4_start_time + pre(_sampleItr_1) * 0.025;
 _sampleItr_1 = if _clock_3_tick and not pre(_clock_3_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_4_start_time + (pre(_sampleItr_1) + 1) * 0.025, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.Rates1;
")})));
end Rates1;


model InferredFactor1
    Real x;
    Real y;
    Real z;
equation
    x = sample(time, Clock(1, 10));
    z = sample(2 * time, Clock(2, 10));
    y = subSample(x) + z;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_InferredFactor1",
        description="A factor that follows from the other clocks",
        flatModel="
fclass ClockedTests.Events.InferredFactor1
 discrete Real x(fixed = true);
 discrete Real y(fixed = true);
 discrete Real z(fixed = true);
 Real _clock_1_arg;
 Real _clock_2_arg;
 discrete Boolean _clock_3_tick;
 initial parameter Real _clock_4_start_time(fixed = false);
 discrete Integer _clock_5_count(start = -1,fixed = true);
 discrete Boolean _clock_6_tick;
 discrete Integer _sampleItr_1;
initial equation
 _clock_4_start_time = time;
 pre(_clock_3_tick) = false;
 _sampleItr_1 = if time < _clock_4_start_time then 0 else ceil((time - _clock_4_start_time) / 0.1);
 pre(x) = 0.0;
 pre(y) = 0.0;
 pre(z) = 0.0;
 pre(_clock_5_count) = -1;
 pre(_clock_6_tick) = false;
equation
 _clock_5_count = if _clock_3_tick and not pre(_clock_3_tick) then if pre(_clock_5_count) + 1 >= 2 then 0 else pre(_clock_5_count) + 1 else pre(_clock_5_count);
 _clock_6_tick = _clock_3_tick and _clock_5_count == 0;
 x = if _clock_3_tick and not pre(_clock_3_tick) then pre(_clock_1_arg) else pre(x);
 y = if _clock_6_tick and not pre(_clock_6_tick) then x + z else pre(y);
 z = if _clock_6_tick and not pre(_clock_6_tick) then pre(_clock_2_arg) else pre(z);
 _clock_1_arg = time;
 _clock_2_arg = 2 * _clock_1_arg;
 _clock_3_tick = not initial() and time >= _clock_4_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_3_tick and not pre(_clock_3_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_4_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.InferredFactor1;
")})));
end InferredFactor1;


model EventClock1
    Real x;
    Real dt;
equation
    when Clock(sin(time) > 0.5, 0.25) then
        x = sample(time);
        dt = interval(x);
    end when;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_EventClock1",
        description="A clock that ticks when a condition becomes true",
        flatModel="
fclass ClockedTests.Events.EventClock1
 discrete Real x(fixed = true);
 discrete Real dt(fixed = true);
 discrete Boolean _clock_2_arg;
 Real _clock_3_arg;
 discrete Boolean _clock_4_tick;
 discrete Real _clock_5_last(start = 0.0,fixed = true);
 discrete Boolean _clock_6_started(start = false,fixed = true);
initial equation
 pre(x) = 0.0;
 pre(dt) = 0.0;
 pre(_clock_5_last) = 0.0;
 pre(_clock_6_started) = false;
 pre(_clock_2_arg) = false;
 pre(_clock_4_tick) = false;
equation
 _clock_4_tick = pre(_clock_2_arg);
 _clock_5_last = if _clock_4_tick and not pre(_clock_4_tick) then time else pre(_clock_5_last);
 _clock_6_started = if _clock_4_tick and not pre(_clock_4_tick) then true else pre(_clock_6_started);
 dt = if _clock_4_tick and not pre(_clock_4_tick) then if not pre(_clock_6_started) then 0.25 else time - pre(_clock_5_last) else pre(dt);
 x = if _clock_4_tick and not pre(_clock_4_tick) then pre(_clock_3_arg) else pre(x);
 _clock_2_arg = sin(time) > 0.5;
 _clock_3_arg = time;
end ClockedTests.Events.EventClock1;
")})));
end EventClock1;


model VariableInterval1
    Integer n(start=1);
equation
    when Clock(n, 10) then
        n = previous(n) + 1;
    end when;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_VariableInterval1",
        description="A clock with intervals that are computed at the ticks",
        flatModel="
fclass ClockedTests.Events.VariableInterval1
 discrete Integer n(start = 1,fixed = true);
 discrete Boolean _clock_2_tick;
 discrete Real _clock_3_next;
initial equation
 pre(_clock_3_next) = time;
 pre(n) = 1;
 pre(_clock_2_tick) = false;
equation
 _clock_3_next = if _clock_2_tick and not pre(_clock_2_tick) then time + n / 10 else pre(_clock_3_next);
 _clock_2_tick = not initial() and time >= pre(_clock_3_next);
 n = if _clock_2_tick and not pre(_clock_2_tick) then pre(n) + 1 else pre(n);
end ClockedTests.Events.VariableInterval1;
")})));
end VariableInterval1;


model FirstTick1
    Boolean b;
    Real dt;
equation
    when Clock(1, 10) then
        b = firstTick();
        dt = interval();
    end when;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_FirstTick1",
        description="The firstTick() and interval() operators",
        flatModel="
fclass ClockedTests.Events.FirstTick1
 discrete Boolean b(fixed = true);
 discrete Real dt(fixed = true);
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Boolean _clock_4_started(start = false,fixed = true);
 discrete Integer _sampleItr_1;
initial equation
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / 0.1);
 pre(b) = false;
 pre(dt) = 0.0;
 pre(_clock_4_started) = false;
equation
 _clock_4_started = if _clock_2_tick and not pre(_clock_2_tick) then true else pre(_clock_4_started);
 dt = if _clock_2_tick and not pre(_clock_2_tick) then 0.1 else pre(dt);
 b = if _clock_2_tick and not pre(_clock_2_tick) then not pre(_clock_4_started) else pre(b);
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.FirstTick1;
")})));
end FirstTick1;


model NoClock1
    Real x;
    Real y;
equation
    x = sample(time, Clock(1, 10));
    when Clock(1, 7) then
        y = noClock(x);
    end when;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_NoClock1",
        description="The noClock() operator removes the relation between clocks",
        flatModel="
fclass ClockedTests.Events.NoClock1
 discrete Real x(fixed = true);
 discrete Real y(fixed = true);
 Real _clock_2_arg;
 discrete Boolean _clock_3_tick;
 initial parameter Real _clock_4_start_time(fixed = false);
 discrete Boolean _clock_5_tick;
 discrete Integer _sampleItr_1;
 discrete Integer _sampleItr_2;
initial equation
 _clock_4_start_time = time;
 pre(_clock_5_tick) = false;
 _sampleItr_1 = if time < _clock_4_start_time then 0 else ceil((time - _clock_4_start_time) / 0.14285714285714285);
 pre(_clock_3_tick) = false;
 _sampleItr_2 = if time < _clock_4_start_time then 0 else ceil((time - _clock_4_start_time) / 0.1);
 pre(x) = 0.0;
 pre(y) = 0.0;
equation
 x = if _clock_3_tick and not pre(_clock_3_tick) then pre(_clock_2_arg) else pre(x);
 y = if _clock_5_tick and not pre(_clock_5_tick) then x else pre(y);
 _clock_2_arg = time;
 _clock_5_tick = not initial() and time >= _clock_4_start_time + pre(_sampleItr_1) * 0.14285714285714285;
 _sampleItr_1 = if _clock_5_tick and not pre(_clock_5_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_4_start_time + (pre(_sampleItr_1) + 1) * 0.14285714285714285, \"Too long time steps relative to sample interval.\");
 _clock_3_tick = not initial() and time >= _clock_4_start_time + pre(_sampleItr_2) * 0.1;
 _sampleItr_2 = if _clock_3_tick and not pre(_clock_3_tick) then pre(_sampleItr_2) + 1 else pre(_sampleItr_2);
 assert(time < _clock_4_start_time + (pre(_sampleItr_2) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.NoClock1;
")})));
end NoClock1;


model Algorithm1
    function f
        input Real a;
        output Real b;
        output Integer c;
    algorithm
        b := 2 * a;
        c := integer(a);
        annotation(Inline=false);
    end f;
    Real x;
    Real y;
    Integer n;
    Real m(start=0);
equation
    x = sample(time, Clock(1, 10));
    (y, n) = f(x);
algorithm
    m := previous(m);
    if x > 0.5 then
        m := m + y;
    end if;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_Algorithm1",
        description="Algorithms and functions in a clocked partition",
        flatModel="
fclass ClockedTests.Events.Algorithm1
 discrete Real x(fixed = true);
 discrete Real y(fixed = true);
 discrete Integer n(fixed = true);
 discrete Real m(start = 0,fixed = true);
 Real _clock_1_arg;
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Integer _sampleItr_1;
initial equation
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / 0.1);
 pre(x) = 0.0;
 pre(y) = 0.0;
 pre(n) = 0;
 pre(m) = 0;
algorithm
 if _clock_2_tick and not pre(_clock_2_tick) then
  m := pre(m);
  if noEvent(x > 0.5) then
   m := m + y;
  end if;
 end if;
equation
 if _clock_2_tick and not pre(_clock_2_tick) then
  (y, n) = ClockedTests.Events.Algorithm1.f(x);
 else
  y = pre(y);
  n = pre(n);
 end if;
 x = if _clock_2_tick and not pre(_clock_2_tick) then pre(_clock_1_arg) else pre(x);
 _clock_1_arg = time;
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");

public
 function ClockedTests.Events.Algorithm1.f
  input Real a;
  output Real b;
  output Integer c;
 algorithm
  b := 2 * a;
  c := integer(a);
  return;
 annotation(Inline = false);
 end ClockedTests.Events.Algorithm1.f;

end ClockedTests.Events.Algorithm1;
")})));
end Algorithm1;


model Linear1
    parameter Real k = 2;
    Real x;
    Real y;
    Real z;
equation
    x = sample(time, Clock(1, 10));
    0 = x - k * y;
    y + z / 4 = -x;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_Linear1",
        description="Equations that are solved for a variable that is not alone on one side",
        flatModel="
fclass ClockedTests.Events.Linear1
 parameter Real k = 2 /* 2 */;
 discrete Real x(fixed = true);
 discrete Real y(fixed = true);
 discrete Real z(fixed = true);
 Real _clock_1_arg;
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Integer _sampleItr_1;
initial equation
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / 0.1);
 pre(x) = 0.0;
 pre(y) = 0.0;
 pre(z) = 0.0;
equation
 z = if _clock_2_tick and not pre(_clock_2_tick) then (- x - y) * 4 else pre(z);
 x = if _clock_2_tick and not pre(_clock_2_tick) then pre(_clock_1_arg) else pre(x);
 y = if _clock_2_tick and not pre(_clock_2_tick) then x / k else pre(y);
 _clock_1_arg = time;
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.Linear1;
")})));
end Linear1;


model Nonlinear1
    Real x;
    Real y(start=1);
equation
    x = sample(time, Clock(1, 10));
    y + exp(y) = x;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_Nonlinear1",
        description="An equation that can not be solved symbolically",
        flatModel="
fclass ClockedTests.Events.Nonlinear1
 discrete Real x(fixed = true);
 discrete Real y(start = 1,fixed = true);
 Real _clock_1_arg;
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Integer _sampleItr_1;
initial equation
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / 0.1);
 pre(x) = 0.0;
 pre(y) = 1;
equation
 0.0 = if _clock_2_tick and not pre(_clock_2_tick) then y + exp(y) - x else y - pre(y);
 x = if _clock_2_tick and not pre(_clock_2_tick) then pre(_clock_1_arg) else pre(x);
 _clock_1_arg = time;
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.Nonlinear1;
")})));
end Nonlinear1;


model DefaultClock1
    Real x(start=1);
equation
    x = 2 * previous(x);

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_DefaultClock1",
        description="A partition without a clock gets a default",
        flatModel="
fclass ClockedTests.Events.DefaultClock1
 discrete Real x(start = 1,fixed = true);
 discrete Boolean _clock_1_tick;
 initial parameter Real _clock_2_start_time(fixed = false);
 discrete Integer _sampleItr_1;
initial equation
 _clock_2_start_time = time;
 pre(_clock_1_tick) = false;
 _sampleItr_1 = if time < _clock_2_start_time then 0 else ceil(time - _clock_2_start_time);
 pre(x) = 1;
equation
 x = if _clock_1_tick and not pre(_clock_1_tick) then 2 * pre(x) else pre(x);
 _clock_1_tick = not initial() and time >= _clock_2_start_time + pre(_sampleItr_1);
 _sampleItr_1 = if _clock_1_tick and not pre(_clock_1_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_2_start_time + (pre(_sampleItr_1) + 1), \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.DefaultClock1;
")})));
end DefaultClock1;


model DefaultClock2
    Integer n(start=0);
    Integer m(start=0);
equation
    n = previous(n) + 1;
    m = superSample(n, 4) + previous(m);

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_DefaultClock2",
        description="The default clock is that of the fastest sub-partition",
        flatModel="
fclass ClockedTests.Events.DefaultClock2
 discrete Integer n(start = 0,fixed = true);
 discrete Integer m(start = 0,fixed = true);
 discrete Boolean _clock_1_tick;
 initial parameter Real _clock_2_start_time(fixed = false);
 discrete Integer _clock_3_count(start = -1,fixed = true);
 discrete Boolean _clock_4_tick;
 discrete Integer _sampleItr_1;
initial equation
 _clock_2_start_time = time;
 pre(_clock_1_tick) = false;
 _sampleItr_1 = if time < _clock_2_start_time then 0 else ceil(time - _clock_2_start_time);
 pre(n) = 0;
 pre(m) = 0;
 pre(_clock_3_count) = -1;
 pre(_clock_4_tick) = false;
equation
 _clock_3_count = if _clock_1_tick and not pre(_clock_1_tick) then if pre(_clock_3_count) + 1 >= 4 then 0 else pre(_clock_3_count) + 1 else pre(_clock_3_count);
 _clock_4_tick = _clock_1_tick and _clock_3_count == 0;
 n = if _clock_4_tick and not pre(_clock_4_tick) then pre(n) + 1 else pre(n);
 m = if _clock_1_tick and not pre(_clock_1_tick) then n + pre(m) else pre(m);
 _clock_1_tick = not initial() and time >= _clock_2_start_time + pre(_sampleItr_1);
 _sampleItr_1 = if _clock_1_tick and not pre(_clock_1_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_2_start_time + (pre(_sampleItr_1) + 1), \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.DefaultClock2;
")})));
end DefaultClock2;


model NoClock2
    Real x;
    Real y(start=0);
equation
    x = sample(time, Clock(1, 10));
    y = noClock(x) + previous(y);

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_NoClock2",
        description="The noClock() operator gives its clock if nothing else does",
        flatModel="
fclass ClockedTests.Events.NoClock2
 discrete Real x(fixed = true);
 discrete Real y(start = 0,fixed = true);
 Real _clock_1_arg;
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Integer _sampleItr_1;
initial equation
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / 0.1);
 pre(x) = 0.0;
 pre(y) = 0;
equation
 x = if _clock_2_tick and not pre(_clock_2_tick) then pre(_clock_1_arg) else pre(x);
 y = if _clock_2_tick and not pre(_clock_2_tick) then x + pre(y) else pre(y);
 _clock_1_arg = time;
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.NoClock2;
")})));
end NoClock2;


model InferredClock1
    Integer n(start=0);
    Real y;
equation
    when Clock(0) then
        n = previous(n) + 1;
    end when;
    y = subSample(n, 2) + sample(time, Clock(1, 2));

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_InferredClock1",
        description="Clock(0) is an inferred clock",
        flatModel="
fclass ClockedTests.Events.InferredClock1
 discrete Integer n(start = 0,fixed = true);
 discrete Real y(fixed = true);
 Real _clock_2_arg;
 discrete Boolean _clock_3_tick;
 initial parameter Real _clock_4_start_time(fixed = false);
 discrete Integer _clock_5_count(start = -1,fixed = true);
 discrete Boolean _clock_6_tick;
 discrete Integer _sampleItr_1;
initial equation
 _clock_4_start_time = time;
 pre(_clock_3_tick) = false;
 _sampleItr_1 = if time < _clock_4_start_time then 0 else ceil((time - _clock_4_start_time) / 0.25);
 pre(n) = 0;
 pre(y) = 0.0;
 pre(_clock_5_count) = -1;
 pre(_clock_6_tick) = false;
equation
 _clock_5_count = if _clock_3_tick and not pre(_clock_3_tick) then if pre(_clock_5_count) + 1 >= 2 then 0 else pre(_clock_5_count) + 1 else pre(_clock_5_count);
 _clock_6_tick = _clock_3_tick and _clock_5_count == 0;
 n = if _clock_3_tick and not pre(_clock_3_tick) then pre(n) + 1 else pre(n);
 y = if _clock_6_tick and not pre(_clock_6_tick) then n + pre(_clock_2_arg) else pre(y);
 _clock_2_arg = time;
 _clock_3_tick = not initial() and time >= _clock_4_start_time + pre(_sampleItr_1) * 0.25;
 _sampleItr_1 = if _clock_3_tick and not pre(_clock_3_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_4_start_time + (pre(_sampleItr_1) + 1) * 0.25, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.InferredClock1;
")})));
end InferredClock1;


model VariableInterval2
    Integer n(start=1);
    Real dt;
    Clock c = Clock(n, 10);
equation
    when c then
        n = previous(n) + 1;
    end when;
    when shiftSample(superSample(c, 2), 1) then
        dt = interval();
    end when;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_VariableInterval2",
        description="A clock that is faster than one with a variable interval",
        flatModel="
fclass ClockedTests.Events.VariableInterval2
 discrete Integer n(start = 1,fixed = true);
 discrete Real dt(fixed = true);
 discrete Boolean _clock_3_tick;
 discrete Real _clock_4_next;
 discrete Integer _clock_5_count(start = -1,fixed = true);
 discrete Boolean _clock_6_tick;
 discrete Integer _clock_7_count(start = -2,fixed = true);
 discrete Boolean _clock_8_tick;
 discrete Real _clock_9_last(start = 0.0,fixed = true);
 discrete Boolean _clock_10_started(start = false,fixed = true);
initial equation
 pre(_clock_4_next) = time;
 pre(n) = 1;
 pre(dt) = 0.0;
 pre(_clock_5_count) = -1;
 pre(_clock_7_count) = -2;
 pre(_clock_9_last) = 0.0;
 pre(_clock_10_started) = false;
 pre(_clock_3_tick) = false;
 pre(_clock_6_tick) = false;
 pre(_clock_8_tick) = false;
equation
 _clock_4_next = if _clock_3_tick and not pre(_clock_3_tick) then time + 0.5 * (n / 10) else pre(_clock_4_next);
 _clock_3_tick = not initial() and time >= pre(_clock_4_next);
 _clock_5_count = if _clock_3_tick and not pre(_clock_3_tick) then if pre(_clock_5_count) + 1 >= 2 then 0 else pre(_clock_5_count) + 1 else pre(_clock_5_count);
 _clock_6_tick = _clock_3_tick and _clock_5_count == 0;
 _clock_7_count = if _clock_3_tick and not pre(_clock_3_tick) then if pre(_clock_7_count) + 1 >= 1 then 0 else pre(_clock_7_count) + 1 else pre(_clock_7_count);
 _clock_8_tick = _clock_3_tick and _clock_7_count == 0;
 _clock_9_last = if _clock_8_tick and not pre(_clock_8_tick) then time else pre(_clock_9_last);
 _clock_10_started = if _clock_8_tick and not pre(_clock_8_tick) then true else pre(_clock_10_started);
 dt = if _clock_8_tick and not pre(_clock_8_tick) then if not pre(_clock_10_started) then 0.5 * (pre(n) / 10) else time - pre(_clock_9_last) else pre(dt);
 n = if _clock_6_tick and not pre(_clock_6_tick) then pre(n) + 1 else pre(n);
end ClockedTests.Events.VariableInterval2;
")})));
end VariableInterval2;


model IfClock1
    parameter Integer f = 2;
    Clock c = if f > 0 then Clock(f, 10) else Clock(1, 7);
    Real x;
equation
    x = sample(time, c);

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_IfClock1",
        description="A clock that is selected with a parameter",
        flatModel="
fclass ClockedTests.Events.IfClock1
 structural parameter Integer f = 2 /* 2 */;
 discrete Real x(fixed = true);
 Real _clock_1_arg;
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Integer _sampleItr_1;
initial equation
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / 0.2);
 pre(x) = 0.0;
equation
 x = if _clock_2_tick and not pre(_clock_2_tick) then pre(_clock_1_arg) else pre(x);
 _clock_1_arg = time;
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * 0.2;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * 0.2, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.IfClock1;
")})));
end IfClock1;


model Record1
    record R
        Real a;
        Integer b;
    end R;
    R r(a(start=7), b(start=3));
    R p;
    R h;
equation
    when Clock(1, 10) then
        r = R(sample(time), 4);
        p = previous(r);
    end when;
    h = hold(r);

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_Record1",
        description="Clocked operators with record arguments",
        flatModel="
fclass ClockedTests.Events.Record1
 discrete Real r.a(start = 7,fixed = true);
 discrete Integer r.b(start = 3,fixed = true);
 discrete Real p.a(fixed = true);
 discrete Integer p.b(fixed = true);
 Real h.a;
 Real _clock_2_arg;
 discrete Boolean _clock_3_tick;
 initial parameter Real _clock_4_start_time(fixed = false);
 discrete Integer _sampleItr_1;
initial equation
 _clock_4_start_time = time;
 pre(_clock_3_tick) = false;
 _sampleItr_1 = if time < _clock_4_start_time then 0 else ceil((time - _clock_4_start_time) / 0.1);
 pre(r.a) = 7;
 pre(r.b) = 3;
 pre(p.a) = 0.0;
 pre(p.b) = 0;
equation
 p.b = if _clock_3_tick and not pre(_clock_3_tick) then pre(r.b) else pre(p.b);
 r.a = if _clock_3_tick and not pre(_clock_3_tick) then pre(_clock_2_arg) else pre(r.a);
 r.b = if _clock_3_tick and not pre(_clock_3_tick) then 4 else pre(r.b);
 p.a = if _clock_3_tick and not pre(_clock_3_tick) then pre(r.a) else pre(p.a);
 h.a = r.a;
 _clock_2_arg = time;
 _clock_3_tick = not initial() and time >= _clock_4_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_3_tick and not pre(_clock_3_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_4_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.Record1;
")})));
end Record1;


model InitialEquation1
    parameter Real k = 2;
    Real x(start=3);
    Real y;
initial equation
    y = hold(x) + previous(k);
equation
    when Clock(1, 10) then
        x = previous(x) + 1;
    end when;
    der(y) = 1;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_InitialEquation1",
        description="Clocked operators in initial equations",
        flatModel="
fclass ClockedTests.Events.InitialEquation1
 parameter Real k = 2 /* 2 */;
 discrete Real x(start = 3,fixed = true);
 Real y;
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Integer _sampleItr_1;
initial equation
 y = x + k;
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / 0.1);
 pre(x) = 3;
equation
 x = if _clock_2_tick and not pre(_clock_2_tick) then pre(x) + 1 else pre(x);
 der(y) = 1;
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.InitialEquation1;
")})));
end InitialEquation1;


model ParameterFactor1
    parameter Real a = 0;
    Real x(start=1);
    Real y;
    Real s;
equation
    s = sample(time, Clock(1, 10));
    y = 0.5 * s - a * x;
    x ^ 3 + y = 0.625 * s;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_ParameterFactor1",
        description="A parameter in a system of equations can be zero, so nothing is divided by it",
        flatModel="
fclass ClockedTests.Events.ParameterFactor1
 parameter Real a = 0 /* 0 */;
 discrete Real x(start = 1,fixed = true);
 discrete Real y(fixed = true);
 discrete Real s(fixed = true);
 Real _clock_1_arg;
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Integer _sampleItr_1;
initial equation
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / 0.1);
 pre(x) = 1;
 pre(y) = 0.0;
 pre(s) = 0.0;
equation
 0.0 = if _clock_2_tick and not pre(_clock_2_tick) then x ^ 3 + y - 0.625 * s else x - pre(x);
 s = if _clock_2_tick and not pre(_clock_2_tick) then pre(_clock_1_arg) else pre(s);
 y = if _clock_2_tick and not pre(_clock_2_tick) then 0.5 * s - a * x else pre(y);
 _clock_1_arg = time;
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.ParameterFactor1;
")})));
end ParameterFactor1;


model ParameterFactor2
    parameter Real a = 2;
    constant Real c = 4;
    Real x;
    Real y;
    Real z;
equation
    a * x = sample(time, Clock(1, 10));
    c * y + z = x;
    y - z ^ 3 = x;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_ParameterFactor2",
        description="The equation without a system can only be solved if the parameter is not zero",
        flatModel="
fclass ClockedTests.Events.ParameterFactor2
 parameter Real a = 2 /* 2 */;
 constant Real c = 4;
 discrete Real x(fixed = true);
 discrete Real y(fixed = true);
 discrete Real z(fixed = true);
 Real _clock_1_arg;
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Integer _sampleItr_1;
initial equation
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / 0.1);
 pre(x) = 0.0;
 pre(y) = 0.0;
 pre(z) = 0.0;
equation
 0.0 = if _clock_2_tick and not pre(_clock_2_tick) then y - z ^ 3 - x else z - pre(z);
 x = if _clock_2_tick and not pre(_clock_2_tick) then pre(_clock_1_arg) / a else pre(x);
 y = if _clock_2_tick and not pre(_clock_2_tick) then (x - z) / 4.0 else pre(y);
 _clock_1_arg = time;
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.ParameterFactor2;
")})));
end ParameterFactor2;


model ParameterFactor3
    parameter Real a = 0;
    Real x;
    Real y;
    Real s;
equation
    s = sample(time, Clock(1, 10));
    a * x + noClock(y) = s;
    y = noClock(x);

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="Events_ParameterFactor3",
        description="A system of equations in two partitions",
        flatModel="
fclass ClockedTests.Events.ParameterFactor3
 parameter Real a = 0 /* 0 */;
 discrete Real x(fixed = true);
 discrete Real y(fixed = true);
 discrete Real s(fixed = true);
 Real _clock_1_arg;
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Integer _sampleItr_1;
initial equation
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / 0.1);
 pre(x) = 0.0;
 pre(y) = 0.0;
 pre(s) = 0.0;
equation
 0.0 = if _clock_2_tick and not pre(_clock_2_tick) then a * x + y - s else x - pre(x);
 s = if _clock_2_tick and not pre(_clock_2_tick) then pre(_clock_1_arg) else pre(s);
 y = if _clock_2_tick and not pre(_clock_2_tick) then x else pre(y);
 _clock_1_arg = time;
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.Events.ParameterFactor3;
")})));
end ParameterFactor3;


end Events;

package SolverMethods

model ExplicitEuler1
    Real x(start=1);
equation
    when Clock(Clock(1, 10), solverMethod="ExplicitEuler") then
        der(x) = sample(time) - x;
    end when;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="SolverMethods_ExplicitEuler1",
        description="Explicit Euler",
        flatModel="
fclass ClockedTests.SolverMethods.ExplicitEuler1
 discrete Real x(start = 1,fixed = true);
 Real _clock_2_arg;
 discrete Boolean _clock_3_tick;
 initial parameter Real _clock_4_start_time(fixed = false);
 discrete Real _clock_5_in(fixed = true);
 discrete Real _clock_6_der(fixed = true);
 discrete Boolean _clock_7_started(start = false,fixed = true);
 discrete Integer _sampleItr_1;
initial equation
 _clock_4_start_time = time;
 pre(_clock_3_tick) = false;
 _sampleItr_1 = if time < _clock_4_start_time then 0 else ceil((time - _clock_4_start_time) / 0.1);
 pre(x) = 1;
 pre(_clock_5_in) = 0.0;
 pre(_clock_6_der) = 0.0;
 pre(_clock_7_started) = false;
equation
 _clock_7_started = if _clock_3_tick and not pre(_clock_3_tick) then true else pre(_clock_7_started);
 _clock_5_in = if _clock_3_tick and not pre(_clock_3_tick) then pre(_clock_2_arg) else pre(_clock_5_in);
 _clock_6_der = if _clock_3_tick and not pre(_clock_3_tick) then _clock_5_in - x else pre(_clock_6_der);
 x = if _clock_3_tick and not pre(_clock_3_tick) then if not pre(_clock_7_started) then pre(x) else pre(x) + 0.1 * pre(_clock_6_der) else pre(x);
 _clock_2_arg = time;
 _clock_3_tick = not initial() and time >= _clock_4_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_3_tick and not pre(_clock_3_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_4_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.SolverMethods.ExplicitEuler1;
")})));
end ExplicitEuler1;


model ImplicitEuler1
    Real x(start=1);
equation
    when Clock(Clock(1, 10), solverMethod="ImplicitEuler") then
        der(x) = -x;
    end when;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="SolverMethods_ImplicitEuler1",
        description="Implicit Euler",
        flatModel="
fclass ClockedTests.SolverMethods.ImplicitEuler1
 discrete Real x(start = 1,fixed = true);
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Real _clock_4_der(fixed = true);
 discrete Boolean _clock_5_started(start = false,fixed = true);
 discrete Integer _sampleItr_1;
initial equation
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / 0.1);
 pre(x) = 1;
 pre(_clock_4_der) = 0.0;
 pre(_clock_5_started) = false;
equation
 _clock_5_started = if _clock_2_tick and not pre(_clock_2_tick) then true else pre(_clock_5_started);
 _clock_4_der = if _clock_2_tick and not pre(_clock_2_tick) then - x else pre(_clock_4_der);
 x = if _clock_2_tick and not pre(_clock_2_tick) then if not pre(_clock_5_started) then pre(x) else pre(x) + 0.1 * _clock_4_der else pre(x);
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.SolverMethods.ImplicitEuler1;
")})));
end ImplicitEuler1;


model ImplicitTrapezoid1
    Real x(start=1);
equation
    when Clock(Clock(1, 10), solverMethod="ImplicitTrapezoid") then
        der(x) = -x;
    end when;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="SolverMethods_ImplicitTrapezoid1",
        description="Trapezoidal rule",
        flatModel="
fclass ClockedTests.SolverMethods.ImplicitTrapezoid1
 discrete Real x(start = 1,fixed = true);
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Real _clock_4_der(fixed = true);
 discrete Boolean _clock_5_started(start = false,fixed = true);
 discrete Integer _sampleItr_1;
initial equation
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / 0.1);
 pre(x) = 1;
 pre(_clock_4_der) = 0.0;
 pre(_clock_5_started) = false;
equation
 _clock_5_started = if _clock_2_tick and not pre(_clock_2_tick) then true else pre(_clock_5_started);
 _clock_4_der = if _clock_2_tick and not pre(_clock_2_tick) then - x else pre(_clock_4_der);
 x = if _clock_2_tick and not pre(_clock_2_tick) then if not pre(_clock_5_started) then pre(x) else pre(x) + 0.05 * (pre(_clock_4_der) + _clock_4_der) else pre(x);
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.SolverMethods.ImplicitTrapezoid1;
")})));
end ImplicitTrapezoid1;


model ExplicitMidPoint1
    Real x(start=1);
equation
    when Clock(Clock(1, 10), solverMethod="ExplicitMidPoint2") then
        der(x) = sample(time) - x;
    end when;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="SolverMethods_ExplicitMidPoint1",
        description="Explicit midpoint rule, where the input is interpolated",
        flatModel="
fclass ClockedTests.SolverMethods.ExplicitMidPoint1
 discrete Real x(start = 1,fixed = true);
 Real _clock_2_arg;
 discrete Boolean _clock_3_tick;
 initial parameter Real _clock_4_start_time(fixed = false);
 discrete Real _clock_5_in(fixed = true);
 discrete Real _clock_6_der(fixed = true);
 discrete Real _clock_7_stage(start = 1,fixed = true);
 discrete Real _clock_8_stage(fixed = true);
 discrete Real _clock_9_stage(fixed = true);
 discrete Boolean _clock_10_started(start = false,fixed = true);
 discrete Integer _sampleItr_1;
initial equation
 _clock_4_start_time = time;
 pre(_clock_3_tick) = false;
 _sampleItr_1 = if time < _clock_4_start_time then 0 else ceil((time - _clock_4_start_time) / 0.1);
 pre(x) = 1;
 pre(_clock_5_in) = 0.0;
 pre(_clock_6_der) = 0.0;
 pre(_clock_7_stage) = 1;
 pre(_clock_8_stage) = 0.0;
 pre(_clock_9_stage) = 0.0;
 pre(_clock_10_started) = false;
equation
 _clock_10_started = if _clock_3_tick and not pre(_clock_3_tick) then true else pre(_clock_10_started);
 _clock_5_in = if _clock_3_tick and not pre(_clock_3_tick) then pre(_clock_2_arg) else pre(_clock_5_in);
 _clock_6_der = if _clock_3_tick and not pre(_clock_3_tick) then _clock_5_in - x else pre(_clock_6_der);
 _clock_8_stage = if _clock_3_tick and not pre(_clock_3_tick) then if not pre(_clock_10_started) then _clock_5_in else 0.5 * (pre(_clock_5_in) + _clock_5_in) else pre(_clock_8_stage);
 _clock_7_stage = if _clock_3_tick and not pre(_clock_3_tick) then if not pre(_clock_10_started) then x else pre(x) + 0.05 * pre(_clock_6_der) else pre(_clock_7_stage);
 _clock_9_stage = if _clock_3_tick and not pre(_clock_3_tick) then _clock_8_stage - _clock_7_stage else pre(_clock_9_stage);
 x = if _clock_3_tick and not pre(_clock_3_tick) then if not pre(_clock_10_started) then pre(x) else pre(x) + 0.1 * _clock_9_stage else pre(x);
 _clock_2_arg = time;
 _clock_3_tick = not initial() and time >= _clock_4_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_3_tick and not pre(_clock_3_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_4_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.SolverMethods.ExplicitMidPoint1;
")})));
end ExplicitMidPoint1;


model ExplicitRungeKutta1
    Real x(start=1);
equation
    when Clock(Clock(1, 10), solverMethod="ExplicitRungeKutta4") then
        der(x) = -x;
    end when;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="SolverMethods_ExplicitRungeKutta1",
        description="Runge-Kutta of order 4",
        flatModel="
fclass ClockedTests.SolverMethods.ExplicitRungeKutta1
 discrete Real x(start = 1,fixed = true);
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Real _clock_4_der(fixed = true);
 discrete Real _clock_5_stage(start = 1,fixed = true);
 discrete Real _clock_6_stage(fixed = true);
 discrete Boolean _clock_7_started(start = false,fixed = true);
 discrete Real _clock_8_stage(start = 1,fixed = true);
 discrete Real _clock_9_stage(fixed = true);
 discrete Real _clock_10_stage(start = 1,fixed = true);
 discrete Real _clock_11_stage(fixed = true);
 discrete Integer _sampleItr_1;
initial equation
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / 0.1);
 pre(x) = 1;
 pre(_clock_4_der) = 0.0;
 pre(_clock_5_stage) = 1;
 pre(_clock_6_stage) = 0.0;
 pre(_clock_7_started) = false;
 pre(_clock_8_stage) = 1;
 pre(_clock_9_stage) = 0.0;
 pre(_clock_10_stage) = 1;
 pre(_clock_11_stage) = 0.0;
equation
 _clock_7_started = if _clock_2_tick and not pre(_clock_2_tick) then true else pre(_clock_7_started);
 _clock_4_der = if _clock_2_tick and not pre(_clock_2_tick) then - x else pre(_clock_4_der);
 _clock_5_stage = if _clock_2_tick and not pre(_clock_2_tick) then if not pre(_clock_7_started) then x else pre(x) + 0.05 * pre(_clock_4_der) else pre(_clock_5_stage);
 _clock_6_stage = if _clock_2_tick and not pre(_clock_2_tick) then - _clock_5_stage else pre(_clock_6_stage);
 _clock_8_stage = if _clock_2_tick and not pre(_clock_2_tick) then if not pre(_clock_7_started) then x else pre(x) + 0.05 * _clock_6_stage else pre(_clock_8_stage);
 _clock_9_stage = if _clock_2_tick and not pre(_clock_2_tick) then - _clock_8_stage else pre(_clock_9_stage);
 _clock_10_stage = if _clock_2_tick and not pre(_clock_2_tick) then if not pre(_clock_7_started) then x else pre(x) + 0.1 * _clock_9_stage else pre(_clock_10_stage);
 _clock_11_stage = if _clock_2_tick and not pre(_clock_2_tick) then - _clock_10_stage else pre(_clock_11_stage);
 x = if _clock_2_tick and not pre(_clock_2_tick) then if not pre(_clock_7_started) then pre(x) else pre(x) + 0.1 * (pre(_clock_4_der) + _clock_11_stage + 2.0 * (_clock_6_stage + _clock_9_stage)) / 6.0 else pre(x);
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.SolverMethods.ExplicitRungeKutta1;
")})));
end ExplicitRungeKutta1;


model InitialEquation1
    Real x;
    Real y;
initial equation
    y = 3;
equation
    when Clock(Clock(1, 10), solverMethod="ExplicitEuler") then
        der(x) = -x;
        y = 2 * x;
    end when;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="SolverMethods_InitialEquation1",
        description="Initial equation for a discretized state",
        flatModel="
fclass ClockedTests.SolverMethods.InitialEquation1
 discrete Real x(fixed = true);
 discrete Real y(fixed = true);
 discrete Boolean _clock_2_tick;
 initial parameter Real _clock_3_start_time(fixed = false);
 discrete Real _clock_4_der(fixed = true);
 discrete Boolean _clock_5_started(start = false,fixed = true);
 discrete Integer _sampleItr_1;
initial equation
 _clock_3_start_time = time;
 pre(_clock_2_tick) = false;
 _sampleItr_1 = if time < _clock_3_start_time then 0 else ceil((time - _clock_3_start_time) / 0.1);
 pre(x) = 0.0;
 pre(y) = 0.0;
 pre(_clock_4_der) = 0.0;
 pre(_clock_5_started) = false;
equation
 _clock_5_started = if _clock_2_tick and not pre(_clock_2_tick) then true else pre(_clock_5_started);
 y = if _clock_2_tick and not pre(_clock_2_tick) then 2 * x else pre(y);
 _clock_4_der = if _clock_2_tick and not pre(_clock_2_tick) then - x else pre(_clock_4_der);
 0.0 = if _clock_2_tick and not pre(_clock_2_tick) then - (if not pre(_clock_5_started) then y - 3 else x - (pre(x) + 0.1 * pre(_clock_4_der))) else x - pre(x);
 _clock_2_tick = not initial() and time >= _clock_3_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_2_tick and not pre(_clock_2_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_3_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.SolverMethods.InitialEquation1;
")})));
end InitialEquation1;


model IndexReduction1
    Real f;
    Real x;
    Real u;
equation
    when Clock(Clock(1, 10), solverMethod="ExplicitEuler") then
        der(f) = sample(time) - f;
        x = 2 * f;
        der(x) = u - x;
    end when;

annotation(__JModelica(UnitTesting(tests={
    TransformCanonicalTestCase(
        name="SolverMethods_IndexReduction1",
        description="Index reduction in a clocked partition: an inverse model",
        flatModel="
fclass ClockedTests.SolverMethods.IndexReduction1
 discrete Real f(fixed = true);
 discrete Real x(fixed = true);
 discrete Real u(fixed = true);
 Real _clock_2_arg;
 discrete Boolean _clock_3_tick;
 initial parameter Real _clock_4_start_time(fixed = false);
 discrete Real _clock_6_in(fixed = true);
 discrete Real _clock_8_der(fixed = true);
 discrete Real _clock_9_der(fixed = true);
 discrete Boolean _clock_10_started(start = false,fixed = true);
 discrete Integer _sampleItr_1;
initial equation
 _clock_4_start_time = time;
 pre(_clock_3_tick) = false;
 _sampleItr_1 = if time < _clock_4_start_time then 0 else ceil((time - _clock_4_start_time) / 0.1);
 pre(f) = 0.0;
 pre(x) = 0.0;
 pre(u) = 0.0;
 pre(_clock_6_in) = 0.0;
 pre(_clock_8_der) = 0.0;
 pre(_clock_9_der) = 0.0;
 pre(_clock_10_started) = false;
equation
 _clock_10_started = if _clock_3_tick and not pre(_clock_3_tick) then true else pre(_clock_10_started);
 _clock_6_in = if _clock_3_tick and not pre(_clock_3_tick) then pre(_clock_2_arg) else pre(_clock_6_in);
 u = if _clock_3_tick and not pre(_clock_3_tick) then _clock_8_der + x else pre(u);
 _clock_9_der = if _clock_3_tick and not pre(_clock_3_tick) then _clock_6_in - f else pre(_clock_9_der);
 x = if _clock_3_tick and not pre(_clock_3_tick) then 2 * f else pre(x);
 _clock_8_der = if _clock_3_tick and not pre(_clock_3_tick) then 2 * _clock_9_der else pre(_clock_8_der);
 f = if _clock_3_tick and not pre(_clock_3_tick) then if not pre(_clock_10_started) then pre(f) else pre(f) + 0.1 * pre(_clock_9_der) else pre(f);
 _clock_2_arg = time;
 _clock_3_tick = not initial() and time >= _clock_4_start_time + pre(_sampleItr_1) * 0.1;
 _sampleItr_1 = if _clock_3_tick and not pre(_clock_3_tick) then pre(_sampleItr_1) + 1 else pre(_sampleItr_1);
 assert(time < _clock_4_start_time + (pre(_sampleItr_1) + 1) * 0.1, \"Too long time steps relative to sample interval.\");
end ClockedTests.SolverMethods.IndexReduction1;
")})));
end IndexReduction1;


end SolverMethods;

package Errors

model Function1
    function f
        input Real a;
        output Real b;
    algorithm
        b := previous(a);
    end f;
    Real x = f(time);

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_Function1",
        description="Clocked operator in a function",
        errorMessage="


Error at line 6, column 14, in file '...', CLOCKED_OPERATOR_IN_FUNCTION:
  The previous() operator may not be used inside functions
")})));
end Function1;


model Function2
    function f
        input Clock c;
        output Real b;
    algorithm
        b := 1;
    end f;
    Real x = f(Clock(1, 10));

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_Function2",
        description="Clock in a function",
        errorMessage="


Error at line 3, column 9, in file '...', CLOCK_IN_FUNCTION:
  Variables of type Clock are not allowed in functions
")})));
end Function2;


model ArgumentNotVariable1
    Real x(start=0);
equation
    when Clock(1, 10) then
        x = previous(x + 1);
    end when;

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_ArgumentNotVariable1",
        description="The argument of previous() must be a variable",
        errorMessage="


Error at line 5, column 22, in file '...', CLOCKED_ARGUMENT_NOT_VARIABLE:
  Calling previous(): argument must be a variable: x + 1
")})));
end ArgumentNotVariable1;


model ConstructorArguments1
    Real x = sample(time, Clock(1, 10, 3, 4));

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_ConstructorArguments1",
        description="Too many arguments for Clock()",
        errorMessage="


Error at line 2, column 27, in file '...', CLOCK_CONSTRUCTOR_ARGUMENTS:
  Calling Clock(): the arguments do not match any of the forms of the operator
")})));
end ConstructorArguments1;


model ArgumentType1
    Real x = sample(time, Clock(1, 2.5));
    Clock c = Clock(Clock(1, 10), 3);

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_ArgumentType1",
        description="Arguments with wrong types",
        errorMessage="


Error at line 2, column 36, in file '...', CLOCKED_ARGUMENT_TYPE:
  Calling Clock(): types of argument and input are not compatible, the resolution must be a scalar Integer: 2.5

Error at line 3, column 35, in file '...', CLOCKED_ARGUMENT_TYPE:
  Calling Clock(): types of argument and input are not compatible, the solver method must be a scalar String: 3
")})));
end ArgumentType1;


model ArgumentNotParameter1
    Real x = sample(time, Clock(1, 10));
    Real y = subSample(x, integer(time));

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_ArgumentNotParameter1",
        description="The factor must be a parameter",
        errorMessage="


Error at line 3, column 27, in file '...', CLOCKED_ARGUMENT_NOT_PARAMETER:
  Calling subSample(): the factor must be a parameter expression that can be evaluated during compilation: integer(time)
")})));
end ArgumentNotParameter1;


model ArgumentTooSmall1
    Real x = sample(time, Clock(1, 10));
    Real y = subSample(x, -1);

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_ArgumentTooSmall1",
        description="Negative factor",
        errorMessage="


Error at line 3, column 28, in file '...', CLOCKED_ARGUMENT_TOO_SMALL:
  Calling subSample(): the factor must be at least 0: -1
")})));
end ArgumentTooSmall1;


model ElseWhen1
    Real x;
equation
    when Clock(1, 10) then
        x = 1;
    elsewhen time > 1 then
        x = 2;
    end when;

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_ElseWhen1",
        description="elsewhen is not allowed with a clock",
        errorMessage="


Error at line 4, column 5, in file '...', CLOCKED_WHEN_WITH_ELSEWHEN:
  When equations with a clock can not have an elsewhen part
")})));
end ElseWhen1;


model NestedWhen1
    Real x;
equation
    when Clock(1, 10) then
        when time > 1 then
            x = 2;
        end when;
    end when;

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_NestedWhen1",
        description="When clause in a clocked when clause",
        errorMessage="


Error at line 5, column 9, in file '...':
  Nestled when clauses are not allowed
")})));
end NestedWhen1;


model InconsistentClocks1
    Real x = sample(time, Clock(1, 10));
    Real y = sample(time, Clock(1, 7));
    Real z = x + y;

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_InconsistentClocks1",
        description="A partition with two clocks",
        errorMessage="


Error at line 3, column 27, in file '...', INCONSISTENT_CLOCKS:
  The clocks of the partition that contains x can not be satisfied at the same time: Clock(1, 10), Clock(1, 7)
")})));
end InconsistentClocks1;


model StartsTooEarly1
    Real x(start=0) = sample(time, Clock(1, 10));
    Real y = backSample(x, 1);

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_StartsTooEarly1",
        description="backSample() to before the first tick",
        errorMessage="


Error at line 3, column 14, in file '...', CLOCK_STARTS_TOO_EARLY:
  The clock of the partition that contains y would start before its base clock
")})));
end StartsTooEarly1;


model NotDivisible1
    Real x = sample(time, Clock(time > 0.5));
    Real y = superSample(x, 2);

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_NotDivisible1",
        description="Ticks between those of an event clock",
        errorMessage="


Error at line 3, column 14, in file '...', CLOCK_NOT_DIVISIBLE:
  The clock of the partition that contains y has ticks between those of its base clock. That is only possible if the base clock is periodic
")})));
end NotDivisible1;


model IntervalNotPositive1
    Real x = sample(time, Clock(-1, 10));

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_IntervalNotPositive1",
        description="Interval that is not positive",
        errorMessage="


Error at line 2, column 27, in file '...', CLOCK_INTERVAL_NOT_POSITIVE:
  The interval of a clock must be positive: Clock(-1, 10)
")})));
end IntervalNotPositive1;


model Singular1
    Real x(start=0);
    Real y;
equation
    when Clock(1, 10) then
        x = previous(x);
        x = sample(time);
        y = x;
    end when;

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_Singular1",
        description="Structurally singular clocked partition",
        errorMessage="


Error at line 5, column 10, in file '...', CLOCKED_PARTITION_SINGULAR:
  The clocked partition that contains x is structurally singular, the following variables could not be matched to any equation: [], and the following equations could not be matched to any variable: [x = sample(time)]
")})));
end Singular1;


model NoSolverMethod1
    Real x;
equation
    when Clock(1, 10) then
        der(x) = 1;
    end when;

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_NoSolverMethod1",
        description="Derivative in a clocked partition without a solver method",
        errorMessage="


Error at line 4, column 10, in file '...', CLOCKED_PARTITION_NO_SOLVER_METHOD:
  The clocked partition that contains x is a continuous-time one because of der(x), but has no solver method. Use Clock(c, solverMethod=...) to give it one, or sample() for values from outside the partition
")})));
end NoSolverMethod1;


model UnknownSolverMethod1
    Real x;
equation
    when Clock(Clock(1, 10), solverMethod="Magic") then
        der(x) = 1;
    end when;

annotation(__JModelica(UnitTesting(tests={
    WarningTestCase(
        name="Errors_UnknownSolverMethod1",
        description="Unknown solver method",
        errorMessage="


Warning at line 4, column 10, in file '...', UNKNOWN_SOLVER_METHOD:
  The solver method \"Magic\" is not supported in clocked partitions, using \"ImplicitTrapezoid\" for the partition that contains x. The supported methods are [ExplicitEuler, ExplicitMidPoint2, ExplicitRungeKutta4, ImplicitEuler, ImplicitTrapezoid]
")})));
end UnknownSolverMethod1;


model InitialEquation1
    Real x(start=0);
initial equation
    x = 3;
equation
    when Clock(1, 10) then
        x = previous(x) + 1;
    end when;

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_InitialEquation1",
        description="Initial equation for a clocked variable",
        errorMessage="


Error at line 4, column 5, in file '...', CLOCKED_IN_INITIAL_EQUATION:
  Variables in clocked partitions can not be used in initial equations: [x]
")})));
end InitialEquation1;


model InputDifferentiated1
    Real x;
    Real u;
equation
    when Clock(Clock(1, 10), solverMethod="ExplicitEuler") then
        x = sample(sin(time));
        der(x) = u - x;
    end when;

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_InputDifferentiated1",
        description="Index reduction that needs the derivative of a sampled value",
        errorMessage="


Error at line 5, column 10, in file '...', CLOCKED_INPUT_DIFFERENTIATED:
  The clocked partition that contains x needs the derivative of sample(sin(time)), which does not exist. Use a filter, or a sampled value of the derivative
")})));
end InputDifferentiated1;


model ExternalSolverMethod1
    Real x(start=0);
equation
    when Clock(Clock(1, 10), solverMethod="External") then
        der(x) = 1;
    end when;

annotation(__JModelica(UnitTesting(tests={
    WarningTestCase(
        name="Errors_ExternalSolverMethod1",
        description="Solver method that is replaced",
        errorMessage="


Warning at line 4, column 10, in file '...', UNKNOWN_SOLVER_METHOD:
  The solver method \"External\" is not supported in clocked partitions, using \"ImplicitTrapezoid\" for the partition that contains x. The supported methods are [ExplicitEuler, ExplicitMidPoint2, ExplicitRungeKutta4, ImplicitEuler, ImplicitTrapezoid]
")})));
end ExternalSolverMethod1;


model NoSolverMethod2
    Real x;
    Real y;
equation
    x = 10 * time;
    y = hold(x);

annotation(__JModelica(UnitTesting(tests={
    ErrorTestCase(
        name="Errors_NoSolverMethod2",
        description="The variable time is a continuous-time one",
        errorMessage="


Error at line 6, column 9, in file '...', CLOCKED_PARTITION_NO_SOLVER_METHOD:
  The clocked partition that contains x is a continuous-time one because of time, but has no solver method. Use Clock(c, solverMethod=...) to give it one, or sample() for values from outside the partition
")})));
end NoSolverMethod2;


model Unsupported1
    Real x;
equation
    when Clock(Clock(1, 10), solverMethod="ExplicitEuler") then
        x = delay(sample(time), 0.5);
    end when;

annotation(__JModelica(UnitTesting(tests={
    ComplianceErrorTestCase(
        name="Errors_Unsupported1",
        description="Operators that are not supported in clocked partitions",
        errorMessage="


Compliance error at line 5, column 9, in file '...', UNSUPPORTED_IN_CLOCKED_PARTITION:
  Operators that need the time between the ticks, such as delay(sample(time), 0.5), are not supported in clocked partitions
")})));
end Unsupported1;


end Errors;

end ClockedTests;

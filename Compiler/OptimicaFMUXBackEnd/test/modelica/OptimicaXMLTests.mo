/*
Copyright (C) 2009 Modelon AB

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

package OptimicaXMLTests

optimization TimedVariable1(objective = sys.x(finalTime) + sys.x(1), startTime = 0, finalTime = 2)
    model Sys
        Real x(start = 1, fixed = true);
        input Real u;
    equation
        der(x) = u;
    end Sys;
    Sys sys;
    input Real u = sys.u;
constraint
    sys.x(finalTime) = 3;
    sys.u <= 1 + sys.x;

    annotation(__JModelica(UnitTesting(tests={
        XMLCodeGenTestCase(
            name="TimedVariable1",
            description="Names with a dot in timed variables and constraints",
            generate_xml_equations=true,
            template="$XML_Optimization$",
            generatedCode="
<opt:Optimization static=\"false\" >
		<opt:ObjectiveFunction>
			<exp:Add>
				<exp:TimedVariable timePointIndex = \"1\" >
					<exp:Identifier>
						<exp:QualifiedNamePart name=\"sys\"/>
						<exp:QualifiedNamePart name=\"x\"/>
					</exp:Identifier>
					<exp:Instant>
						<exp:Identifier>
							<exp:QualifiedNamePart name=\"finalTime\"/>
						</exp:Identifier>
					</exp:Instant>
				</exp:TimedVariable>
				<exp:TimedVariable timePointIndex = \"0\" >
					<exp:Identifier>
						<exp:QualifiedNamePart name=\"sys\"/>
						<exp:QualifiedNamePart name=\"x\"/>
					</exp:Identifier>
					<exp:Instant>
						<exp:IntegerLiteral>1</exp:IntegerLiteral>
					</exp:Instant>
				</exp:TimedVariable>
			</exp:Add>
		</opt:ObjectiveFunction>
		<opt:IntegrandObjectiveFunction>
			<exp:StringLiteral>No integrand objective function</exp:StringLiteral>
		</opt:IntegrandObjectiveFunction>
		<opt:IntervalStartTime>
			<opt:Value>0.0</opt:Value>
			<opt:Free>false</opt:Free>
			<opt:InitialGuess>0.0</opt:InitialGuess>
		</opt:IntervalStartTime>
		<opt:IntervalFinalTime>
			<opt:Value>2.0</opt:Value>
			<opt:Free>false</opt:Free>
			<opt:InitialGuess>1.0</opt:InitialGuess>
		</opt:IntervalFinalTime>
		<opt:TimePoints>
			<opt:TimePoint index = \"0\" value = \"1.0\">
				<opt:QualifiedName>
					<exp:QualifiedNamePart name=\"sys\"/>
					<exp:QualifiedNamePart name=\"x\"/>
				</opt:QualifiedName>
			</opt:TimePoint>
			<opt:TimePoint index = \"1\" value = \"2.0\">
				<opt:QualifiedName>
					<exp:QualifiedNamePart name=\"sys\"/>
					<exp:QualifiedNamePart name=\"x\"/>
				</opt:QualifiedName>
			</opt:TimePoint>
		</opt:TimePoints>
		<opt:PathConstraints>
			<opt:ConstraintLeq>
				<exp:Identifier>
					<exp:QualifiedNamePart name=\"sys\"/>
					<exp:QualifiedNamePart name=\"u\"/>
				</exp:Identifier>
				<exp:Add>
					<exp:IntegerLiteral>1</exp:IntegerLiteral>
					<exp:Identifier>
						<exp:QualifiedNamePart name=\"sys\"/>
						<exp:QualifiedNamePart name=\"x\"/>
					</exp:Identifier>
				</exp:Add>
			</opt:ConstraintLeq>
		</opt:PathConstraints>
		<opt:PointConstraints>
			<opt:ConstraintEq>
				<exp:TimedVariable timePointIndex = \"1\" >
					<exp:Identifier>
						<exp:QualifiedNamePart name=\"sys\"/>
						<exp:QualifiedNamePart name=\"x\"/>
					</exp:Identifier>
					<exp:Instant>
						<exp:Identifier>
							<exp:QualifiedNamePart name=\"finalTime\"/>
						</exp:Identifier>
					</exp:Instant>
				</exp:TimedVariable>
				<exp:IntegerLiteral>3</exp:IntegerLiteral>
			</opt:ConstraintEq>
		</opt:PointConstraints>
	</opt:Optimization>
")})));
end TimedVariable1;

optimization IfExp1(objectiveIntegrand = if x > 1 then x else u, startTime = 0, finalTime = 2)
    Real x(start = 1, fixed = true);
    input Real u;
equation
    der(x) = u;

    annotation(__JModelica(UnitTesting(tests={
        XMLCodeGenTestCase(
            name="IfExp1",
            description="If expression in the integrand",
            generate_xml_equations=true,
            template="$XML_Optimization$",
            generatedCode="
<opt:Optimization static=\"false\" >
		<opt:ObjectiveFunction>
			<exp:StringLiteral>No objective function</exp:StringLiteral>
		</opt:ObjectiveFunction>
		<opt:IntegrandObjectiveFunction>
			<fun:If>
				<fun:Condition>
					<exp:LogGt>
						<exp:Identifier>
							<exp:QualifiedNamePart name=\"x\"/>
						</exp:Identifier>
						<exp:IntegerLiteral>1</exp:IntegerLiteral>
					</exp:LogGt>
				</fun:Condition>
				<fun:Statements>
					<exp:Identifier>
						<exp:QualifiedNamePart name=\"x\"/>
					</exp:Identifier>
				</fun:Statements>
				<fun:Else>
					<exp:Identifier>
						<exp:QualifiedNamePart name=\"u\"/>
					</exp:Identifier>
				</fun:Else>
			</fun:If>
		</opt:IntegrandObjectiveFunction>
		<opt:IntervalStartTime>
			<opt:Value>0.0</opt:Value>
			<opt:Free>false</opt:Free>
			<opt:InitialGuess>0.0</opt:InitialGuess>
		</opt:IntervalStartTime>
		<opt:IntervalFinalTime>
			<opt:Value>2.0</opt:Value>
			<opt:Free>false</opt:Free>
			<opt:InitialGuess>1.0</opt:InitialGuess>
		</opt:IntervalFinalTime>
		<opt:TimePoints>
		</opt:TimePoints>
		<opt:PathConstraints>
		</opt:PathConstraints>
		<opt:PointConstraints>
		</opt:PointConstraints>
	</opt:Optimization>
")})));
end IfExp1;

optimization FreeFinalTime1(objective = finalTime, finalTime(free = true, start = 1, initialGuess = 3) = 4)
    Real x(start = 1, fixed = true);
    input Real u;
equation
    der(x) = u;
constraint
    x(finalTime) = 0;

    annotation(__JModelica(UnitTesting(tests={
        XMLCodeGenTestCase(
            name="FreeFinalTime1",
            description="Free final time reports Free, InitialGuess, normalized flag and timed instant",
            generate_xml_equations=true,
            template="$XML_Optimization$",
            generatedCode="
<opt:Optimization static=\"false\" normalized=\"true\" >
		<opt:ObjectiveFunction>
			<exp:Identifier>
				<exp:QualifiedNamePart name=\"finalTime\"/>
			</exp:Identifier>
		</opt:ObjectiveFunction>
		<opt:IntegrandObjectiveFunction>
			<exp:StringLiteral>No integrand objective function</exp:StringLiteral>
		</opt:IntegrandObjectiveFunction>
		<opt:IntervalStartTime>
			<opt:Value>0.0</opt:Value>
			<opt:Free>false</opt:Free>
			<opt:InitialGuess>0.0</opt:InitialGuess>
		</opt:IntervalStartTime>
		<opt:IntervalFinalTime>
			<opt:Value>1.0</opt:Value>
			<opt:Free>true</opt:Free>
			<opt:InitialGuess>3.0</opt:InitialGuess>
		</opt:IntervalFinalTime>
		<opt:TimePoints>
			<opt:TimePoint index = \"0\" value = \"1.0\">
				<opt:QualifiedName>
					<exp:QualifiedNamePart name=\"x\"/>
				</opt:QualifiedName>
			</opt:TimePoint>
		</opt:TimePoints>
		<opt:PathConstraints>
		</opt:PathConstraints>
		<opt:PointConstraints>
			<opt:ConstraintEq>
				<exp:TimedVariable timePointIndex = \"0\" >
					<exp:Identifier>
						<exp:QualifiedNamePart name=\"x\"/>
					</exp:Identifier>
					<exp:Instant>
						<exp:Identifier>
							<exp:QualifiedNamePart name=\"finalTime\"/>
						</exp:Identifier>
					</exp:Instant>
				</exp:TimedVariable>
				<exp:IntegerLiteral>0</exp:IntegerLiteral>
			</opt:ConstraintEq>
		</opt:PointConstraints>
	</opt:Optimization>
")})));
end FreeFinalTime1;

end OptimicaXMLTests;

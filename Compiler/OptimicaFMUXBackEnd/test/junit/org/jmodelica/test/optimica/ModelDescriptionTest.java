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

package org.jmodelica.test.optimica;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import java.io.File;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.HashSet;
import java.util.Set;
import java.util.TreeSet;
import java.util.zip.ZipFile;

import javax.xml.XMLConstants;
import javax.xml.parsers.DocumentBuilderFactory;
import javax.xml.transform.dom.DOMSource;
import javax.xml.validation.Schema;
import javax.xml.validation.SchemaFactory;

import org.jmodelica.optimica.compiler.OptimicaCompiler;
import org.jmodelica.optimica.compiler.generated.OptionRegistry;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;
import org.xml.sax.SAXException;

/**
 * Compiles optimization problems for the target fmux, with the template that
 * users get. Checks the XML file against the schema in the directory XML, and
 * that it declares all variables that it uses.
 */
public class ModelDescriptionTest {

    private static final Path HOME = Paths.get(System.getenv("JMODELICA_HOME"));

    private static final String EXP = "https://svn.jmodelica.org/trunk/XML/daeExpressions.xsd";
    private static final String EQU = "https://svn.jmodelica.org/trunk/XML/daeEquations.xsd";
    private static final String FUN = "https://svn.jmodelica.org/trunk/XML/daeFunctions.xsd";
    private static final String OPT = "https://svn.jmodelica.org/trunk/XML/daeOptimization.xsd";

    /**
     * File and class. Between them they have names with dots, temporary variables,
     * if expressions, timed variables and free times.
     */
    private static final String[][] MODELS = {
        { "CSTR.mop", "CSTR.CSTR_Opt" },
        { "CSTR.mop", "CSTR.CSTR_Opt_MPC" },
        { "IfExpTest.mop", "IfExpTestEvents" },
        { "LagrangeCost.mop", "LagrangeCost.OptTest1" },
        { "MinTimeProblems.mop", "MinTimeProblems.MinTimeProblem4" },
        { "QuadTankPack.mop", "QuadTankPack.QuadTank_Opt" },
        { "VDP.mop", "VDP_pack.VDP_Opt_Function" },
    };

    @Rule
    public TemporaryFolder folder = new TemporaryFolder();

    @Test
    public void isValidAndComplete() throws Exception {
        Schema schema = SchemaFactory.newInstance(XMLConstants.W3C_XML_SCHEMA_NS_URI)
                .newSchema(HOME.resolve("XML/jmodelicaModelDescription.xsd").toFile());
        StringBuilder errors = new StringBuilder();
        for (String[] model : MODELS) {
            try {
                Document xml = parse(compile(model[0], model[1]));
                schema.newValidator().validate(new DOMSource(xml));
                Set<String> undeclared = undeclaredVariables(xml);
                if (!undeclared.isEmpty()) {
                    errors.append(model[1]).append(": not declared: ").append(undeclared).append('\n');
                }
            } catch (SAXException e) {
                errors.append(model[1]).append(": ").append(e.getMessage()).append('\n');
            }
        }
        assertEquals("", errors.toString());
    }

    @Test
    public void attributeExpressionsForSymbolicBounds() throws Exception {
        Schema schema = SchemaFactory.newInstance(XMLConstants.W3C_XML_SCHEMA_NS_URI)
                .newSchema(HOME.resolve("XML/jmodelicaModelDescription.xsd").toFile());
        Path mop = folder.newFile("AttrExpTest.mop").toPath();
        Files.write(mop, (
                "optimization AttrExpTest(objective = x(finalTime), startTime = 0, finalTime = 1)\n" +
                "  parameter Real p(free = true, initialGuess = 2);\n" +
                "  Real x(max = 2*p, min = -p, start = 1, fixed = true);\n" +
                "  input Real u;\n" +
                "equation\n" +
                "  der(x) = u;\n" +
                "end AttrExpTest;\n"
        ).getBytes(StandardCharsets.UTF_8));

        OptionRegistry options = OptionRegistry.buildOptions();
        options.setStringOption("MODELICAPATH", HOME.resolve("ThirdParty/MSL").toString());
        OptimicaCompiler compiler = new OptimicaCompiler(options);
        compiler.setDebugSrcIsHome(true);
        File target = folder.newFolder("AttrExpTest");
        compiler.compileFMUX("AttrExpTest", new String[] { mop.toString() }, target.getPath());
        Document xml = parse(new File(target, "AttrExpTest.fmux"));
        schema.newValidator().validate(new DOMSource(xml));
        assertTrue(undeclaredVariables(xml).isEmpty());

        NodeList attrs = xml.getElementsByTagName("Attribute");
        Set<String> attrNames = new HashSet<String>();
        for (int i = 0; i < attrs.getLength(); i++) {
            Element attr = (Element) attrs.item(i);
            attrNames.add(attr.getAttribute("name"));
            if ("max".equals(attr.getAttribute("name"))) {
                assertEquals(1, attr.getElementsByTagNameNS(EXP, "Mul").getLength());
            }
        }
        assertTrue("expected max attribute expression", attrNames.contains("max"));
        assertTrue("expected min attribute expression", attrNames.contains("min"));
    }

    @Test
    public void freeTimesAndInstants() throws Exception {
        Schema schema = SchemaFactory.newInstance(XMLConstants.W3C_XML_SCHEMA_NS_URI)
                .newSchema(HOME.resolve("XML/jmodelicaModelDescription.xsd").toFile());
        Document xml = parse(compile("MinTimeProblems.mop", "MinTimeProblems.MinTimeProblem1"));
        schema.newValidator().validate(new DOMSource(xml));

        Element opt = (Element) xml.getElementsByTagNameNS(OPT, "Optimization").item(0);
        assertEquals("true", opt.getAttribute("normalized"));

        Element finalTime = (Element) opt.getElementsByTagNameNS(OPT, "IntervalFinalTime").item(0);
        assertEquals("true", finalTime.getElementsByTagNameNS(OPT, "Free").item(0).getTextContent().trim());
        assertEquals("3.0", finalTime.getElementsByTagNameNS(OPT, "InitialGuess").item(0).getTextContent().trim());

        NodeList timed = xml.getElementsByTagNameNS(EXP, "TimedVariable");
        assertTrue(timed.getLength() >= 2);
        for (int i = 0; i < timed.getLength(); i++) {
            Element tv = (Element) timed.item(i);
            Element instant = (Element) tv.getElementsByTagNameNS(EXP, "Instant").item(0);
            Element id = (Element) instant.getElementsByTagNameNS(EXP, "Identifier").item(0);
            assertEquals("finalTime", name(id));
        }
    }

    @Test
    public void functionsRecordsArraysGlobalsAndEscaping() throws Exception {
        Schema schema = SchemaFactory.newInstance(XMLConstants.W3C_XML_SCHEMA_NS_URI)
                .newSchema(HOME.resolve("XML/jmodelicaModelDescription.xsd").toFile());

        String[][] functionModels = {
            { "FunctionAR_opt.mop", "FunctionAR.UnknownArray1" },
            { "FunctionAR_opt.mop", "FunctionAR.FuncRecord1" },
            { "VDP.mop", "VDP_pack.VDP_Opt_Function" },
            { "VDP.mop", "VDP_pack.VDP_Opt_Function_global_constant" },
        };
        for (String[] model : functionModels) {
            Document xml = parse(compile(model[0], model[1], "none"));
            schema.newValidator().validate(new DOMSource(xml));
            assertTrue(model[1] + " should declare functions",
                    xml.getElementsByTagNameNS(FUN, "Function").getLength() > 0);
            if ("FunctionAR.UnknownArray1".equals(model[1])) {
                assertTrue("UnknownArray1 should emit fun:InitArray",
                        xml.getElementsByTagNameNS(FUN, "InitArray").getLength() > 0);
            }
            if ("FunctionAR.FuncRecord1".equals(model[1])) {
                assertTrue("FuncRecord1 should emit fun:RecordsList",
                        xml.getElementsByTagNameNS(FUN, "RecordsList").getLength() > 0);
                assertTrue("FuncRecord1 should emit exp:RecordConstructor",
                        xml.getElementsByTagNameNS(EXP, "RecordConstructor").getLength() > 0);
            }
            if ("VDP_pack.VDP_Opt_Function_global_constant".equals(model[1])) {
                boolean foundGlobal = false;
                NodeList bindings = xml.getElementsByTagNameNS(EQU, "BindingEquation");
                for (int i = 0; i < bindings.getLength(); i++) {
                    Element param = (Element) ((Element) bindings.item(i))
                            .getElementsByTagNameNS(EQU, "Parameter").item(0);
                    if (name(param).endsWith(".P.c")) {
                        foundGlobal = true;
                    }
                }
                assertTrue("global package constant P.c should have a BindingEquation", foundGlobal);
            }
        }

        // External function and XML escaping of '<' and '&' in descriptions and strings.
        Path mop = folder.newFile("ExtEscapeTest.mop").toPath();
        Files.write(mop, (
                "optimization ExtEscapeTest(objective = x(finalTime), startTime = 0, finalTime = 1)\n" +
                "  function extFn\n" +
                "    input Real a;\n" +
                "    output Real b;\n" +
                "    external \"C\" b = my_c_fn(a);\n" +
                "  end extFn;\n" +
                "  Real x(start = 1, fixed = true) \"x < 2 & y > 0\";\n" +
                "  input Real u;\n" +
                "equation\n" +
                "  der(x) = extFn(u);\n" +
                "end ExtEscapeTest;\n"
        ).getBytes(StandardCharsets.UTF_8));
        OptionRegistry options = OptionRegistry.buildOptions();
        options.setStringOption("MODELICAPATH", HOME.resolve("ThirdParty/MSL").toString());
        options.setStringOption("inline_functions", "none");
        OptimicaCompiler compiler = new OptimicaCompiler(options);
        compiler.setDebugSrcIsHome(true);
        File target = folder.newFolder("ExtEscapeTest");
        compiler.compileFMUX("ExtEscapeTest", new String[] { mop.toString() }, target.getPath());
        Document extXml = parse(new File(target, "ExtEscapeTest.fmux"));
        schema.newValidator().validate(new DOMSource(extXml));
        Element ext = (Element) extXml.getElementsByTagNameNS(FUN, "External").item(0);
        assertEquals("C", ext.getAttribute("language"));
        assertEquals("my_c_fn", ext.getAttribute("name"));
    }

    private File compile(String file, String className) throws Exception {
        return compile(file, className, null);
    }

    private File compile(String file, String className, String inlineFunctions) throws Exception {
        OptionRegistry options = OptionRegistry.buildOptions();
        options.setStringOption("MODELICAPATH", HOME.resolve("ThirdParty/MSL").toString());
        if (inlineFunctions != null) {
            options.setStringOption("inline_functions", inlineFunctions);
        }
        OptimicaCompiler compiler = new OptimicaCompiler(options);
        // JMODELICA_HOME is the source tree here, not an installation.
        compiler.setDebugSrcIsHome(true);
        Path source = HOME.resolve("Python/src/tests_jmodelica/files/Modelica").resolve(file);
        File target = folder.newFolder(className + (inlineFunctions == null ? "" : "_" + inlineFunctions));
        compiler.compileFMUX(className, new String[] { source.toString() }, target.getPath());
        return new File(target, className.replace('.', '_') + ".fmux");
    }

    private static Document parse(File fmux) throws Exception {
        DocumentBuilderFactory factory = DocumentBuilderFactory.newInstance();
        factory.setNamespaceAware(true);
        try (ZipFile zip = new ZipFile(fmux);
             InputStream xml = zip.getInputStream(zip.getEntry("modelDescription.xml"))) {
            return factory.newDocumentBuilder().parse(xml);
        }
    }

    /** The names in the equations and the optimization problem that are not in ModelVariables. */
    private static Set<String> undeclaredVariables(Document xml) {
        Set<String> declared = new HashSet<String>();
        NodeList variables = xml.getElementsByTagName("ScalarVariable");
        for (int i = 0; i < variables.getLength(); i++) {
            declared.add(((Element) variables.item(i)).getAttribute("name"));
        }
        Set<String> used = new TreeSet<String>();
        NodeList identifiers = xml.getElementsByTagNameNS(EXP, "Identifier");
        for (int i = 0; i < identifiers.getLength(); i++) {
            used.add(name((Element) identifiers.item(i)));
        }
        assertFalse(used.isEmpty());
        used.removeAll(declared);
        return used;
    }

    private static String name(Element identifier) {
        StringBuilder name = new StringBuilder();
        NodeList parts = identifier.getElementsByTagNameNS(EXP, "QualifiedNamePart");
        for (int i = 0; i < parts.getLength(); i++) {
            name.append(i == 0 ? "" : ".").append(((Element) parts.item(i)).getAttribute("name"));
        }
        return name.toString();
    }

}

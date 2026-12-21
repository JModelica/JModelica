# JModelica Examples

This directory contains example projects demonstrating JModelica capabilities with Modelica models and Python simulation scripts.

## 📁 Example Structure

Each example is in a numbered folder (`000_name`, `001_name`, etc.) and contains:
- **`.mo` files** - Modelica models (separate from Python code)
- **`.py` files** - Python simulation scripts
- **`README.md`** - Example-specific documentation

## 📚 Available Examples

### 000_simple_rc_circuit
**Difficulty**: Beginner  
**Topics**: Basic electrical circuit, first-order dynamics

Simple RC circuit demonstrating:
- Modelica model compilation to FMU
- Parameter modification from Python
- Result extraction and plotting
- Exponential charging behavior

### 001_pendulum_dynamics
**Difficulty**: Intermediate  
**Topics**: Nonlinear dynamics, energy analysis

Pendulum with friction demonstrating:
- Nonlinear differential equations
- Energy dissipation
- Phase portrait analysis
- Oscillatory behavior

### 002_van_der_pol
**Difficulty**: Intermediate  
**Topics**: Limit cycles, parameter sweeps

Van der Pol oscillator demonstrating:
- Self-sustained oscillations
- Nonlinear damping
- Parameter sensitivity
- Multiple simulations

### 003_predator_prey
**Difficulty**: Intermediate  
**Topics**: Ecological modeling, population dynamics

Lotka-Volterra model demonstrating:
- Coupled differential equations
- Cyclic population dynamics
- Ecological interactions
- Statistical analysis

## Running them

Install JModelica for Python, as described in [Python/README.md](../Python/README.md),
and [PyFMI](https://github.com/modelon-community/PyFMI) and Matplotlib to simulate the
FMUs and plot the results:

```sh
conda install -c conda-forge pyfmi matplotlib
cd 000_simple_rc_circuit
python simulate_rc.py
```

## 🎓 Learning Path

**Recommended order for beginners**:
1. `000_simple_rc_circuit` - Learn basics
2. `001_pendulum_dynamics` - Understand nonlinear systems
3. `002_van_der_pol` - Explore parameter effects
4. `003_predator_prey` - Apply to real-world problems

## 📖 Example Code Structure

### Typical Modelica Model (`.mo`)
```modelica
model ExampleModel
  "Model description"
  
  // Parameters
  parameter Real param1 = 1.0 "Description";
  
  // Variables
  Real var1(start=0) "Description";
  
equation
  der(var1) = -param1 * var1;
  
end ExampleModel;
```

### Typical Python Script (`.py`)
```python
from pymodelica import compile_fmu, load_fmu
import matplotlib.pyplot as plt

# Compile Modelica to FMU
fmu = compile_fmu("ExampleModel", "model.mo")

# Load and configure
model = load_fmu(fmu)
model.set('param1', 2.0)

# Simulate
res = model.simulate(final_time=10.0)

# Plot results
plt.plot(res['time'], res['var1'])
plt.show()
```

## 📝 Creating Your Own Examples

1. Create a new numbered folder: `004_your_example`
2. Write Modelica model: `your_model.mo`
3. Write Python script: `simulate_model.py`
4. Add README.md with description
5. Run it

## 🔗 Additional Resources

- [Modelica Language Specification](https://modelica.org/documents/ModelicaSpec34.pdf)
- [JModelica Documentation](http://www.jmodelica.org/page/10)
- [FMI Standard](https://fmi-standard.org/)

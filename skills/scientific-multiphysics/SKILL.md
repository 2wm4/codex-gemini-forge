---
name: scientific-multiphysics
description: Universal first-principles scientific modeling and real-world multi-physics simulation protocol spanning all human scientific knowledge—classical/continuum/fracture mechanics, CFD/ocean/atmospheric fluids, electromagnetism/optics, thermodynamics/statistical mechanics, quantum/relativistic physics, computational chemistry/materials, and biology/complex systems. Load for PDE/ODE/SDE modeling, physical/chemical/biological simulations, or scientific verification; use 3d-graphics-rigor for real-time shaders/WebGL/UE5 rendering.
---

# Universal Scientific & Multi-Physics Simulation Protocol

Unlock full cross-disciplinary scientific rigor across physics, chemistry, biology, earth/planetary sciences, and applied mathematics. Never guess phenomenological fudge factors before establishing the governing physical laws.

## 1. Scale, Regime & World-Knowledge Activation
Before writing solver code, explicitly define the physical regime:
1. **Characteristic Scales**: State length ($L$), time ($T$), mass/density ($\rho$), energy/temperature ($E, T_{\text{K}}$), or concentration scales.
2. **Dimensionless Numbers**: Compute the governing groups relevant to the domain (e.g., Reynolds $Re$, Mach $Ma$, Knudsen $Kn$, Peclet $Pe$, Damköhler $Da$, Rayleigh $Ra$, Froude $Fr$, Weissenberg $Wi$, Rossby $Ro$, Deborah $De$, fine-structure/de Broglie wavelength vs spacing) to justify the valid regime (continuum vs molecular/kinetic, incompressible vs compressible, laminar vs turbulent, Newtonian vs viscoelastic/fracture, classical vs quantum/relativistic, deterministic ODE vs stochastic SDE/Master equation).
3. **Literature Constants & Empirical Laws**: If relying on real-world material constants, equations of state, reaction rates, or SOTA discretization schemes, run 1 targeted `doc-sniffer` Fast Web Sniff (`search_web` or `sniff.js arxiv`) to pin authoritative values/units instead of guessing.

## 2. First-Principles Mathematical Formulation
State the complete mathematical model explicitly before implementation:
- **Governing Equations**: PDEs / ODEs / SDEs / variational principles (Euler-Lagrange, Hamiltonian, free-energy minimization, Navier-Stokes/shallow-water/geostrophic, Maxwell, Schrödinger/Kohn-Sham, chemical mass-action/Arrhenius, Hodgkin-Huxley/reaction-diffusion, fracture phase-field/cohesive-zone/XPBD/MPM).
- **Constitutive & Closure Relations**: Stress-strain, EOS, transport coefficients, turbulence/subgrid models, damage/fracture evolution criteria.
- **Symmetries & Conservation Invariants**: Mass, linear/angular momentum, energy, electric charge, magnetic divergence ($\nabla \cdot \mathbf{B} = 0$), stoichiometry, probability normalization ($\int |\psi|^2 = 1$ or $\sum p_i = 1$), positivity/entropy production ($\Delta S \ge 0$).
- **Boundary & Initial Conditions**: Well-posed Dirichlet/Neumann/Robin/periodic/absorbing/radiation BCs and physically consistent ICs.
- **Nondimensionalization**: Scale variables to $O(1)$ internally to eliminate floating-point underflow/overflow across extreme scales (e.g., $10^{-34}$ to $10^{26}$).

## 3. Discretization & Numerical Stability
Match the numerical integrator to the mathematical structure of the equations:
- **Spatial Scheme**: FVM (conservation/shocks), FEM/IGA (elasticity/fracture/complex domains), MPM/SPH (large deformation/tearing/free surfaces), Spectral/DG (smooth high-order waves/turbulence), FDTD/Yee (electromagnetics), Lattice Boltzmann (mesoscopic fluids).
- **Temporal Scheme**: Enforce CFL / acoustic / diffusive stability; use **symplectic/geometric integrators** (Verlet, Boris, Gauss-Legendre) for Hamiltonian/orbital/MD systems, **implicit/L-stable BDF or Rosenbrock** for stiff chemical/biological/diffusion systems, and **Gillespie SSA / tau-leaping** for low-copy stochastic kinetics.
- **Constraint & Contact Integrity**: For coupled multi-physics (FSI, cloth tearing, thermo-mechanical, electro-chemical), define operator-splitting or monolithic coupling order and verify convergence per substep.

## 4. Mandatory Verification & Validation (V&V)
Never declare a simulation "working" solely from a plausible-looking plot:
1. **Dimensional Homogeneity**: Every term in every equation and code expression must share identical physical units.
2. **Analytical & Exact Limit Tests**: Verify against known closed-form solutions (e.g., Poiseuille/Couette flow, harmonic oscillator/Kepler orbit, 1D heat/Burgers/advection, cantilever deflection, analytical first-order kinetics, dispersion relation).
3. **Method of Manufactured Solutions (MMS) & Convergence Order**: When no exact solution exists, test grid/timestep refinement ($h, h/2, h/4$) and confirm expected convergence rate $O(h^p)$.
4. **Conservation & Invariant Drift**: Assert bounded relative drift (`|ΔE/E0|`, `|Δm/m0|`, `max|∇·u|`, non-negativity of density/concentration/temperature) over long horizons, plus zero `NaN`/`Inf`.
5. **Physical Reality Check**: Compare emergent observables (wave speed, drag coefficient, fracture toughness, equilibrium concentration, period) against real-world physical bounds.

## 5. Anti-Fake & Circuit Breaker
- Reject arbitrary numerical clamping, hidden viscosity inflation, or fudge factors that mask broken equations or unstable discretizations.
- If tuning numerical parameters fails `>= 4` consecutive edits without fixing blow-up or non-physical drift, STOP tuning: diagnose whether the flaw is in the governing model, boundary condition, nondimensionalization, or time/space discretization, and switch paradigm.

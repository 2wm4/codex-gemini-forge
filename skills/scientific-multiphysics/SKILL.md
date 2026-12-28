---
name: scientific-multiphysics
description: First-principles scientific modeling, multiphysics coupling, inverse/UQ, and quantitative V&V across physics, chemistry, materials, and biology. Load for PDE/ODE/SDE/quantum/MD/stochastic simulation, multiscale coupling, differentiable/hybrid physics (Warp/Newton, JAX/Diffrax, DOLFINx, OpenMM, Cantera), or scientific V&V; use 3d-graphics-rigor for shaders/UE5 and algo-architecture-lab for CUDA/SIMD.
---

# Scientific & Multi-Physics Protocol

Enforce first-principles laws, asymptotic reduction, structure-preserving schemes, and quantitative V&V. Reject ad-hoc damping, silent clamping, or unverified surrogates.

## 1. Dual-Axis 0-Token Routing (Load ONLY Active Modules)

| Scope | Manual |
| :--- | :--- |
| CFD, shocks, GFD, multiphase, hyperelasticity, fracture, cloth, waves | [continuum-fluids-solids-waves.md](references/continuum-fluids-solids-waves.md) |
| Maxwell/FDTD/FEEC/optics, MHD/PIC, stat-mech, TDSE/DFT/Lindblad, GR | [fields-plasma-quantum-relativity.md](references/fields-plasma-quantum-relativity.md) |
| Classical/MLIP MD, sampling, stiff/plasma kinetics, PNP/DFN, EOS/CALPHAD | [chemistry-materials-electrochem.md](references/chemistry-materials-electrochem.md) |
| Soft tissue/growth, RD/Turing, cardiac/neural EP, GRNs/tQSSA, SSA/SDE, ABM | [biology-stochastic-complex-systems.md](references/biology-stochastic-complex-systems.md) |
| **Coupling, Multiscale & Inverse/UQ**: FSI, CHT, reacting/plasma, battery/cardiac, ML/MM, FE^2, adjoints, EnKF | [multiphysics-coupling-inverse-uq.md](references/multiphysics-coupling-inverse-uq.md) |
| **Numerical Structure, V&V & 2026 SciML**: Scaling, isomorphisms, FEEC/symplectic/IMEX/L-stable, GCI, L1-L3 | [numerical-structure-vv-sciml.md](references/numerical-structure-vv-sciml.md) |

Boundaries: `3d-graphics-rigor` (shaders/UE5); `algo-architecture-lab` (CUDA/SIMD); `doc-sniffer` (`scientific-sim-and-hpc.md`) for live APIs/CODATA.

## 2. Four-Stage Execution Protocol

1. **Scale & Asymptotics (Pre-Code)**: State scales, Buckingham-$\Pi$ ($Re,Ma,Kn,Ro,Wi,Da,Pe,\beta,N_{\text{copy}}$), stiffness $\kappa$, and finest length ($\eta,y^+,\lambda_D,\ell_0,\delta_{\text{front}}$). Apply dominant balance to choose continuum vs kinetic/stochastic and decoupled vs monolithic coupling.
2. **Laws & Invariants**: Write equations, closures, BCs/ICs, and invariants ($\nabla\cdot\mathbf{B}=0,d\mathcal{F}/dt\le 0,\mathbf{E}\mathbf{n}=\text{const}$, CPTP, positivity). Scale to $O(1)$; default **`float64`** (`jax_enable_x64=True`). Reuse operator isomorphisms (Scharfetter-Gummel across PNP/Keller-Segel; FEEC across EM/CFD).
3. **2026 Solver Ladder**: **L1 (Default)** Classical/Differentiable (`dolfinx 0.12`, Warp 1.x/Newton, MuJoCo Warp/MJX, JAX+Diffrax, OpenMM 8.6, Cantera 3.2). **L2 (Hybrid, Hard-Gated)** NiN, ANCHOR, Schwarz Neural-FEM, Conservative MLIPs ($\mathbf{F}=-\nabla E$+D3/Ewald) with classical residual/energy fallback. **L3 (Restricted)** PINNs ONLY for noisy inverse assimilation (**never** forward PDEs); FNO/CNO ONLY for $10^3+$ queries with live OOD residual alarms.
4. **Tiered V&V ([vv_audit.py](scripts/vv_audit.py))**: **T1** (units, exact limit, zero NaN, bounds); **T2** (+ MMS $O(h^p)$ or 3-grid GCI, dissipation/matrix/CPTP); **T3** (+ GCI $\text{AR}\approx 1$, secular-drift slope, UQ/$\tau_{\text{int}}$).

## 3. Circuit Breaker

After `>= 4` failed fixes (blow-up, order loss, secular drift, coupling divergence), **STOP**: audit regime, scaling, LBB/de Rham/added-mass, `float32` floor, or stability class, and pivot.

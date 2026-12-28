# Computational Chemistry, Materials, Kinetics & Electrochemistry

Load for classical/MLIP MD, free-energy sampling, stiff chemical/combustion/catalytic/plasma kinetics, electrochemistry/batteries (PNP/DFN), EOS, or CALPHAD phase-field materials. Strictly thermodynamic consistency, stiffness traps, conservative MLIPs, and V&V invariants.

## 1. Molecular Dynamics (MD), Force Fields & 2026 MLIPs

- **Force-Field Consistency**: AMBER ff19SB / CHARMM36m / OpenFF Sage -- **never mix mismatched water models** (wrong TIP3P vs OPC/TIP4P-2005 destroys hydration $\Delta G$ and folding). Use AMOEBA/Drude for multivalent ions/interfaces; ReaxFF only within validated element pairs.
- **2025-2026 Equivariant MLIPs (MACE, NequIP, Allegro, SevenNet, Orb)**:
  - **Non-Conservative Force Trap**: Direct force heads break $\mathbf{F}=-\nabla_{\mathbf{r}}E$ ($\nabla\times\mathbf{F}\ne\mathbf{0}$), pumping/draining heat in NVE/NVT! Mandate **conservative autograd forces** for MD thermodynamics/transport.
  - **Long-Range & OOD**: Short cutoffs ($5\text{--}6\text{ \AA}$) miss dispersion & Coulomb tails -> add **D3(BJ)** and **Ewald/PME/LES**; audit committee force variance for OOD bond-breaking hallucinations.
- **Integrators & Ensembles**:
  - Velocity Verlet/Leapfrog: $\Delta t=1\text{ fs}$ (free), $2\text{ fs}$ (**SHAKE/LINCS/SETTLE** tol $\le 10^{-6}$), $4\text{ fs}$ **ONLY with HMR** (**never use HMR for diffusion or IR spectra!**).
  - **Mandatory NVE Gate**: Run short NVE before enabling thermostats; fix any energy slope (cutoffs, neighbor lists, constraints) first.
  - **Thermostat/Barostat Traps**: **BAN Berendsen thermostat in production** (wrong $C_v$, **"flying ice cube"**!). Use **Bussi v-rescale**, **Nosé-Hoover chains**, or **BAOAB Langevin**; **Parrinello-Rahman / C-rescale / MC barostat** (OpenMM 8.6 default). Never truncate raw $1/r$ Coulomb -> **PME/PPPM** + LJ-PME for interfaces; enforce $r_{\text{cut}}<L_{\min}/2$ and electroneutrality (+ FNV/Rocklin charged-defect corrections).
- **Enhanced Sampling & Free Energy**: Use **OpenMM 8.6** native `ReplicaExchangeSampler` ($20\text{--}30\%$ swaps) and `ExpandedEnsembleSampler`, Well-Tempered Metadynamics (**require diffusive CV recrossings**), or Umbrella + **MBAR**. Alchemical FEP/TI requires **soft-core LJ/Coulomb**, adjacent overlap-matrix checks, and forward/reverse hysteresis verification.

## 2. Stiff Kinetics, Combustion, Catalysis & Plasma Chemistry

- **Microscopic Reversibility**: Always derive $k_r(T)=k_f(T)/K_c(T)$ from NASA7/9 $\Delta G^\circ(T)$ (never fit independent $k_f,k_r$!).
- **Rate Models & Cantera 3.2**: Modified Arrhenius, falloff (Troe/PLOG/linear-Burke), surface catalysis (site balance $\sum\theta_i=1$, coverage-dependent $E_a$). **Cantera 3.2** adds **two-term Boltzmann plasma electron-collision rates** (LXCat), **high-pressure Chung transport**, and **Soret thermal diffusion** (essential for $\text{H}_2$ flames!).
- **Extreme Stiffness ($\kappa\sim 10^6\text{--}10^{14}$) & Positivity Trap**: Explicit RK collapses -> L-stable implicit **BDF** (CVODE), **Radau IIA**, or **Diffrax `Kvaerno5`** with analytical/sparse Jacobian. **NEVER silently clip negative $Y_k\to 0$** (breaks elemental balance $\mathbf{E}\mathbf{n}(t)=\mathbf{E}\mathbf{n}(0)$, caught by `vv_audit.py` `matrix_invariants`!) -> tighten `atol` ($10^{-16}\text{--}10^{-20}$), integrate $\ln c_k$, or use **Modified Patankar-RK (MPatRK)**.
- **Reactors/Flames**: 0D $\tau_{\text{ign}}$; PSR extinction via pseudo-arclength continuation; 1D `Cantera.FreeFlame` adaptively refined on $\nabla T,\nabla Y_{\text{OH}}$; classify regimes via $Da,Ka$.

## 3. Electrochemistry, Batteries & Phase Equilibria

- **Dilute PNP**: EDL thickness $\lambda_D\sim 0.3\text{--}10\text{ nm}$ needs graded meshes or Stern Robin BC. Centered fluxes produce negative ion densities when $|\Delta\phi|>2k_B T/(|z|e)$ -> **Scharfetter-Gummel** exponential fluxes! Use **Marcus-Hush-Chidsey (MHC)** kinetics at high overpotential.
- **Concentrated Li-Ion (DFN / P2D)**: Above $0.1\text{ M}$, Fick fails -> **Stefan-Maxwell** transport with $(1+\partial\ln f_\pm/\partial\ln c)$, $t_+^0(c)$, Bruggeman $\varepsilon^{1.5}$, radial solid diffusion, and $\sum z_i c_i=0$. Monitor lithium plating ($\phi_s-\phi_e<0\text{ V vs Li/Li}^+$); couple swelling stress via `multiphysics-coupling-inverse-uq.md`.
- **EOS & Phase-Field**: Peng-Robinson/SRK (non-polar), **PC-SAFT** (polymers/H-bonds), **IAPWS-95** (water). VLE flash alone hits trivial single-phase roots -> mandatory **Michelsen TPD** stability test! For CALPHAD **Cahn-Hilliard / Allen-Cahn**, enforce discrete $d\mathcal{F}/dt\le 0$ (`vv_audit.py` `dissipation`) and mass balance via **Eyre convex splitting / IEQ / SAV**.

## 4. 2026 Solver Stack & Exact Degenerate V&V Benchmarks

| Domain | 2025-2026 Stack | Analytical / Literature V&V Gate |
| :--- | :--- | :--- |
| Classical / MLIP MD | **OpenMM 8.6** (HIP/CUDA, native REMD, ML/MM `PythonForce`), LAMMPS, GROMACS, MACE | NVE drift $<10^{-4}$/ns; Argon LJ $g(r)$ & Yeh-Hummer $D$; TIP4P-2005 $\rho,\Delta H_{\text{vap}}$ |
| Stiff Kinetics / Plasma | **Cantera 3.2** (Boltzmann plasma, Chung), CVODE, Diffrax (`Kvaerno5`) | Robertson ODE; $\text{H}_2/\text{O}_2$ & $\text{CH}_4$/air $S_L,\tau_{\text{ign}}$; $\|\mathbf{E}\Delta\mathbf{n}\|_\infty<10^{-12}$ |
| Electrochemistry | PyBaMM, `dolfinx 0.12`, Newman/DFN | Cottrell $i\propto t^{-1/2}$; Tafel slope; Gouy-Chapman EDL; P2D C-rate curves |
| EOS / Phase-Field | Clapeyron.jl, PyCalphad, MOOSE, `dolfinx 0.12` | PR binary VLE + Michelsen TPD; Cahn-Hilliard mass & $d\mathcal{F}/dt\le 0$ |

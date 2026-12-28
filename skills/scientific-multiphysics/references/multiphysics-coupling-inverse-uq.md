# Multiphysics Coupling, Multiscale Bridging & Inverse / UQ

Load whenever >=2 physical fields or scales interact (FSI, CHT, reacting/plasma CFD, electro-chemo-mechanics, cardiac electromechanics, ML/MM, FE^2) or for inverse problems, differentiable adjoints, data assimilation, identifiability, or UQ. Multiphysics rarely fails inside one solver -- it fails **at the interface**.

## 1. Master Coupling Architecture & Interface Conservation Gate

| Strategy | When Mandatory | Fatal Failure Mode & Guard |
| :--- | :--- | :--- |
| **Monolithic Newton** (exact $\partial R_A/\partial u_B$) | Strong stiffness, $\rho_f/\rho_s\sim O(1)$ FSI, tight chemo-mechanics, poroelasticity | Bad block scaling -> $O(1)$ nondimensionalization + **PETSc FieldSplit / Schur** preconditioner |
| **Strongly-Coupled Partitioned** (sub-iter $\le 10^{-6}$) | Coupled black-box solvers (`preCICE`, Newton/Warp multi-solver) | Naive Picard diverges -> **IQN-ILS** quasi-Newton or dynamic **Aitken $\Delta^2$** relaxation |
| **Weak / Staggered** (1 pass per $\Delta t$) | Strictly weak coupling ($\rho_f/\rho_s\ll 1$, $Bi\ll 1$) | **Silent interface energy injection** -> audit interface work residual every step |
| **Operator Splitting** (Strang, IMEX, SDC) | Advection-diffusion-stiff-reaction, electrophysiology, reacting CFD | **Order drops to $O(\Delta t)$** under stiff sources/BCs -> verify $\Delta t$-order or use **SDC / IMEX** |

- **Non-Matching Mesh Trap**: Nearest-neighbor / point interpolation across non-conforming interfaces leaks momentum/energy -> enforce **conservative mortar / Galerkin $L^2$ projection** and assert discrete power balance $|\int_\Gamma(\boldsymbol{\sigma}_f\mathbf{n}\cdot\mathbf{v}_f+\boldsymbol{\sigma}_s\mathbf{n}\cdot\mathbf{v}_s)\,d\Gamma|\le\epsilon_{\text{tol}}$.

## 2. Five High-Risk Cross-Disciplinary Coupling Blueprints

- **A. FSI, CHT & Thermo-Mechanical Fracture**:
  - **Added-Mass Instability**: When $\rho_f/\rho_s\sim O(1)$ (water/blood + soft arteries/valves/fabrics), **explicit partitioned FSI is unconditionally unstable for ALL $\Delta t>0$** (smaller $\Delta t$ worsens blow-up!). Mandate monolithic Newton or strongly-coupled **IQN-ILS**. Use **ALE** for crisp boundary layers at moderate strain; **IBM/CutFEM/MPM** (Warp/Newton) for large motions/contact.
  - **CHT**: Enforce $T_f=T_s$ and $-k_f\partial_n T_f=-k_s\partial_n T_s$; for $k_f/k_s\sim O(1)$, Dirichlet-Neumann stalls -> **Robin-Robin** transmission ($\alpha\sim\sqrt{k_f k_s}/\Delta x$).
  - **Thermo-Fracture**: Thermal shock $\boldsymbol{\varepsilon}^{\text{th}}=\alpha\Delta T\mathbf{I}$ drives cracks $d$; cracks insulate heat -> degrade $k(d)=(1-d)^2 k_0+k_{\text{res}}$.
- **B. Reacting & Plasma Fluid-Thermal Coupling**:
  - **Low-Mach Stiffness**: For $Ma<0.3$ combustion, compressible explicit steps waste $O(Ma^{-1})$ work on acoustics -> **Low-Mach variable-density projection** retaining exact $\rho(T,Y_k)$.
  - **Stiff Flame Splitting**: Check Strang-splitting $\Delta t$ convergence on $\tau_{\text{ign}}$ and $S_L$; escalate to **SDC** or monolithic IMEX if order drops.
  - **Plasma-Fluid**: Couple **Cantera 3.2** Boltzmann electron transport to drift-diffusion + Poisson. **Dielectric Relaxation Trap**: Explicit Poisson needs $\Delta t<\tau_M=\varepsilon_0/\sigma$ -> **semi-implicit Poisson** steps stably at $10^2\text{--}10^3\,\tau_M$.
- **C. Battery Chemo-Mechanics & Cardiac Electromechanics**:
  - **Li-Ion Onsager Reciprocity Trap**: Intercalation swelling $\boldsymbol{\varepsilon}^{\text{chem}}=\frac{\Omega}{3}(c-c_0)\mathbf{I}$ induces stress, and hydrostatic stress $\sigma_h=\frac{1}{3}\mathrm{tr}\,\boldsymbol{\sigma}$ MUST couple back into transport: $\mathbf{J}=-D(\nabla c-\frac{\Omega c}{RT}\nabla\sigma_h)$! Dropping stress-assisted diffusion violates Onsager reciprocity.
  - **Cardiac Electromechanics**: Bidomain/Monodomain -> Hill active tension -> incompressible HGO -> Windkessel/valve FSI. Pull diffusion tensor back to reference coordinates $\mathbf{D}_{\text{ref}}=J\mathbf{F}^{-1}\mathbf{D}_{\text{cur}}\mathbf{F}^{-T}$ + stretch-activated channels (**MEF**). Explicit active-stress flutters -> **semi-implicit active-stress** or **active-strain** ($\mathbf{F}=\mathbf{F}_e\mathbf{F}_a$).
- **D. Multiscale Bridging (QM/MLIP -> Atomistic -> Kinetic -> Continuum)**:
  - **ML/MM (OpenMM 8.6)**: Guard covalent boundaries with link atoms + charge neutrality; use OpenMM 8.6 `PythonForce` subset isolation to run conservative MLIPs (MACE/Allegro) on active sites inside MM solvent.
  - **Conservative MLIP -> Continuum**: Extract $C_{ijkl}$, interfacial $\gamma$, and CALPHAD free energies strictly from conservative MLIPs ($\mathbf{F}=-\nabla E$).
  - **Kinetic (DSMC/Boltzmann) <-> Continuum (NS)**: Place overlap buffer where continuum breakdown $Kn_{\text{GLL}}=\max(\lambda|\nabla\rho|/\rho,\lambda|\nabla T|/T,\lambda|\nabla\mathbf{u}|/c_s)>0.05$; sample incoming kinetic particles from **Chapman-Enskog** (NEVER equilibrium Maxwellian, which zeroes viscous stress & heat flux!).
  - **FE^2 Homogenization**: Enforce **Hill-Mandel** ($\langle\boldsymbol{\sigma}:\boldsymbol{\varepsilon}\rangle_{\text{RVE}}=\bar{\boldsymbol{\sigma}}:\bar{\boldsymbol{\varepsilon}}$) via **periodic RVE BCs**.

## 3. Inverse Problems, Adjoints, Data Assimilation & UQ

- **Hadamard Ill-Posedness**: Inverse PDE recovery amplifies high-$k$ noise exponentially -> apply **Tikhonov ($H^1$/TV)** or **Bayesian Gaussian prior** tuned by **Morozov discrepancy** ($\|\mathcal{F}(m)-y\|\approx\sigma_{\text{noise}}$) or L-curve.
- **Differentiable Adjoint Traps (Warp 1.x / JAX+Diffrax)**: Reverse-mode AD over $10^4+$ steps explodes VRAM -> **binomial checkpointing (Revolve / Diffrax `RecursiveCheckpointAdjoint`)** or implicit-function steady differentiation. For **chaotic systems ($\lambda_L>0$)**, standard adjoints grow as $e^{\lambda_L T}$ -> switch to **shadowing (NILSAS)**, short windows, or **EnKF**!
- **Data Assimilation**: **4D-Var** for smooth deterministic trajectories; **EnKF / LETKF** for nonlinear/chaotic ensembles -- mandate **Gaspari-Cohn localization** + **multiplicative inflation** to prevent filter collapse.
- **Identifiability & Global UQ**: Audit **structural identifiability** (Fisher rank $\mathbf{S}^T\mathbf{S}$) and **practical identifiability** (profile likelihood) on multi-parameter chem/bio ODEs before fitting. Replace local OAT perturbations with **Sobol indices ($S_i,S_{Ti}$)**, **PCE**, or **HMC/NUTS** (audited via `vv_audit.py` `stochastic` $\tau_{\text{int}}$).
